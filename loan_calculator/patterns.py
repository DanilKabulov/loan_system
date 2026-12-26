"""Все паттерны проекта: Singleton, Factory, Decorator, Facade, Strategy, Observer."""
import os, sqlite3, threading
from abc import ABC, abstractmethod
from werkzeug.security import generate_password_hash, check_password_hash


# ---------- CREATIONAL: Singleton ----------
class Database:
    _inst, _lock = None, threading.Lock()

    def __new__(cls):
        with cls._lock:
            if cls._inst is None:
                o = super().__new__(cls)
                o.conn = sqlite3.connect(os.environ.get("DB_PATH", "loans.db"), check_same_thread=False)
                o.conn.row_factory = sqlite3.Row
                o.conn.executescript("""
                CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, pw TEXT);
                CREATE TABLE IF NOT EXISTS loans(id INTEGER PRIMARY KEY, user_id INT, kind TEXT, amount REAL,
                  rate REAL, months INT, strategy TEXT, insurance INT, commission INT, status TEXT);
                CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, user_id INT, msg TEXT, is_read INT DEFAULT 0);""")
                cls._inst = o
            return cls._inst

    def run(self, sql, args=()):
        cur = self.conn.execute(sql, args); self.conn.commit(); return cur

    def all(self, sql, args=()): return self.conn.execute(sql, args).fetchall()
    def one(self, sql, args=()): return self.conn.execute(sql, args).fetchone()


# ---------- BEHAVIORAL: Strategy (способ расчёта графика) ----------
class ScheduleStrategy(ABC):
    @abstractmethod
    def schedule(self, p, rate, n): ...


class Annuity(ScheduleStrategy):
    def schedule(self, p, rate, n):
        m, bal, rows = rate / 1200, p, []
        pay = p / n if m == 0 else p * m / (1 - (1 + m) ** -n)
        for i in range(1, n + 1):
            interest = bal * m; princ = pay - interest; bal -= princ
            rows.append(dict(n=i, payment=round(pay, 2), principal=round(princ, 2),
                             interest=round(interest, 2), balance=round(max(bal, 0), 2)))
        return rows


class Differentiated(ScheduleStrategy):
    def schedule(self, p, rate, n):
        m, bal, rows, princ = rate / 1200, p, [], p / n
        for i in range(1, n + 1):
            interest = bal * m; bal -= princ
            rows.append(dict(n=i, payment=round(princ + interest, 2), principal=round(princ, 2),
                             interest=round(interest, 2), balance=round(max(bal, 0), 2)))
        return rows


STRATEGIES = {"annuity": Annuity(), "differentiated": Differentiated()}


# ---------- CREATIONAL: Factory Method ----------
class Loan:
    MAX_MONTHS = 60

    def __init__(self, kind, amount, rate, months, strategy):
        self.kind, self.amount, self.rate, self.months, self.strategy = kind, amount, rate, months, strategy

    def fees(self): return 0.0
    def description(self): return self.kind


class ConsumerLoan(Loan): MAX_MONTHS = 60
class AutoLoan(Loan): MAX_MONTHS = 84
class MortgageLoan(Loan): MAX_MONTHS = 360


REGISTRY = {"consumer": ConsumerLoan, "auto": AutoLoan, "mortgage": MortgageLoan}
LIMITS = {k: c.MAX_MONTHS for k, c in REGISTRY.items()}  # макс. срок в месяцах


class LoanFactory:
    """Factory: выбирает нужный подкласс Loan по типу и валидирует данные."""
    @staticmethod
    def create(kind, amount, rate, months, strategy="annuity"):
        cls = REGISTRY.get(kind)
        if cls is None: raise ValueError("Неизвестный тип кредита")
        if strategy not in STRATEGIES: raise ValueError("Неизвестный способ расчёта")
        if amount <= 0 or rate < 0 or not 1 <= months <= cls.MAX_MONTHS:
            raise ValueError(f"Проверьте данные (срок 1–{cls.MAX_MONTHS} мес., сумма > 0, ставка ≥ 0)")
        return cls(kind, amount, rate, months, STRATEGIES[strategy])


# ---------- STRUCTURAL: Decorator (доп. комиссии) ----------
class LoanDecorator(Loan):
    def __init__(self, inner): self.inner = inner
    def __getattr__(self, name): return getattr(self.inner, name)
    def fees(self): return self.inner.fees()
    def description(self): return self.inner.description()


class InsuranceDecorator(LoanDecorator):
    def fees(self): return self.inner.fees() + self.amount * 0.01
    def description(self): return self.inner.description() + " + страхование (1%)"


