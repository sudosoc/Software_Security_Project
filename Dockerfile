FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY run.py .
COPY secureshop ./secureshop

# The app runs as this account. It can only write to the database folder.
RUN useradd --system --no-create-home app && mkdir -p /app/instance && chown app:app /app/instance

EXPOSE 5000
# Start as root only to fix ownership of an existing database volume, then drop to "app".
# One worker: SQLite + a single process keeps the lab simple.
# --reload restarts the app when files in /app/secureshop change.
CMD ["sh", "-c", "chown -R app:app /app/instance && exec setpriv --reuid=app --regid=app --clear-groups gunicorn --reload -w 1 --threads 4 -b 0.0.0.0:5000 run:app"]
