#!/bin/sh
set -e
cd "$(dirname "$0")"
python3 -m venv venv
. venv/bin/activate
pip install -r requirements.txt
echo "Open http://127.0.0.1:8000/docs"
uvicorn app.main:app --reload
