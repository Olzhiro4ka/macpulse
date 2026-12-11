#!/usr/bin/env python3
"""Measure a dedicated running native MacPulse instance, without logging its data."""

import argparse
import concurrent.futures
import json
import statistics
import time
import urllib.request

import psutil


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--seconds", type=int, default=30)
    parser.add_argument("--requests", type=int, default=250)
    args = parser.parse_args()
    process = psutil.Process(args.pid)
    base = f"http://127.0.0.1:{args.port}"
    assert json.load(urllib.request.urlopen(f"{base}/health", timeout=5))["mode"] == "native"
    samples = [process.cpu_percent(interval=1) for _ in range(args.seconds)]
    rss = process.memory_info().rss

    def request(_):
        start = time.perf_counter()
        with urllib.request.urlopen(f"{base}/api/live", timeout=5) as response:
            response.read()
        return 1000 * (time.perf_counter() - start)

    measurements = [request(index) for index in range(args.requests)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        parallel = list(pool.map(request, range(args.requests)))
    print(
        json.dumps(
            {
                "cpu_median_percent_one_core": statistics.median(samples),
                "rss_decimal_mb": round(rss / 10**6, 2),
                "api_p95_ms_serial": round(statistics.quantiles(measurements, n=100)[94], 2),
                "api_p95_ms_8_workers": round(statistics.quantiles(parallel, n=100)[94], 2),
                "cpu_seconds": args.seconds,
                "requests_per_mode": args.requests,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
