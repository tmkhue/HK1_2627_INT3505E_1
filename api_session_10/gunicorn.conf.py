from prometheus_flask_exporter.multiprocess import GunicornPrometheusMetrics

bind = "0.0.0.0:8000"
workers = 2
threads = 2
control_socket_disable = True


def when_ready(server):
    GunicornPrometheusMetrics.start_http_server_when_ready(9100)


def child_exit(server, worker):
    GunicornPrometheusMetrics.mark_process_dead_on_child_exit(worker.pid)
