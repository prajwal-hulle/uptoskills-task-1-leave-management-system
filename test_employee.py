"""Employee API tests. Run: venv\\Scripts\\python test_employee.py (uses a temporary database)."""
import os
import tempfile
from datetime import date, timedelta

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test_employee.db")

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

    admin = login("admin@company.com", "admin123")
    emp = login("employee@company.com", "emp123")
    monday = date.today() + timedelta(days=7 - date.today().weekday())

    def req(week, leave_type="casual", length=2, reason="Family work"):
        s = monday + timedelta(weeks=week)
        return {
            "leave_type": leave_type,
            "start_date": str(s),
            "end_date": str(s + timedelta(length - 1)),
            "reason": reason,
        }

    # Blank / whitespace-only reason rejected
    check("blank reason rejected", c.post("/employee/leaves", json=req(0, reason="   "), headers=emp), 422)
    check("short trimmed reason rejected", c.post("/employee/leaves", json=req(0, reason=" a "), headers=emp), 422)

    # Reason is stripped when saved
    one = check("apply with padded reason", c.post("/employee/leaves", json=req(0, reason="  Doctor visit  "), headers=emp), 201)
    assert one["reason"] == "Doctor visit", one

    # Balance summary reflects pending days
    summary = check("balance summary with pending", c.get("/employee/balance/summary", headers=emp), 200)
    assert summary["casual"] == {"balance": 12, "pending": 2, "available": 10}, summary

    # Second request of different type
    two = check("apply sick leave", c.post("/employee/leaves", json=req(1, leave_type="sick", length=1), headers=emp), 201)

    # Filter my leaves by status and leave_type
    pending_casual = check(
        "filter pending casual",
        c.get("/employee/leaves?status=pending&leave_type=casual", headers=emp),
        200,
    )
    assert len(pending_casual) == 1 and pending_casual[0]["id"] == one["id"], pending_casual

    # Cancel pending request and verify 409 on repeat cancel
    check("cancel pending", c.post(f"/employee/leaves/{one['id']}/cancel", headers=emp), 200)
    check("cancel already cancelled returns 409", c.post(f"/employee/leaves/{one['id']}/cancel", headers=emp), 409)
    check("cancel unknown id returns 404", c.post("/employee/leaves/9999/cancel", headers=emp), 404)

    # Cancel approved request returns 409
    check("approve sick leave", c.post(f"/admin/leaves/{two['id']}/approve", json={"comment": "ok"}, headers=admin), 200)
    check("cancel approved returns 409", c.post(f"/employee/leaves/{two['id']}/cancel", headers=emp), 409)

    # Employee can view history of their own request
    hist = check("own leave history", c.get(f"/employee/leaves/{one['id']}/history", headers=emp), 200)
    assert [h["action"] for h in hist] == ["applied", "cancelled"], hist
    assert all("done_by" in h for h in hist), hist

    # Filter cancelled returns only cancelled request
    cancelled = check("filter cancelled", c.get("/employee/leaves?status=cancelled", headers=emp), 200)
    assert len(cancelled) == 1 and cancelled[0]["id"] == one["id"], cancelled

    # Another employee cannot view someone else's history or cancel their request
    other_user = check(
        "create other employee",
        c.post("/admin/employees", json={"name": "Other User", "email": "other@company.com", "password": "secret1"}, headers=admin),
        201,
    )
    assert other_user["id"]
    other = login("other@company.com", "secret1")
    check("other cannot view history", c.get(f"/employee/leaves/{one['id']}/history", headers=other), 404)
    check("other cannot cancel", c.post(f"/employee/leaves/{two['id']}/cancel", headers=other), 404)

    # Balance summary after approval and cancellation
    summary_after = check("balance summary after actions", c.get("/employee/balance/summary", headers=emp), 200)
    assert summary_after["casual"] == {"balance": 12, "pending": 0, "available": 12}, summary_after
    assert summary_after["sick"] == {"balance": 9, "pending": 0, "available": 9}, summary_after

    print("\nALL EMPLOYEE TESTS PASSED")
