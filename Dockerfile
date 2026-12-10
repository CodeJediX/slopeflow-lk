FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PORT=8080
ENV FLOODSENTINEL_DB_PATH=/data/pilot-demo.sqlite3

COPY requirements-pilot.txt requirements-google.txt ./
RUN pip install --no-cache-dir -r requirements-google.txt

COPY backend /app/backend
COPY apps/windows/src/renderer /app/apps/windows/src/renderer
RUN useradd -u 10001 --no-create-home floodsentinel && mkdir /data && chown floodsentinel /data
USER floodsentinel

CMD ["sh", "-c", "exec uvicorn backend.app.pilot:app --host 0.0.0.0 --port ${PORT}"]
