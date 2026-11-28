FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=secret,id=build_ca \
    if [ -f /run/secrets/build_ca ]; then export PIP_CERT=/run/secrets/build_ca; fi; \
    pip install --disable-pip-version-check --no-cache-dir --require-hashes -r requirements.txt
COPY --chown=10001:10001 backend backend
COPY --chown=10001:10001 alembic.ini bootstrap.py ./
USER 10001
EXPOSE 8010
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8010", "--no-access-log"]
