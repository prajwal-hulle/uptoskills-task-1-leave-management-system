"""EMPLOYEE APIs."""
from datetime import date, timedelta
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from .admin import LeaveType, balances_of
from .auth import require
from .db import add_history, get_db, now

router = APIRouter(prefix="/employee", tags=["Employee"])
employee = require("employee")

class LeaveRequest(BaseModel):
    leave_type: LeaveType
    start_date: date
    end_date: date
    reason: str = Field(min_length=3, max_length=500)

def working_days(start, end):
    return sum((start + timedelta(i)).weekday() < 5 for i in range((end - start).days + 1))

@router.post("/leaves", status_code=201)
def apply(body: LeaveRequest, me=Depends(employee), db=Depends(get_db)):
    if body.end_date < body.start_date:
        raise HTTPException(400, "end_date is before start_date")
    if body.start_date < date.today():
        raise HTTPException(400, "Cannot apply for past dates")
    if (body.end_date - body.start_date).days > 365:
        raise HTTPException(400, "Date range too long")
    days = working_days(body.start_date, body.end_date)
    if not days:
        raise HTTPException(400, "Selected dates are only weekend")
    start, end = body.start_date.isoformat(), body.end_date.isoformat()
    db.execute("BEGIN IMMEDIATE")
    try:
        if db.execute("SELECT 1 FROM leaves WHERE user_id=? AND status IN ('pending','approved') "
                      "AND start_date<=? AND end_date>=?", (me["id"], end, start)).fetchone():
            raise HTTPException(409, "Dates overlap with another request")
        pending = db.execute("SELECT COALESCE(SUM(days),0) FROM leaves WHERE user_id=? "
                             "AND leave_type=? AND status='pending'",
                             (me["id"], body.leave_type)).fetchone()[0]
        if days + pending > balances_of(db, me["id"])[body.leave_type]:
            raise HTTPException(400, "Insufficient leave balance")
        lid = db.execute("INSERT INTO leaves(user_id,leave_type,start_date,end_date,days,reason,"
                         "created_at) VALUES(?,?,?,?,?,?,?)",
                         (me["id"], body.leave_type, start, end, days, body.reason, now())).lastrowid
        add_history(db, lid, "applied", me["id"])
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")
        raise
    return dict(db.execute("SELECT * FROM leaves WHERE id=?", (lid,)).fetchone())

@router.get("/leaves")
def my_leaves(me=Depends(employee), db=Depends(get_db)):
    return [dict(r) for r in
            db.execute("SELECT * FROM leaves WHERE user_id=? ORDER BY id DESC", (me["id"],))]

@router.get("/balance")
def my_balance(me=Depends(employee), db=Depends(get_db)):
    return balances_of(db, me["id"])

@router.post("/leaves/{leave_id}/cancel")
def cancel(leave_id: int, me=Depends(employee), db=Depends(get_db)):
    done = db.execute("UPDATE leaves SET status='cancelled' WHERE id=? AND user_id=? "
                      "AND status='pending'", (leave_id, me["id"]))
    if not done.rowcount:
        raise HTTPException(404, "No pending request with this id")
    add_history(db, leave_id, "cancelled", me["id"])
    return {"message": "Cancelled"}
