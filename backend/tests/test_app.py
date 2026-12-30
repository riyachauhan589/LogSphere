"""Comprehensive automated backend tests for NexaCore.

Compatible with both ``pytest`` and standard library ``python -m unittest``.
"""

from __future__ import annotations

import json
import unittest

from app import create_app
from app.utils.logger import sanitize_record_dict

TOKEN = "test-control-token-nexacore"


class NexaCoreBackendTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app = create_app("testing")
        self.app.extensions["monitoring"].reset_for_testing()
        self.client = self.app.test_client()

    # ------------------------------------------------------------------
    # Frontend HTML pages
    # ------------------------------------------------------------------
    def test_homepage_and_all_pages_render(self) -> None:
        pages = [
            ("/", b"Overview Dashboard"),
            ("/dashboard", b"Overview Dashboard"),
            ("/service-health", b"Service Health"),
            ("/activity", b"API Activity"),
            ("/logs", b"System Logs"),
            ("/performance", b"System Performance"),
            ("/settings", b"Settings &amp; Diagnostics"),
        ]
        for path, expected in pages:
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200, msg=f"Expected 200 for {path}")
            self.assertIn(expected, resp.data)
            self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")
            self.assertIn("X-Request-ID", resp.headers)

    # ------------------------------------------------------------------
    # Health & Readiness Endpoints
    # ------------------------------------------------------------------
    def test_health_endpoint(self) -> None:
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["status"], "healthy")
        self.assertEqual(data["application"], "NexaCore")
        self.assertIn("version", data)
        self.assertIn("timestamp", data)
        self.assertIn("uptime_seconds", data)
        self.assertGreaterEqual(data["uptime_seconds"], 0)

    def test_readiness_endpoint_ok_and_degraded(self) -> None:
        resp = self.client.get("/ready")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["status"], "ready")

        # Simulate application not ready
        self.app.extensions["monitoring"].ready = False
        resp_down = self.client.get("/ready")
        self.assertEqual(resp_down.status_code, 503)
        self.assertEqual(resp_down.get_json()["status"], "not_ready")

        resp_health_down = self.client.get("/health")
        self.assertEqual(resp_health_down.status_code, 503)
        self.assertEqual(resp_health_down.get_json()["status"], "degraded")

    # ------------------------------------------------------------------
    # Monitoring REST APIs
    # ------------------------------------------------------------------
    def test_overview_api(self) -> None:
        self.client.get("/health")
        resp = self.client.get("/api/overview")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["data_source"], "live_backend")
        self.assertIn("metrics", data)
        self.assertGreaterEqual(data["metrics"]["total_requests"], 1)
        self.assertIn("live", data["time_series"])
        self.assertIn("sample_demonstration", data["time_series"])
        self.assertEqual(
            data["time_series"]["sample_demonstration"][0]["data_source"],
            "sample_demonstration",
        )

    def test_activity_api_and_filters(self) -> None:
        self.client.get("/health")
        self.client.get("/api/nonexistent-path-xyz")

        all_resp = self.client.get("/api/activity")
        self.assertEqual(all_resp.status_code, 200)
        payload = all_resp.get_json()
        self.assertGreaterEqual(payload["count"], 2)

        fail_resp = self.client.get("/api/activity?outcome=failure")
        fail_items = fail_resp.get_json()["items"]
        self.assertTrue(len(fail_items) >= 1)
        self.assertTrue(all(item["status_code"] >= 400 for item in fail_items))

        method_resp = self.client.get("/api/activity?method=POST")
        self.assertEqual(method_resp.get_json()["count"], 0)

    def test_events_api_and_filters(self) -> None:
        self.client.get("/health")
        self.client.post(
            "/api/test/warning",
            headers={"X-Demo-Token": TOKEN},
            json={"message": "Unit test warning signal"},
        )
        resp = self.client.get("/api/events?level=WARNING&search=Unit%20test")
        self.assertEqual(resp.status_code, 200)
        items = resp.get_json()["items"]
        self.assertTrue(any("Unit test warning signal" in i["message"] for i in items))
        # Ensure secrets/stack traces are never present
        serialized = json.dumps(items)
        self.assertNotIn(TOKEN, serialized)
        self.assertNotIn("Traceback", serialized)

    def test_performance_services_and_settings_apis(self) -> None:
        self.client.get("/health")
        perf = self.client.get("/api/performance").get_json()
        self.assertIn("application_metrics", perf)
        self.assertFalse(perf["infrastructure_metrics"]["connected"])
        self.assertIsNone(perf["infrastructure_metrics"]["metrics"]["ec2_cpu_utilization_pct"])

        svc = self.client.get("/api/services").get_json()
        self.assertEqual(svc["overall_status"], "healthy")
        self.assertTrue(len(svc["services"]) >= 4)

        settings = self.client.get("/api/settings").get_json()
        self.assertTrue(settings["diagnostics"]["control_token_configured"])
        self.assertNotIn(TOKEN, json.dumps(settings))

    # ------------------------------------------------------------------
    # Error Handling
    # ------------------------------------------------------------------
    def test_404_json_and_html(self) -> None:
        api_404 = self.client.get("/api/does-not-exist")
        self.assertEqual(api_404.status_code, 404)
        self.assertEqual(api_404.get_json()["error"], "not_found")

        html_404 = self.client.get("/page-does-not-exist", headers={"Accept": "text/html"})
        self.assertEqual(html_404.status_code, 404)
        self.assertIn(b"Resource Not Found", html_404.data)

    # ------------------------------------------------------------------
    # Controlled Test Endpoint Authorization & Validation
    # ------------------------------------------------------------------
    def test_test_endpoints_require_post_method(self) -> None:
        for path in ("/api/test/warning", "/api/test/error", "/api/test/cpu-load"):
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 405, msg=f"GET {path} must return 405")

    def test_test_endpoints_reject_missing_and_invalid_token(self) -> None:
        for path in ("/api/test/warning", "/api/test/error", "/api/test/cpu-load"):
            missing = self.client.post(path, json={})
            self.assertEqual(missing.status_code, 401, msg=f"Missing token on {path}")

            wrong = self.client.post(path, headers={"X-Demo-Token": "wrong-token"}, json={})
            self.assertEqual(wrong.status_code, 403, msg=f"Invalid token on {path}")

    def test_test_endpoints_fail_closed_when_token_unconfigured(self) -> None:
        self.app.config["DEMO_CONTROL_TOKEN"] = ""
        resp = self.client.post("/api/test/warning", headers={"X-Demo-Token": "anything"}, json={})
        self.assertEqual(resp.status_code, 503)

    def test_controlled_error_keeps_app_healthy(self) -> None:
        resp = self.client.post(
            "/api/test/error",
            headers={"X-Demo-Token": TOKEN},
            json={"message": "Controlled alarm test", "severity": "ERROR", "status_code": 500},
        )
        self.assertEqual(resp.status_code, 500)
        body = resp.get_json()
        self.assertTrue(body["simulated"])
        self.assertTrue(body["application_healthy"])

        # App must still respond healthy immediately afterward
        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.get_json()["status"], "healthy")

    def test_controlled_endpoint_input_validation(self) -> None:
        bad_severity = self.client.post(
            "/api/test/error",
            headers={"X-Demo-Token": TOKEN},
            json={"severity": "INVALID"},
        )
        self.assertEqual(bad_severity.status_code, 400)

        bad_status = self.client.post(
            "/api/test/error",
            headers={"X-Demo-Token": TOKEN},
            json={"status_code": 200},
        )
        self.assertEqual(bad_status.status_code, 400)

        over_limit_cpu = self.client.post(
            "/api/test/cpu-load",
            headers={"X-Demo-Token": TOKEN},
            json={"duration_seconds": 999, "intensity": 0.5},
        )
        self.assertEqual(over_limit_cpu.status_code, 400)

        invalid_json = self.client.post(
            "/api/test/warning",
            headers={"X-Demo-Token": TOKEN, "Content-Type": "application/json"},
            data="[not-an-object]",
        )
        self.assertEqual(invalid_json.status_code, 400)

    def test_bounded_cpu_load_executes_successfully(self) -> None:
        resp = self.client.post(
            "/api/test/cpu-load",
            headers={"Authorization": f"Bearer {TOKEN}"},
            json={"duration_seconds": 0.5, "intensity": 0.4},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertEqual(body["status"], "cpu_test_completed")
        self.assertGreater(body["result"]["iterations"], 0)
        self.assertGreaterEqual(body["result"]["actual_elapsed_ms"], 400)

    def test_sensitive_key_redaction(self) -> None:
        sanitized = sanitize_record_dict(
            {
                "message": "ok",
                "authorization": "Bearer super-secret",
                "demo_control_token": "abc123",
                "password": "hunter2",
                "safe_key": "visible",
            }
        )
        self.assertEqual(sanitized["authorization"], "[REDACTED]")
        self.assertEqual(sanitized["demo_control_token"], "[REDACTED]")
        self.assertEqual(sanitized["password"], "[REDACTED]")
        self.assertEqual(sanitized["safe_key"], "visible")

    def test_backend_only_mode_without_frontend(self) -> None:
        from pathlib import Path
        import app as app_pkg
        from config import TestingConfig

        orig = TestingConfig.FRONTEND_DIR
        try:
            TestingConfig.FRONTEND_DIR = str(Path("/nonexistent-frontend-dir"))
            standalone = app_pkg.create_app("testing")
            self.assertFalse(standalone.config["UI_AVAILABLE"])
            sc = standalone.test_client()
            root = sc.get("/")
            self.assertEqual(root.status_code, 200)
            self.assertEqual(root.get_json()["mode"], "backend_only")
            self.assertEqual(sc.get("/health").status_code, 200)
            self.assertEqual(sc.get("/nonexistent").status_code, 404)
            self.assertEqual(sc.get("/nonexistent").get_json()["error"], "not_found")
        finally:
            TestingConfig.FRONTEND_DIR = orig


if __name__ == "__main__":
    unittest.main()
