@echo off
cd /d "%~dp0"
python -m venv venv || goto :error
call venv\Scripts\activate
pip install -r requirements.txt || goto :error
echo Open http://127.0.0.1:8000/docs
uvicorn app.main:app --reload
:error
pause
