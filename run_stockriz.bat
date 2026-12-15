@echo off
setlocal
cd /d "%~dp0"
if not exist .venv py -m venv .venv
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python backend\manage.py migrate
python backend\manage.py refresh_stock_universe
python backend\manage.py runserver 127.0.0.1:8000