class CommissionDecorator(LoanDecorator):
    def fees(self): return self.inner.fees() + self.amount * 0.005
    def description(self): return self.inner.description() + " + комиссия (0.5%)"


# ---------- BEHAVIORAL: Observer (уведомления) ----------
class EventBus:
    def __init__(self): self.subs = []
    def subscribe(self, o): self.subs.append(o)
    def publish(self, event, user_id, data): [o.update(event, user_id, data) for o in self.subs]


class NotificationObserver:
    def __init__(self, db): self.db = db

    TEXT = {"loan_saved": "Заявка №{id} сохранена (черновик)",
            "status_changed": "Статус кредита №{id} изменён: {status}"}

    def update(self, event, user_id, data):
        self.db.run("INSERT INTO notes(user_id,msg) VALUES(?,?)", (user_id, self.TEXT[event].format(**data)))


class LogObserver:
    log = []
    def update(self, event, user_id, data): LogObserver.log.append((event, user_id, data))


# ---------- STRUCTURAL: Facade ----------
STATUSES = ["draft", "submitted", "approved", "closed"]


class LoanService:
    def __init__(self, db=None, bus=None):  # Dependency Injection: зависимости можно подменить
        self.db = db or Database()
        self.bus = bus or EventBus()
        if bus is None:
            self.bus.subscribe(NotificationObserver(self.db)); self.bus.subscribe(LogObserver())

    def register(self, username, password):
        if len(username) < 3 or len(password) < 4: raise ValueError("Логин ≥ 3, пароль ≥ 4 символов")
        if self.db.one("SELECT 1 FROM users WHERE username=?", (username,)): raise ValueError("Логин занят")
        self.db.run("INSERT INTO users(username,pw) VALUES(?,?)",
                    (username, generate_password_hash(password, method="pbkdf2:sha256")))

    def login(self, username, password):
        row = self.db.one("SELECT * FROM users WHERE username=?", (username,))
        return row if row and check_password_hash(row["pw"], password) else None

    def user_loans(self, uid):
        rows = self.db.all("SELECT * FROM loans WHERE user_id=? ORDER BY id DESC", (uid,))
        return [dict(l, **self.calculate(l["kind"], l["amount"], l["rate"], l["months"], l["strategy"],
                                         l["insurance"], l["commission"])) for l in rows]

    def notifications(self, uid):
        notes = self.db.all("SELECT * FROM notes WHERE user_id=? ORDER BY id DESC LIMIT 10", (uid,))
        self.db.run("UPDATE notes SET is_read=1 WHERE user_id=?", (uid,)); return notes

    def calculate(self, kind, amount, rate, months, strategy="annuity", insurance=False, commission=False):
        loan = LoanFactory.create(kind, amount, rate, months, strategy)
        if insurance: loan = InsuranceDecorator(loan)
        if commission: loan = CommissionDecorator(loan)
        rows = loan.strategy.schedule(amount, rate, months)
        paid, fees = sum(r["payment"] for r in rows), loan.fees()
        return dict(rows=rows, monthly=rows[0]["payment"], paid=round(paid, 2), fees=round(fees, 2),
                    total=round(paid + fees, 2), overpayment=round(paid + fees - amount, 2),
                    desc=loan.description())

    def compare(self, offers):
        res = [dict(self.calculate(**o), **o) for o in offers]
        best = min(range(len(res)), key=lambda i: res[i]["overpayment"])
        return res, best

    def save(self, uid, kind, amount, rate, months, strategy, insurance, commission):
        self.calculate(kind, amount, rate, months, strategy, insurance, commission)  # валидация
        cur = self.db.run("INSERT INTO loans(user_id,kind,amount,rate,months,strategy,insurance,commission,status)"
                          " VALUES(?,?,?,?,?,?,?,?,'draft')",
                          (uid, kind, amount, rate, months, strategy, int(insurance), int(commission)))
        self.bus.publish("loan_saved", uid, {"id": cur.lastrowid}); return cur.lastrowid

    def advance(self, uid, loan_id):
        row = self.db.one("SELECT status FROM loans WHERE id=? AND user_id=?", (loan_id, uid))
        if not row or row["status"] == "closed": return None
        new = STATUSES[STATUSES.index(row["status"]) + 1]
        self.db.run("UPDATE loans SET status=? WHERE id=?", (new, loan_id))
        self.bus.publish("status_changed", uid, {"id": loan_id, "status": new}); return new
