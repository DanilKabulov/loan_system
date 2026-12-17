import os; os.environ["DB_PATH"] = ":memory:"
import unittest
from app import app
from patterns import Database, LoanService, LoanFactory, LogObserver
db = Database()

class T(unittest.TestCase):
    def setUp(self): app.config["TESTING"] = True; self.c = app.test_client()
    def reg_login(self, u):
        self.c.post("/register", data=dict(username=u, password="pass1")); 
        return self.c.post("/login", data=dict(username=u, password="pass1"), follow_redirects=True)

    def test1_register_login_logout(self):
        self.assertIn("Личный кабинет", self.reg_login("user_a").get_data(as_text=True))
        self.c.get("/logout"); self.assertEqual(self.c.get("/dashboard").status_code, 302)

    def test2_wrong_password(self):
        self.c.post("/register", data=dict(username="user_b", password="pass1"))
        r = self.c.post("/login", data=dict(username="user_b", password="bad"))
        self.assertIn("Неверный", r.get_data(as_text=True))

    def test3_annuity_and_differentiated(self):
        s = LoanService()
        a = s.calculate("consumer", 100000, 12, 12, "annuity")
        self.assertAlmostEqual(a["monthly"], 8884.88, places=2)
        d = s.calculate("consumer", 100000, 12, 12, "differentiated")
        self.assertAlmostEqual(d["monthly"], 9333.33, places=2); self.assertLess(d["overpayment"], a["overpayment"])

    def test4_decorators_add_fees(self):
        r = LoanService().calculate("auto", 100000, 10, 12, "annuity", True, True)
        self.assertEqual(r["fees"], 1500.0); self.assertIn("страхование", r["desc"])

    def test5_save_notify_status(self):
        self.reg_login("user_c"); uid = db.one("SELECT id FROM users WHERE username='user_c'")["id"]
        self.c.post("/calculator", data=dict(kind="consumer", amount="50000", rate="10", months="6", action="save"))
        lid = db.one("SELECT id FROM loans WHERE user_id=?", (uid,))["id"]
        self.c.post(f"/loan/{lid}/advance")
        self.assertEqual(db.one("SELECT status FROM loans WHERE id=?", (lid,))["status"], "submitted")
        self.assertEqual(len(db.all("SELECT 1 FROM notes WHERE user_id=?", (uid,))), 2)
        self.assertTrue(any(e[0] == "status_changed" for e in LogObserver.log))

    def test6_compare_best_and_invalid(self):
        res, best = LoanService().compare([dict(kind="consumer", amount=100000, rate=r, months=12) for r in (15, 9, 12)])
        self.assertEqual(best, 1)
        with self.assertRaises(ValueError): LoanService().calculate("consumer", 1000, 5, 999)

    def test7_register_rules_and_factory(self):
        s = LoanService(); s.register("user_d", "pass1")
        with self.assertRaises(ValueError): s.register("user_d", "pass1")
        self.assertEqual(type(LoanFactory.create("mortgage", 1000, 5, 12)).__name__, "MortgageLoan")
        with self.assertRaises(ValueError): LoanFactory.create("pawn", 1000, 5, 12)

if __name__ == "__main__": unittest.main()
