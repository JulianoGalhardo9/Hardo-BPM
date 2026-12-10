# Hardo BPM em um container: telas + sistema num processo só (porta 8000).
#
#   docker compose up -d                      (veja docker-compose.yml e docs/GUIA.md)
#
# Para ligar a bancos SQL Server, construa com o driver ODBC da Microsoft (aceitando a licença
# dele): docker compose build --build-arg SQLSERVER=1

# ---------- 1. telas (React) ----------
FROM node:22-bookworm-slim AS telas
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---------- 2. sistema (Python) ----------
FROM python:3.12-slim-bookworm
ARG SQLSERVER=0
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/backend/.venv

# unixODBC sempre (o pyodbc precisa); o driver do SQL Server só com SQLSERVER=1
RUN apt-get update \
 && apt-get install -y --no-install-recommends unixodbc ca-certificates curl gnupg \
 && if [ "$SQLSERVER" = "1" ]; then \
      curl -fsSL https://packages.microsoft.com/keys/microsoft.asc \
        | gpg --dearmor -o /usr/share/keyrings/microsoft.gpg \
   && echo "deb [signed-by=/usr/share/keyrings/microsoft.gpg] https://packages.microsoft.com/debian/12/prod bookworm main" \
        > /etc/apt/sources.list.d/microsoft.list \
   && apt-get update && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18; \
    fi \
 && apt-get purge -y gnupg && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv

WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/app ./app
COPY --from=telas /app/frontend/dist /app/frontend/dist

# usuário sem privilégios; a pasta dados guarda o banco SQLite e fica num volume
RUN useradd --system --uid 10001 --home-dir /app hardo \
 && mkdir -p /app/backend/dados \
 && chown -R hardo:hardo /app/backend/dados
USER hardo

ENV PATH="/app/backend/.venv/bin:$PATH" \
    BPM_AMBIENTE=prod \
    BPM_DATABASE_URL=sqlite:///dados/hardo.db \
    BPM_PASTA_TELAS=/app/frontend/dist \
    FORWARDED_ALLOW_IPS=127.0.0.1
VOLUME ["/app/backend/dados"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
