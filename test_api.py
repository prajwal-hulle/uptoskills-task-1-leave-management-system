"""Full flow test. Run: python test_api.py (uses a temporary database)."""
import os, tempfile
from datetime import date, timedelta
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
from fastapi.testclient import TestClient
from app.main import app

with TestClient(app) as c:
    def login(email, pw):
        r = c.post("/auth/login", json={"email": email, "password": pw})
        assert r.status_code == 200, r.text
        return {"Authorization": "Bearer " + r.json()["token"]}

    def check(name, r, code):
        assert r.status_code == code, f"{name}: {r.status_code} {r.text}"
        print("PASS", name)
        return r.json()

    A = login("admin@company.com", "admin123")
    E = login("employee@company.com", "emp123")
    monday = date.today() + timedelta(days=7 - date.today().weekday())
    def req(week, length=2):
        s = monday + timedelta(weeks=week)
        return {"leave_type": "casual", "start_date": str(s),
                "end_date": str(s + timedelta(length - 1)), "reason": "Family work"}

    one = check("apply", c.post("/employee/leaves", json=req(0), headers=E), 201)
    check("overlap blocked", c.post("/employee/leaves", json=req(0), headers=E), 409)
    check("employee blocked from admin", c.get("/admin/leaves", headers=E), 403)
    check("list pending", c.get("/admin/leaves?status=pending", headers=A), 200)
    url = f"/admin/leaves/{one['id']}"
    check("approve", c.post(url + "/approve", json={"comment": "ok"}, headers=A), 200)
    check("double approve blocked", c.post(url + "/approve", json={}, headers=A), 409)
    assert check("balance", c.get("/employee/balance", headers=E), 200)["casual"] == 10
    two = check("apply again", c.post("/employee/leaves", json=req(1), headers=E), 201)
    check("reject", c.post(f"/admin/leaves/{two['id']}/reject", json={"comment": "busy"}, headers=A), 200)
    check("too many days", c.post("/employee/leaves", json=req(2, 30), headers=E), 400)
    new = {"name": "Test User", "email": "t@company.com", "password": "secret1"}
    user = check("add employee", c.post("/admin/employees", json=new, headers=A), 201)
    check("duplicate email", c.post("/admin/employees", json=new, headers=A), 409)
    check("set balance", c.put(f"/admin/employees/{user['id']}/balance",
          json={"leave_type": "sick", "days": 5}, headers=A), 200)
    assert len(check("history", c.get("/admin/history", headers=A), 200)) == 4
    print("\nALL TESTS PASSED")
