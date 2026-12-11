FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini .
COPY alembic ./alembic
COPY apply_migrations.py migrations_phase1.sql ./
COPY app ./app

RUN useradd --system --create-home appuser && mkdir -p /srv/storage /srv/.runtime && chown appuser /srv/storage /srv/.runtime
USER appuser
ENV STORAGE_DIR=/srv/storage

EXPOSE 8000
# Run migrations as a separate release step:  docker run ... python apply_migrations.py
# Run the worker from the same image:         docker run ... python -m app.workers.run
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
