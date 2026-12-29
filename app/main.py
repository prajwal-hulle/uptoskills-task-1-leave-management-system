from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from . import admin, auth, employee
from .db import init_db

@asynccontextmanager
async def lifespan(app):
    init_db()
    yield

app = FastAPI(title="Employee Leave Management System", lifespan=lifespan)
for module in (auth, admin, employee):
    app.include_router(module.router)

@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/docs")
