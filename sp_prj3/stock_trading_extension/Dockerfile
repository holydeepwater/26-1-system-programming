FROM node:22-bookworm-slim AS frontend
WORKDIR /src
COPY frontend/ ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi && npm run build

FROM python:3.11-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends gcc make libc6-dev libgomp1 ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements-core.txt ./
RUN pip install --no-cache-dir -r requirements-core.txt
COPY . .
COPY --from=frontend /src/dist ./frontend/dist
RUN make stockserver && useradd -m -u 10001 quant && mkdir -p data/processed data/strategies data/raw runtime && chown -R quant:quant /app
USER quant
ENV HOME=/home/quant QUANT_PYTHON=/usr/local/bin/python QUANT_HOST=0.0.0.0 PYTHONUNBUFFERED=1
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/',timeout=3).read()"
CMD ["bash","scripts/start.sh"]
