FROM python:3.10-slim

WORKDIR /app

# Dependências de build mínimas (removidas após instalação)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8004

# Gunicorn + worker Uvicorn para rodar FastAPI async em produção
CMD ["gunicorn", "main:app", \
     "--workers", "2", \
     "--worker-class", "uvicorn.workers.UvicornWorker", \
     "--bind", "0.0.0.0:8004", \
     "--timeout", "60"]
