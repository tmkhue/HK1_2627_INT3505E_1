"""Generate local lab traffic for the Grafana RED dashboard."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def send(base_url, path, expected, method="GET"):
    request = Request(f"{base_url}{path}", method=method)
    try:
        with urlopen(request, timeout=5) as response:
            status = response.status
    except HTTPError as error:
        with error:
            status = error.code
    if status != expected:
        raise RuntimeError(f"{method} {path}: expected {expected}, received {status}")


def slow_traffic(base_url, started, deadline):
    while monotonic() < deadline:
        send(base_url, "/lab/slow", 200)
        if monotonic() - started < 35:
            sleep(1.5)


def fast_traffic(base_url, started, deadline):
    count = 0
    while monotonic() < deadline:
        phase = int((monotonic() - started) // 25) % 5
        interval = (0.24, 0.17, 0.20, 0.14, 0.23)[phase]
        error_period = (17, 11, 13, 7, 9)[phase]
        count += 1
        if count % error_period == 0:
            send(base_url, "/lab/error", 503)
        elif count % 3 == 0:
            send(base_url, "/orders", 201, method="POST")
        else:
            send(base_url, "/", 200)
        sleep(interval)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--seconds", type=int, default=420)
    args = parser.parse_args()
    if args.seconds <= 0:
        parser.error("--seconds must be positive")

    base_url = args.url.rstrip("/")
    send(base_url, "/lab/error", 503)
    started = monotonic()
    deadline = started + args.seconds
    with ThreadPoolExecutor(max_workers=2) as threads:
        slow = threads.submit(slow_traffic, base_url, started, deadline)
        fast_traffic(base_url, started, deadline)
        slow.result()
    print(f"Generated {args.seconds}s of lab traffic.")


if __name__ == "__main__":
    main()
