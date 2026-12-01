# Builder: dependencies trong venv
FROM python:3.12-slim-bookworm AS build
WORKDIR /app
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Runtime: cùng Python ABI, non-root
FROM python:3.12-slim-bookworm
ENV PATH="/opt/venv/bin:$PATH"
COPY --from=build /opt/venv /opt/venv
WORKDIR /app
COPY app.py gunicorn.conf.py ./
USER 65532:65532
EXPOSE 8000
CMD ["sh", "-c", "PROMETHEUS_MULTIPROC_DIR=$(mktemp -d) && export PROMETHEUS_MULTIPROC_DIR && exec gunicorn --config gunicorn.conf.py app:app"]
