# Two images: "api" stays small because only "jobs" contains JobSpy and pandas.
FROM python:3.11-slim AS base
WORKDIR /app/backend
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN useradd --uid 1000 app
COPY backend/requirements*.txt ./

FROM base AS jobs
COPY packages /app/packages
RUN pip install --no-cache-dir -r requirements-jobs.txt
COPY backend/alembic.ini ./
COPY backend/alembic ./alembic
COPY backend/app ./app
COPY taxonomy /app/taxonomy
USER app
CMD ["python", "-m", "app.cli", "run"]

FROM base AS api
RUN pip install --no-cache-dir -r requirements-api.txt
COPY backend/alembic.ini ./
COPY backend/alembic ./alembic
COPY backend/app ./app
COPY taxonomy /app/taxonomy
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"
CMD ["sh", "-c", "python -m app.cli migrate && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
