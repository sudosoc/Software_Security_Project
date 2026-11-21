FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY run.py .
COPY secureshop ./secureshop

# SQLite database lives here (mounted as a volume by docker-compose).
RUN mkdir -p /app/instance

EXPOSE 5000

# One worker: SQLite + a single process keeps the lab simple.
# --reload restarts the app when files in /app/secureshop change.
CMD ["gunicorn", "--reload", "-w", "1", "-b", "0.0.0.0:5000", "run:app"]
