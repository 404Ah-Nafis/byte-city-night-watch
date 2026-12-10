# Run a single ledger writer with a durable volume mounted at /var/lib/night-watch.
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000 \
    NIGHT_WATCH_DB=/var/lib/night-watch/decisions.sqlite3
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && mkdir -p /var/lib/night-watch && chown 65532:65532 /var/lib/night-watch
COPY app.py facts.py rules.py compiler.py validation.py journal.py ./
USER 65532:65532
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=15s CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ['PORT']+'/health',timeout=2).close()"
CMD ["python", "app.py"]
