FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app/backend

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY frontend /app/frontend

# База и резервные копии лежат в /data: сюда нужно подключить постоянный том
ENV DATA_DIR=/data
RUN mkdir -p /data

# Один процесс: бот в режиме polling не может работать в нескольких экземплярах
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
