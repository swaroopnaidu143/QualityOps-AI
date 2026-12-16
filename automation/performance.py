"""Fixed Locust smoke profile for the private QualityShop application."""

import contextlib
import io
import json
import time

import gevent
from locust import HttpUser, constant_pacing, task
from locust.env import Environment

from automation.target import TARGET

PROFILE = "qualityshop-read-smoke-v1"
USERS = 2
SECONDS = 12


class ShopReader(HttpUser):
    host = TARGET
    wait_time = constant_pacing(1)

    def on_start(self):
        self.client.trust_env = False

    @task
    def read(self):
        with self.client.get(
            "/api/products?limit=8", name="catalog", timeout=2, allow_redirects=False, catch_response=True
        ) as response:
            if response.status_code != 200:
                response.failure("Unexpected catalog response")


def measure():
    env = Environment(user_classes=[ShopReader], host=TARGET, stop_timeout=2)
    runner = env.create_local_runner()
    start = time.monotonic()
    peak = 0
    try:
        runner.start(USERS, spawn_rate=2)
        while time.monotonic() - start < SECONDS:
            peak = max(peak, runner.user_count)
            gevent.sleep(0.25)
    finally:
        runner.quit()
    duration = time.monotonic() - start
    stat = env.stats.total
    requests, errors = stat.num_requests, stat.num_failures
    if not requests or not peak:
        raise RuntimeError("No load measurements were recorded")
    return {
        "profile": PROFILE,
        "requests": requests,
        "errors": errors,
        "concurrent_users": peak,
        "duration_seconds": round(duration, 3),
        "requests_per_second": round(requests / duration, 3),
        "average_ms": round(stat.avg_response_time, 3),
        "p50_ms": stat.get_response_time_percentile(0.50),
        "p95_ms": stat.get_response_time_percentile(0.95),
        "p99_ms": stat.get_response_time_percentile(0.99),
        "error_rate_percent": round(100 * errors / requests, 3),
        "throughput_bytes_per_second": round(stat.total_content_length / duration, 3),
    }


if __name__ == "__main__":
    # Keep library diagnostics and response data out of the measurable output channel.
    with contextlib.redirect_stdout(io.StringIO()):
        result = measure()
    print(json.dumps(result))
