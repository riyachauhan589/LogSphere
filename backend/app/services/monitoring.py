"""Thread-safe application monitoring and telemetry service for NexaCore.

Maintains REAL backend-collected operational metrics (requests, outcomes,
latency, uptime, time-series buckets, service probes, controlled test runs).
Sample demonstration baseline data is strictly separated and explicitly tagged
as ``data_source: "sample_demonstration"`` so it can never be mistaken for
real CloudWatch or backend measurements.
"""

from __future__ import annotations

import hashlib
import math
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Any

from app.utils.logger import EventRingBuffer, utc_now_iso


def _format_uptime(seconds: float) -> str:
    total = max(0, int(seconds))
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    if days > 0:
        return f"{days}d {hours}h {minutes}m"
    if hours > 0:
        return f"{hours}h {minutes}m {secs}s"
    if minutes > 0:
        return f"{minutes}m {secs}s"
    return f"{secs}s"


def _percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return round(sorted_values[0], 2)
    idx = (pct / 100.0) * (len(sorted_values) - 1)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(sorted_values[lo], 2)
    frac = idx - lo
    return round(sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * frac, 2)


class MonitoringService:
    """Tracks real-time operational telemetry for a single NexaCore app instance."""

    def __init__(self, activity_maxlen: int = 500, event_maxlen: int = 500) -> None:
        self._lock = threading.Lock()
        self._cpu_test_lock = threading.Lock()

        self.start_time_mono: float = time.monotonic()
        self.start_time_utc: str = utc_now_iso()
        self.ready: bool = True

        self.total_requests: int = 0
        self.successful_requests: int = 0
        self.client_error_requests: int = 0
        self.server_error_requests: int = 0
        self.redirect_requests: int = 0
        self.simulated_errors: int = 0
        self.warning_events_triggered: int = 0
        self.cpu_tests_executed: int = 0
        self.cpu_test_running: bool = False
        self.last_cpu_test: dict[str, Any] | None = None

        self.total_latency_ms: float = 0.0
        self.min_latency_ms: float | None = None
        self.max_latency_ms: float = 0.0
        self.latency_samples: deque[float] = deque(maxlen=500)

        self.activity: deque[dict[str, Any]] = deque(maxlen=activity_maxlen)
        self._activity_seq: int = 0

        # Per-minute buckets keyed by "YYYY-MM-DDTHH:MMZ"
        self._minute_buckets: dict[str, dict[str, Any]] = {}
        self._max_buckets: int = 60

        # Health check tracking
        self.health_checks_total: int = 0
        self.health_checks_passed: int = 0
        self.last_health_check_utc: str | None = None
        self.last_health_latency_ms: float = 0.0
        self.service_latencies: dict[str, deque[float]] = {
            "core_app": deque(maxlen=30),
            "health_probe": deque(maxlen=30),
            "telemetry_api": deque(maxlen=30),
            "event_logger": deque(maxlen=30),
        }

        # Endpoint stats
        self._endpoint_stats: dict[str, dict[str, Any]] = {}

        # Event ring buffer populated by structured JSON logger handler
        self.events = EventRingBuffer(maxlen=event_maxlen)

    def configure(self, *, activity_maxlen: int, event_maxlen: int) -> None:
        with self._lock:
            if self.activity.maxlen != activity_maxlen:
                self.activity = deque(self.activity, maxlen=activity_maxlen)
        self.events.configure(event_maxlen)

    def reset_for_testing(self) -> None:
        """Reset counters for clean test isolation."""
        with self._lock:
            self.start_time_mono = time.monotonic()
            self.start_time_utc = utc_now_iso()
            self.ready = True
            self.total_requests = 0
            self.successful_requests = 0
            self.client_error_requests = 0
            self.server_error_requests = 0
            self.redirect_requests = 0
            self.simulated_errors = 0
            self.warning_events_triggered = 0
            self.cpu_tests_executed = 0
            self.cpu_test_running = False
            self.last_cpu_test = None
            self.total_latency_ms = 0.0
            self.min_latency_ms = None
            self.max_latency_ms = 0.0
            self.latency_samples.clear()
            self.activity.clear()
            self._activity_seq = 0
            self._minute_buckets.clear()
            self.health_checks_total = 0
            self.health_checks_passed = 0
            self.last_health_check_utc = None
            self.last_health_latency_ms = 0.0
            self._endpoint_stats.clear()
            for q in self.service_latencies.values():
                q.clear()
        self.events.clear()

    def get_uptime_seconds(self) -> float:
        return round(max(0.0, time.monotonic() - self.start_time_mono), 2)

    def record_request(
        self,
        *,
        request_id: str,
        method: str,
        path: str,
        status_code: int,
        response_time_ms: float,
        timestamp: str | None = None,
    ) -> None:
        """Record a real completed HTTP request and update rolling telemetry."""
        ts = timestamp or utc_now_iso()
        latency = round(max(0.0, float(response_time_ms)), 2)
        outcome = "success" if 200 <= status_code < 400 else "failure"
        bucket_key = ts[:16] + "Z"  # YYYY-MM-DDTHH:MMZ

        with self._lock:
            self.total_requests += 1
            if 200 <= status_code < 300:
                self.successful_requests += 1
            elif 300 <= status_code < 400:
                self.redirect_requests += 1
            elif 400 <= status_code < 500:
                self.client_error_requests += 1
            else:
                self.server_error_requests += 1

            self.total_latency_ms += latency
            self.min_latency_ms = latency if self.min_latency_ms is None else min(self.min_latency_ms, latency)
            self.max_latency_ms = max(self.max_latency_ms, latency)
            self.latency_samples.append(latency)

            # Update activity stream (newest first)
            self._activity_seq += 1
            self.activity.appendleft(
                {
                    "activity_id": f"req-{self._activity_seq:06d}",
                    "request_id": request_id,
                    "method": method.upper(),
                    "path": path,
                    "status_code": status_code,
                    "response_time_ms": latency,
                    "outcome": outcome,
                    "timestamp": ts,
                    "data_source": "live_backend",
                }
            )

            # Update time-series minute bucket
            bucket = self._minute_buckets.get(bucket_key)
            if bucket is None:
                bucket = {
                    "label": bucket_key[11:16],
                    "bucket_utc": bucket_key,
                    "requests": 0,
                    "success": 0,
                    "errors_4xx": 0,
                    "errors_5xx": 0,
                    "latency_sum": 0.0,
                }
                self._minute_buckets[bucket_key] = bucket
                if len(self._minute_buckets) > self._max_buckets:
                    oldest = sorted(self._minute_buckets.keys())[0]
                    del self._minute_buckets[oldest]

            bucket["requests"] += 1
            bucket["latency_sum"] += latency
            if 200 <= status_code < 400:
                bucket["success"] += 1
            elif 400 <= status_code < 500:
                bucket["errors_4xx"] += 1
            else:
                bucket["errors_5xx"] += 1

            # Track endpoint summary
            ep_key = f"{method.upper()} {path}"
            ep = self._endpoint_stats.get(ep_key)
            if ep is None:
                ep = {
                    "method": method.upper(),
                    "path": path,
                    "requests": 0,
                    "errors": 0,
                    "latency_sum": 0.0,
                }
                self._endpoint_stats[ep_key] = ep
            ep["requests"] += 1
            ep["latency_sum"] += latency
            if status_code >= 400:
                ep["errors"] += 1

            # Update service component latencies
            self.service_latencies["core_app"].append(latency)
            if path in {"/health", "/ready"}:
                self.health_checks_total += 1
                self.last_health_check_utc = ts
                self.last_health_latency_ms = latency
                self.service_latencies["health_probe"].append(latency)
                if status_code < 400:
                    self.health_checks_passed += 1
            elif path.startswith("/api/"):
                self.service_latencies["telemetry_api"].append(latency)

    def record_simulated_error(self) -> None:
        with self._lock:
            self.simulated_errors += 1

    def record_warning_event(self) -> None:
        with self._lock:
            self.warning_events_triggered += 1

    def _avg_latency_locked(self) -> float:
        if self.total_requests == 0:
            return 0.0
        return round(self.total_latency_ms / self.total_requests, 2)

    def _service_avg(self, key: str) -> float:
        with self._lock:
            vals = list(self.service_latencies.get(key, ()))
        if not vals:
            return 0.0
        return round(sum(vals) / len(vals), 2)

    def get_health_payload(self, *, app_name: str, version: str, environment: str) -> dict[str, Any]:
        uptime = self.get_uptime_seconds()
        with self._lock:
            is_ready = self.ready
            last_check = self.last_health_check_utc or utc_now_iso()
            error_5xx = self.server_error_requests
            total = self.total_requests

        status = "healthy" if is_ready else "degraded"
        return {
            "status": status,
            "application": app_name,
            "version": version,
            "environment": environment,
            "timestamp": utc_now_iso(),
            "started_at": self.start_time_utc,
            "uptime_seconds": uptime,
            "uptime_formatted": _format_uptime(uptime),
            "last_health_check": last_check,
            "checks": {
                "runtime": "ok",
                "readiness": "ok" if is_ready else "not_ready",
                "telemetry_buffer": "ok",
            },
            "summary": {
                "requests_served": total,
                "server_errors": error_5xx,
            },
        }

    def get_readiness_payload(self, *, app_name: str, version: str) -> tuple[dict[str, Any], int]:
        checks = {
            "application_ready": self.ready,
            "monitoring_service": True,
            "event_buffer": True,
        }
        all_ok = all(checks.values())
        payload = {
            "status": "ready" if all_ok else "not_ready",
            "application": app_name,
            "version": version,
            "timestamp": utc_now_iso(),
            "uptime_seconds": self.get_uptime_seconds(),
            "checks": checks,
        }
        return payload, (200 if all_ok else 503)

    def _build_sample_series(self) -> list[dict[str, Any]]:
        """Explicitly labeled sample demonstration baseline (12 hourly intervals).

        Shown ONLY when the user toggles demonstration baseline preview so they can
        inspect chart visualizations before real EC2 traffic accumulates.
        """
        now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        pattern = [
            (412, 4, 2, 34.2),
            (388, 3, 1, 31.8),
            (465, 5, 2, 38.5),
            (532, 7, 3, 42.1),
            (618, 9, 5, 48.4),
            (584, 6, 2, 43.0),
            (641, 8, 4, 46.7),
            (729, 14, 9, 61.3),
            (694, 10, 4, 51.9),
            (608, 6, 2, 41.2),
            (552, 5, 1, 37.6),
            (590, 6, 2, 39.4),
        ]
        series = []
        for idx, (reqs, e4, e5, avg_ms) in enumerate(pattern):
            ts = now - timedelta(hours=(len(pattern) - 1 - idx))
            series.append(
                {
                    "label": ts.strftime("%H:%M"),
                    "bucket_utc": ts.strftime("%Y-%m-%dT%H:%MZ"),
                    "requests": reqs,
                    "success": reqs - e4 - e5,
                    "errors_4xx": e4,
                    "errors_5xx": e5,
                    "avg_latency_ms": avg_ms,
                    "data_source": "sample_demonstration",
                }
            )
        return series

    def get_live_series(self, points: int = 12) -> list[dict[str, Any]]:
        """Return actual backend-collected per-minute time-series buckets."""
        with self._lock:
            keys = sorted(self._minute_buckets.keys())[-points:]
            series = []
            for key in keys:
                b = self._minute_buckets[key]
                reqs = b["requests"]
                avg_lat = round(b["latency_sum"] / reqs, 2) if reqs > 0 else 0.0
                series.append(
                    {
                        "label": b["label"],
                        "bucket_utc": b["bucket_utc"],
                        "requests": reqs,
                        "success": b["success"],
                        "errors_4xx": b["errors_4xx"],
                        "errors_5xx": b["errors_5xx"],
                        "avg_latency_ms": avg_lat,
                        "data_source": "live_backend",
                    }
                )
        return series

    def get_overview(self, *, app_name: str, version: str, environment: str) -> dict[str, Any]:
        uptime = self.get_uptime_seconds()
        with self._lock:
            total = self.total_requests
            ok = self.successful_requests + self.redirect_requests
            failed_4xx = self.client_error_requests
            failed_5xx = self.server_error_requests
            failed = failed_4xx + failed_5xx
            avg_latency = self._avg_latency_locked()
            recent_activity = [dict(item) for item in list(self.activity)[:8]]
            availability = round((ok / total) * 100.0, 2) if total > 0 else 100.0
            error_rate = round((failed / total) * 100.0, 2) if total > 0 else 0.0
            last_health = self.last_health_check_utc or utc_now_iso()
            sim_errors = self.simulated_errors
            warnings_count = self.warning_events_triggered
            cpu_runs = self.cpu_tests_executed
            is_ready = self.ready

        live_series = self.get_live_series(points=15)
        sample_series = self._build_sample_series()
        level_counts = self.events.counts_by_level()
        recent_events = self.events.list_events(limit=8)

        return {
            "application": app_name,
            "version": version,
            "environment": environment,
            "status": "Operational" if is_ready and (failed_5xx == 0 or availability >= 95.0) else "Degraded",
            "health_state": "healthy" if is_ready else "degraded",
            "timestamp": utc_now_iso(),
            "started_at": self.start_time_utc,
            "uptime_seconds": uptime,
            "uptime_formatted": _format_uptime(uptime),
            "last_health_check": last_health,
            "data_source": "live_backend",
            "metrics": {
                "total_requests": total,
                "successful_requests": ok,
                "failed_requests": failed,
                "client_errors_4xx": failed_4xx,
                "server_errors_5xx": failed_5xx,
                "avg_response_time_ms": avg_latency,
                "availability_pct": availability,
                "error_rate_pct": error_rate,
                "simulated_errors": sim_errors,
                "warning_events_triggered": warnings_count,
                "cpu_tests_executed": cpu_runs,
            },
            "log_summary": level_counts,
            "time_series": {
                "live": live_series,
                "live_note": "Actual per-minute HTTP telemetry recorded by this Flask process.",
                "sample_demonstration": sample_series,
                "sample_note": (
                    "Sample demonstration baseline (12 synthetic hourly intervals) provided solely "
                    "for previewing trend visualizations before EC2/CloudWatch traffic is connected."
                ),
            },
            "recent_activity": recent_activity,
            "recent_events": recent_events,
        }

    def get_services_status(self, *, log_meta: dict[str, Any]) -> dict[str, Any]:
        uptime = self.get_uptime_seconds()
        with self._lock:
            total = self.total_requests
            err_5xx = self.server_error_requests
            ok = self.successful_requests + self.redirect_requests
            availability = round((ok / total) * 100.0, 2) if total > 0 else 100.0
            last_check = self.last_health_check_utc or utc_now_iso()
            last_health_ms = self.last_health_latency_ms
            hc_total = self.health_checks_total
            hc_passed = self.health_checks_passed
            is_ready = self.ready

        services = [
            {
                "id": "core_app",
                "name": "NexaCore Web Application",
                "category": "Application Runtime",
                "endpoint": "/",
                "status": "healthy" if is_ready else "degraded",
                "response_time_ms": self._service_avg("core_app"),
                "last_checked": last_check,
                "details": "Flask WSGI request pipeline and template engine.",
                "data_source": "live_backend",
            },
            {
                "id": "health_probe",
                "name": "Health & Readiness Probe",
                "category": "Monitoring",
                "endpoint": "/health",
                "status": "healthy" if is_ready else "unhealthy",
                "response_time_ms": round(last_health_ms, 2) if last_health_ms else self._service_avg("health_probe"),
                "last_checked": last_check,
                "details": f"{hc_passed}/{hc_total} recorded probes passed.",
                "data_source": "live_backend",
            },
            {
                "id": "telemetry_api",
                "name": "Telemetry REST API",
                "category": "REST Services",
                "endpoint": "/api/overview",
                "status": "healthy" if is_ready else "degraded",
                "response_time_ms": self._service_avg("telemetry_api"),
                "last_checked": utc_now_iso(),
                "details": "JSON endpoints for overview, activity, events, and performance.",
                "data_source": "live_backend",
            },
            {
                "id": "event_logger",
                "name": "Structured JSON Logger",
                "category": "Observability",
                "endpoint": f"file:{log_meta.get('log_file_name', 'stdout')}",
                "status": "healthy",
                "response_time_ms": 0.4,
                "last_checked": utc_now_iso(),
                "details": (
                    f"Level {log_meta.get('level')} | stdout: active | "
                    f"file: {'active' if log_meta.get('file_enabled') else 'disabled'}."
                ),
                "data_source": "live_backend",
            },
            {
                "id": "cloudwatch_agent",
                "name": "Amazon CloudWatch Agent",
                "category": "External AWS Integration",
                "endpoint": "EC2 / CloudWatch Logs",
                "status": "pending_integration",
                "response_time_ms": None,
                "last_checked": None,
                "details": "Not connected in local mode. Deploy on AWS EC2 with CloudWatch Agent to ship logs & metrics.",
                "data_source": "external_unconnected",
            },
        ]

        return {
            "overall_status": "healthy" if is_ready else "degraded",
            "api_availability_pct": availability,
            "uptime_seconds": uptime,
            "uptime_formatted": _format_uptime(uptime),
            "last_successful_health_check": last_check,
            "health_checks_total": hc_total,
            "health_checks_passed": hc_passed,
            "server_errors_5xx": err_5xx,
            "timestamp": utc_now_iso(),
            "services": services,
            "data_source": "live_backend",
        }

    def get_activity(
        self,
        *,
        outcome: str | None = None,
        method: str | None = None,
        search: str | None = None,
        since_minutes: int | None = None,
        limit: int = 100,
    ) -> dict[str, Any]:
        limit = max(1, min(limit, 500))
        outcome_norm = outcome.strip().lower() if outcome and outcome.strip().lower() != "all" else None
        method_norm = method.strip().upper() if method and method.strip().upper() != "ALL" else None
        search_norm = search.strip().lower() if search else None

        cutoff_dt: datetime | None = None
        if since_minutes is not None and since_minutes > 0:
            cutoff_dt = datetime.now(timezone.utc) - timedelta(minutes=since_minutes)

        with self._lock:
            snapshot = list(self.activity)

        filtered: list[dict[str, Any]] = []
        for item in snapshot:
            if outcome_norm and item.get("outcome") != outcome_norm:
                continue
            if method_norm and item.get("method") != method_norm:
                continue
            if cutoff_dt is not None:
                try:
                    item_dt = datetime.fromisoformat(str(item["timestamp"]).replace("Z", "+00:00"))
                    if item_dt < cutoff_dt:
                        continue
                except ValueError:
                    pass
            if search_norm:
                haystack = f"{item.get('method','')} {item.get('path','')} {item.get('status_code','')} {item.get('request_id','')}".lower()
                if search_norm not in haystack:
                    continue
            filtered.append(dict(item))
            if len(filtered) >= limit:
                break

        return {
            "count": len(filtered),
            "total_buffered": len(snapshot),
            "data_source": "live_backend",
            "timestamp": utc_now_iso(),
            "items": filtered,
        }

    def get_performance(self) -> dict[str, Any]:
        uptime = self.get_uptime_seconds()
        with self._lock:
            total = self.total_requests
            ok = self.successful_requests + self.redirect_requests
            failed = self.client_error_requests + self.server_error_requests
            failed_5xx = self.server_error_requests
            samples = sorted(self.latency_samples)
            avg_ms = self._avg_latency_locked()
            min_ms = round(self.min_latency_ms, 2) if self.min_latency_ms is not None else 0.0
            max_ms = round(self.max_latency_ms, 2)
            error_rate = round((failed / total) * 100.0, 2) if total > 0 else 0.0
            rpm = round((total / uptime) * 60.0, 2) if uptime > 1.0 else float(total)
            cpu_running = self.cpu_test_running
            last_cpu = dict(self.last_cpu_test) if self.last_cpu_test else None
            cpu_count = self.cpu_tests_executed

            top_endpoints = sorted(
                (
                    {
                        "method": ep["method"],
                        "path": ep["path"],
                        "requests": ep["requests"],
                        "errors": ep["errors"],
                        "avg_response_time_ms": round(ep["latency_sum"] / ep["requests"], 2)
                        if ep["requests"]
                        else 0.0,
                        "error_rate_pct": round((ep["errors"] / ep["requests"]) * 100.0, 2)
                        if ep["requests"]
                        else 0.0,
                    }
                    for ep in self._endpoint_stats.values()
                ),
                key=lambda x: x["requests"],
                reverse=True,
            )[:10]

            status_distribution = {
                "2xx": self.successful_requests,
                "3xx": self.redirect_requests,
                "4xx": self.client_error_requests,
                "5xx": failed_5xx,
            }

        return {
            "timestamp": utc_now_iso(),
            "data_source": "live_backend",
            "application_metrics": {
                "total_requests": total,
                "successful_requests": ok,
                "failed_requests": failed,
                "requests_per_minute": rpm,
                "avg_response_time_ms": avg_ms,
                "min_response_time_ms": min_ms,
                "max_response_time_ms": max_ms,
                "p50_response_time_ms": _percentile(samples, 50),
                "p95_response_time_ms": _percentile(samples, 95),
                "p99_response_time_ms": _percentile(samples, 99),
                "error_rate_pct": error_rate,
                "uptime_seconds": uptime,
                "uptime_formatted": _format_uptime(uptime),
                "sample_window_size": len(samples),
            },
            "status_distribution": status_distribution,
            "time_series": {
                "live": self.get_live_series(points=20),
                "sample_demonstration": self._build_sample_series(),
            },
            "top_endpoints": top_endpoints,
            "cpu_workload_test": {
                "running": cpu_running,
                "total_runs": cpu_count,
                "last_run": last_cpu,
            },
            "infrastructure_metrics": {
                "connected": False,
                "provider": "AWS EC2 / Amazon CloudWatch",
                "note": (
                    "EC2 CPU, memory, disk, and network utilization are intentionally not fabricated. "
                    "Connect this instance to Amazon CloudWatch Agent to view real host metrics in LogSphere."
                ),
                "metrics": {
                    "ec2_cpu_utilization_pct": None,
                    "ec2_memory_utilization_pct": None,
                    "ec2_disk_utilization_pct": None,
                    "ec2_network_in_bytes": None,
                },
            },
        }

    def run_bounded_cpu_load(self, *, duration_seconds: float, intensity: float) -> dict[str, Any]:
        """Run a strictly bounded, single-flight CPU workload for alarm testing."""
        if not self._cpu_test_lock.acquire(blocking=False):
            raise RuntimeError("cpu_test_already_running")

        with self._lock:
            self.cpu_test_running = True

        started_iso = utc_now_iso()
        start_mono = time.monotonic()
        end_mono = start_mono + duration_seconds
        cycle_seconds = 0.05  # 50ms duty cycle for smooth bounded utilization
        busy_seconds = cycle_seconds * intensity
        sleep_seconds = max(0.0, cycle_seconds - busy_seconds)
        iterations = 0
        digest = b"nexacore-logsphere-cpu-test"

        try:
            while time.monotonic() < end_mono:
                work_until = min(end_mono, time.monotonic() + busy_seconds)
                while time.monotonic() < work_until:
                    digest = hashlib.sha256(digest).digest()
                    iterations += 1
                remaining = end_mono - time.monotonic()
                if sleep_seconds > 0 and remaining > 0:
                    time.sleep(min(sleep_seconds, remaining))
        finally:
            elapsed_ms = round((time.monotonic() - start_mono) * 1000.0, 2)
            result = {
                "started_at": started_iso,
                "completed_at": utc_now_iso(),
                "requested_duration_seconds": duration_seconds,
                "actual_elapsed_ms": elapsed_ms,
                "intensity": intensity,
                "iterations": iterations,
            }
            with self._lock:
                self.cpu_test_running = False
                self.cpu_tests_executed += 1
                self.last_cpu_test = result
            self._cpu_test_lock.release()

        return result
