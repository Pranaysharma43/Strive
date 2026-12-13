# Strive – Wedding Goal Registry Platform

Django REST backend (`backend/`) + React frontend (coming later).

## Backend setup
```bash
docker compose up -d db            # or use a local PostgreSQL
cd backend
python -m venv .venv && .venv/Scripts/activate   # Windows
pip install -r requirements.txt
cp .env.example .env               # fill in values
python manage.py migrate
python manage.py runserver
```
API docs: http://localhost:8000/api/docs/
