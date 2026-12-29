"""Login, logout and role checks."""
import secrets, time
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from .db import get_db, verify_password

router = APIRouter(prefix="/auth", tags=["Auth"])
bearer = HTTPBearer()

class Login(BaseModel):
    email: str
    password: str

@router.post("/login")
def login(body: Login, db=Depends(get_db)):
    user = db.execute("SELECT * FROM users WHERE email=?", (body.email.lower(),)).fetchone()
    if not user or not verify_password(body.password, user["password"]):
        raise HTTPException(401, "Wrong email or password")
    token = secrets.token_urlsafe(32)
    db.execute("INSERT INTO tokens VALUES(?,?,?)", (token, user["id"], time.time() + 8 * 3600))
    return {"token": token, "role": user["role"], "name": user["name"]}

def current_user(cred: HTTPAuthorizationCredentials = Depends(bearer), db=Depends(get_db)):
    user = db.execute(
        "SELECT u.id,u.name,u.email,u.role FROM tokens t JOIN users u ON u.id=t.user_id "
        "WHERE t.token=? AND t.expires>?", (cred.credentials, time.time())).fetchone()
    if not user:
        raise HTTPException(401, "Invalid or expired token")
    return user

def require(role):
    def check(user=Depends(current_user)):
        if user["role"] != role:
            raise HTTPException(403, f"Only {role} can do this")
        return user
    return check

@router.post("/logout")
def logout(cred: HTTPAuthorizationCredentials = Depends(bearer), db=Depends(get_db)):
    db.execute("DELETE FROM tokens WHERE token=?", (cred.credentials,))
    return {"message": "Logged out"}
