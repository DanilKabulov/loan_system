from flask import Flask, render_template, request, redirect, session, url_for, flash
from functools import wraps
from patterns import LoanService, LIMITS

app = Flask(__name__); app.secret_key = "change-me"
service = LoanService()  # Controller работает только через Facade


def login_required(f):
    @wraps(f)
    def w(*a, **k):
        if "uid" not in session: return redirect(url_for("login"))
        return f(*a, **k)
    return w


def form_loan(f):
    return dict(kind=f["kind"], amount=float(f["amount"]), rate=float(f["rate"]), months=int(f["months"]),
                strategy=f.get("strategy", "annuity"), insurance="insurance" in f, commission="commission" in f)


@app.route("/")
def index(): return redirect(url_for("dashboard" if "uid" in session else "login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        try:
            service.register(request.form["username"].strip(), request.form["password"])
            return redirect(url_for("login"))
        except ValueError as e: flash(str(e))
    return render_template("auth.html", title="Регистрация")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        row = service.login(request.form["username"], request.form["password"])
        if row:
            session["uid"], session["user"] = row["id"], row["username"]; return redirect(url_for("dashboard"))
        flash("Неверный логин или пароль")
    return render_template("auth.html", title="Вход")


@app.route("/logout")
def logout(): session.clear(); return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html", loans=service.user_loans(session["uid"]),
                           notes=service.notifications(session["uid"]))


@app.route("/calculator", methods=["GET", "POST"])
@login_required
def calculator():
    res = data = None
    if request.method == "POST":
        try:
            data = form_loan(request.form)
            if request.form["action"] == "save":
                service.save(session["uid"], **data); flash("Сохранено в личный кабинет")
                return redirect(url_for("dashboard"))
            res = service.calculate(**data)
        except (ValueError, KeyError) as e: flash(str(e))
    return render_template("calculator.html", res=res, d=data or {}, limits=LIMITS)


@app.route("/compare", methods=["GET", "POST"])
@login_required
def compare():
    res = best = None
    if request.method == "POST":
        try:
            offers = [dict(kind=request.form["kind"], amount=float(request.form[f"amount{i}"]),
                           rate=float(request.form[f"rate{i}"]), months=int(request.form[f"months{i}"]))
                      for i in (1, 2, 3) if request.form.get(f"amount{i}")]
            res, best = service.compare(offers)
        except (ValueError, KeyError) as e: flash(str(e))
    return render_template("compare.html", res=res, best=best)


@app.route("/loan/<int:lid>/advance", methods=["POST"])
@login_required
def advance(lid):
    service.advance(session["uid"], lid); return redirect(url_for("dashboard"))


if __name__ == "__main__": app.run(debug=True, port=5001)
