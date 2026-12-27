FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    AGORA_HOME=/data

WORKDIR /app

COPY pyproject.toml README.md LICENSE ./
COPY agora ./agora

RUN pip install .

RUN mkdir -p /data
VOLUME ["/data"]
EXPOSE 8765

# Mot de passe optionnel : -e AGORA_PASSWORD=... (recommandé si l'app est exposée)
CMD ["agora", "--host", "0.0.0.0", "--port", "8765", "--no-browser"]
