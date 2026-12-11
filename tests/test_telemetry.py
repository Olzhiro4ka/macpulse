import json
import logging

from macpulse.telemetry import ServiceStats, configure_logging


def test_http_metrics_and_errors(client):
    client.get("/api/live")
    client.get("/api/live", headers={"Host": "example.test"})
    metrics = client.get("/metrics").text
    assert "macpulse_http_requests_total " in metrics
    assert 'macpulse_http_errors_total{class="4xx"} 1' in metrics
    assert 'macpulse_http_duration_seconds_bucket{le="+Inf"} ' in metrics
    assert "example.test" not in metrics


def test_rotating_log(tmp_path):
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    try:
        configure_logging(tmp_path, "demo")
        logger = logging.getLogger("macpulse.tests")
        logger.info("example", extra={"http": {"status": 202}})
        output = json.loads((tmp_path / "demo.log").read_text())
        assert output["http"] == {"status": 202}
        assert output["message"] == "example"
        file = root.handlers[0]
        file.maxBytes = 1
        logger.info("next request")
        assert (tmp_path / "demo.log.1").is_file()
    finally:
        for handler in root.handlers[:]:
            if handler not in handlers:
                handler.close()
        root.handlers = handlers
        root.setLevel(level)


def test_histogram_buckets():
    stats = ServiceStats()
    stats.observe(0.2, 500)
    output = stats.render()
    assert 'macpulse_http_duration_seconds_bucket{le="0.1"} 0' in output
    assert 'macpulse_http_duration_seconds_bucket{le="0.25"} 1' in output
    assert 'macpulse_http_errors_total{class="5xx"} 1' in output
