FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY alembic.ini .
COPY migrations migrations
COPY repair_shop repair_shop
CMD ["python", "-m", "uvicorn", "repair_shop.api.app:app", "--host", "0.0.0.0"]
