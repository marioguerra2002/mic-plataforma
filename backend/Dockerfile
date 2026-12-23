FROM ubuntu:24.04
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PATH=/entorno/bin:$PATH
# libgl1 la necesita la biblioteca de sólidos 3D (OpenCASCADE), aunque no se abra ninguna ventana.
RUN apt-get update \
  && apt-get install -y --no-install-recommends python3 python3-venv libgl1 \
  && rm -rf /var/lib/apt/lists/* \
  && python3 -m venv /entorno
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
