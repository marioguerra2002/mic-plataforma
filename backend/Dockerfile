FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --uid 10001 mic && mkdir -p /datos/archivos && chown -R mic /datos
USER mic
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/salud', timeout=4)"
# Aplica las migraciones pendientes de la base de datos y arranca.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.principal:app --host 0.0.0.0 --port 8000 --root-path /api"]
