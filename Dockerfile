FROM python:3.12-slim

WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn

COPY backend/ /app/backend/
COPY frontend/ /app/frontend/

WORKDIR /app/backend
ENV DJANGO_SETTINGS_MODULE=knowbook_api.settings
ENV PYTHONUNBUFFERED=1

EXPOSE 5000

CMD ["gunicorn", "knowbook_api.wsgi:application", "--bind", "0.0.0.0:5000", "--workers", "2", "--timeout", "120"]
