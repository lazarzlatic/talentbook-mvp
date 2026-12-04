FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-dev.txt
COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY data ./data
COPY tests ./tests
EXPOSE 8000
# Runs migrations (alembic upgrade head); on an EMPTY database also loads MKB-10, organizations,
# users and demo data. An existing database is left as it is.
CMD ["sh", "-c", "python -m app.seed && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
