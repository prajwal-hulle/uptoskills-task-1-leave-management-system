# Employee Leave Management System
Backend APIs: Python, FastAPI, SQLite. Needs Python 3.9+ and internet for first install.

## Run
- Windows: double-click `run.bat`
- Mac/Linux: `sh run.sh`

Open http://127.0.0.1:8000/docs
Test: `venv\Scripts\python test_api.py` (Windows) or `venv/bin/python test_api.py`

## Demo logins (change before real use)
| Role | Email | Password |
|---|---|---|
| Admin | admin@company.com | admin123 |
| Employee | employee@company.com | emp123 |

## Use in /docs
1. POST /auth/login, copy `token`.
2. Click **Authorize**, paste token.
3. Call APIs. To switch role, log out in Authorize and paste the other token.

## APIs
| Method | Path | Work |
|---|---|---|
| POST | /auth/login, /auth/logout | login, logout |
| POST, GET | /admin/employees | add, list employees |
| PUT | /admin/employees/{uid}/balance | set balance |
| GET | /admin/leaves | all requests (filter by status, employee_id) |
| POST | /admin/leaves/{id}/approve, /reject | decide |
| GET | /admin/history | request history |
| POST, GET | /employee/leaves | apply, my history |
| POST | /employee/leaves/{id}/cancel | cancel pending |
| GET | /employee/balance | my balance |

## Rules
Weekends not counted. No past or overlapping dates. Balance cut on approval.
Pending requests are counted when applying. Holidays not handled.
Starting balances: casual 12, sick 10, earned 15 (no automatic yearly reset).

## Team split
- Admin: `app/admin.py`
- Employee: `app/employee.py`
- Shared: `app/db.py`, `app/auth.py`, `app/main.py`
