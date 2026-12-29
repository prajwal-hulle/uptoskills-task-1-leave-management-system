"""EMPLOYEE APIs."""
from datetime import date, timedelta
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from .admin import LeaveType, Status, balances_of
from .auth import require
from .db import add_history, get_db, now

router = APIRouter(prefix="/employee", tags=["Employee"])
employee = require("employee")

class LeaveRequest(BaseModel):
    leave_type: LeaveType
    start_date: date
    end_date: date
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("Reason must contain at least 3 non-whitespace characters")
        return cleaned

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
def my_leaves(status: Optional[Status] = None, leave_type: Optional[LeaveType] = None,
              me=Depends(employee), db=Depends(get_db)):
    sql = "SELECT * FROM leaves WHERE user_id=?"
    args = [me["id"]]
    if status:
        sql, args = sql + " AND status=?", args + [status]
    if leave_type:
        sql, args = sql + " AND leave_type=?", args + [leave_type]
    return [dict(r) for r in db.execute(sql + " ORDER BY id DESC", args)]

@router.get("/leaves/{leave_id}/history")
def my_leave_history(leave_id: int, me=Depends(employee), db=Depends(get_db)):
    if not db.execute("SELECT 1 FROM leaves WHERE id=? AND user_id=?",
                      (leave_id, me["id"])).fetchone():
        raise HTTPException(404, "Leave request not found")
    rows = db.execute(
        "SELECT h.*, u.name AS done_by FROM history h JOIN users u ON u.id=h.by_user "
        "WHERE h.leave_id=? ORDER BY h.id", (leave_id,))
    return [dict(r) for r in rows]

@router.get("/balance")
def my_balance(me=Depends(employee), db=Depends(get_db)):
    return balances_of(db, me["id"])

@router.get("/balance/summary")
def my_balance_summary(me=Depends(employee), db=Depends(get_db)):
    balances = balances_of(db, me["id"])
    pending_rows = db.execute(
        "SELECT leave_type, COALESCE(SUM(days),0) AS days FROM leaves "
        "WHERE user_id=? AND status='pending' GROUP BY leave_type", (me["id"],))
    pending = {r["leave_type"]: r["days"] for r in pending_rows}
    return {
        lt: {
            "balance": total,
            "pending": pending.get(lt, 0),
            "available": max(total - pending.get(lt, 0), 0),
        }
        for lt, total in balances.items()
    }

@router.post("/leaves/{leave_id}/cancel")
def cancel(leave_id: int, me=Depends(employee), db=Depends(get_db)):
    db.execute("BEGIN IMMEDIATE")
    try:
        leave = db.execute("SELECT * FROM leaves WHERE id=? AND user_id=?",
                           (leave_id, me["id"])).fetchone()
        if not leave:
            raise HTTPException(404, "Leave request not found")
        if leave["status"] != "pending":
            raise HTTPException(409, f"Request already {leave['status']}")
        db.execute("UPDATE leaves SET status='cancelled' WHERE id=?", (leave_id,))
        add_history(db, leave_id, "cancelled", me["id"])
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")
        raise
    return {"message": "Cancelled"}
