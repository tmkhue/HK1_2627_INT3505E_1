import os
from time import sleep
from uuid import uuid4

from flask import Flask
from prometheus_flask_exporter import PrometheusMetrics
from prometheus_flask_exporter.multiprocess import GunicornPrometheusMetrics

app = Flask(__name__)
metrics_class = GunicornPrometheusMetrics if os.environ.get("PROMETHEUS_MULTIPROC_DIR") else PrometheusMetrics
metrics_class(
    app,
    group_by="endpoint",
    excluded_paths=[r"^/(metrics|readyz)$"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 0.75, 1, 1.25, 1.5, 2.5, 5),
)


@app.get("/")
def index():
    return {"service": "api_session_10"}


@app.get("/readyz")
def readiness():
    return {"status": "ready"}


@app.post("/orders")
def create_order():
    return {"id": uuid4().hex}, 201


if os.environ.get("LAB_TRAFFIC") == "1":
    @app.get("/lab/slow")
    def lab_slow():
        sleep(1.4)
        return {"status": "ok"}

    @app.get("/lab/error")
    def lab_error():
        return {"error": "demo unavailable"}, 503


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8001)

