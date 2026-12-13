FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
# LightGBM needs libgomp at runtime
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY python-engine/requirements.txt python-engine/requirements.txt
RUN pip install --no-cache-dir -r python-engine/requirements.txt
COPY shared shared
COPY python-engine python-engine
WORKDIR /srv/python-engine
ENV ENVIRONMENT=production SPORTS_REGISTRY_PATH=/srv/shared/sports.json MODEL_REGISTRY_PATH=/srv/python-engine/var/model_registry.json
RUN useradd -m app && mkdir -p var && chown -R app var
USER app
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request;urllib.request.urlopen('http://localhost:8000/health')" || exit 1
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
