"""ADMIN APIs."""
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from .auth import require
from .db import add_history, create_user, get_db

router = APIRouter(prefix="/admin", tags=["Admin"])
admin = require("admin")
LeaveType = Literal["casual", "sick", "earned"]
Status = Literal["pending", "approved", "rejected", "cancelled"]

class NewEmployee(BaseModel):
    name: str = Field(min_length=2)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=6)

class Decision(BaseModel):
    comment: str = ""

class Balance(BaseModel):
    leave_type: LeaveType
    days: int = Field(ge=0, le=365)

def find_employee(db, uid):
    user = db.execute("SELECT id,name,email FROM users WHERE id=? AND role='employee'", (uid,)).fetchone()
    if not user:
        raise HTTPException(404, "Employee not found")
    return dict(user)

def balances_of(db, uid):
    return {r["leave_type"]: r["days"] for r in
            db.execute("SELECT * FROM balances WHERE user_id=?", (uid,))}

@router.post("/employees", status_code=201)
def add_employee(body: NewEmployee, me=Depends(admin), db=Depends(get_db)):
    if db.execute("SELECT 1 FROM users WHERE email=?", (body.email.lower(),)).fetchone():
        raise HTTPException(409, "Email already registered")
    uid = create_user(db, body.name, body.email, body.password)
    return {**find_employee(db, uid), "balances": balances_of(db, uid)}

@router.get("/employees")
def list_employees(me=Depends(admin), db=Depends(get_db)):
    rows = db.execute("SELECT id,name,email FROM users WHERE role='employee'").fetchall()
    return [{**dict(r), "balances": balances_of(db, r["id"])} for r in rows]

@router.put("/employees/{uid}/balance")
def set_balance(uid: int, body: Balance, me=Depends(admin), db=Depends(get_db)):
    find_employee(db, uid)
    db.execute("UPDATE balances SET days=? WHERE user_id=? AND leave_type=?",
               (body.days, uid, body.leave_type))
    return balances_of(db, uid)

@router.get("/leaves")
def list_leaves(status: Optional[Status] = None, employee_id: Optional[int] = None,
                me=Depends(admin), db=Depends(get_db)):
    sql = "SELECT l.*, u.name AS employee FROM leaves l JOIN users u ON u.id=l.user_id WHERE 1=1"
    args = []
    if status:
        sql, args = sql + " AND l.status=?", args + [status]
    if employee_id is not None:
        sql, args = sql + " AND l.user_id=?", args + [employee_id]
    return [dict(r) for r in db.execute(sql + " ORDER BY l.id DESC", args)]

def decide(db, leave_id, status, me, comment):
    db.execute("BEGIN IMMEDIATE")  # lock: stops double approval
    try:
        leave = db.execute("SELECT * FROM leaves WHERE id=?", (leave_id,)).fetchone()
        if not leave:
            raise HTTPException(404, "Leave request not found")
        if leave["status"] != "pending":
            raise HTTPException(409, f"Request already {leave['status']}")
        if status == "approved":
            done = db.execute(
                "UPDATE balances SET days=days-? WHERE user_id=? AND leave_type=? AND days>=?",
                (leave["days"], leave["user_id"], leave["leave_type"], leave["days"]))
            if not done.rowcount:
                raise HTTPException(400, "Insufficient leave balance")
        db.execute("UPDATE leaves SET status=?, admin_comment=? WHERE id=?", (status, comment, leave_id))
        add_history(db, leave_id, status, me["id"], comment)
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")
        raise
    return dict(db.execute("SELECT * FROM leaves WHERE id=?", (leave_id,)).fetchone())

@router.post("/leaves/{leave_id}/approve")
def approve(leave_id: int, body: Decision, me=Depends(admin), db=Depends(get_db)):
    return decide(db, leave_id, "approved", me, body.comment)

@router.post("/leaves/{leave_id}/reject")
def reject(leave_id: int, body: Decision, me=Depends(admin), db=Depends(get_db)):
    return decide(db, leave_id, "rejected", me, body.comment)

@router.get("/history")
def history(leave_id: Optional[int] = None, me=Depends(admin), db=Depends(get_db)):
    sql = "SELECT h.*, u.name AS done_by FROM history h JOIN users u ON u.id=h.by_user"
    args = []
    if leave_id is not None:
        sql, args = sql + " WHERE h.leave_id=?", [leave_id]
    return [dict(r) for r in db.execute(sql + " ORDER BY h.id", args)]
