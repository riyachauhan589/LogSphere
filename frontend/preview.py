"""Standalone UI preview server for NexaCore_Frontend.

This lightweight Flask server lets you inspect all NexaCore HTML pages, CSS,
JavaScript, and Chart.js visualizations independently after extracting
``NexaCore_Frontend.zip``.

All API endpoints here serve CLEARLY LABELED preview/sample data for UI
inspection only. For real telemetry, structured JSON logging, and controlled
failure simulation, run ``NexaCore_Backend`` alongside ``frontend/``.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

from flask import Blueprint, Flask, jsonify, render_template

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static"),
)
app.secret_key = os.getenv("PREVIEW_SECRET_KEY", "nexacore-frontend-preview-only")

# Match the blueprint names used in base.html url_for() calls
main_bp = Blueprint("main", __name__)
health_bp = Blueprint("health", __name__)
api_bp = Blueprint("api", __name__, url_prefix="/api")


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _sample_series() -> list[dict]:
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    pattern = [
        (412, 4, 2, 34.2), (388, 3, 1, 31.8), (465, 5, 2, 38.5), (532, 7, 3, 42.1),
        (618, 9, 5, 48.4), (584, 6, 2, 43.0), (641, 8, 4, 46.7), (729, 14, 9, 61.3),
        (694, 10, 4, 51.9), (608, 6, 2, 41.2), (552, 5, 1, 37.6), (590, 6, 2, 39.4),
    ]
    return [
        {
            "label": (now - timedelta(hours=len(pattern) - 1 - i)).strftime("%H:%M"),
            "bucket_utc": (now - timedelta(hours=len(pattern) - 1 - i)).strftime("%Y-%m-%dT%H:%MZ"),
            "requests": r,
            "success": r - e4 - e5,
            "errors_4xx": e4,
            "errors_5xx": e5,
            "avg_latency_ms": lat,
            "data_source": "sample_demonstration",
        }
        for i, (r, e4, e5, lat) in enumerate(pattern)
    ]


@app.context_processor
def inject_globals():
    return {
        "app_name": "NexaCore",
        "app_version": "2.4.0",
        "app_env": "preview",
        "deployment_region": "local-preview",
        "csrf_token": "preview-mode-token",
    }


@main_bp.get("/")
@main_bp.get("/dashboard")
def dashboard():
    return render_template("dashboard.html", active_page="dashboard", page_title="Overview Dashboard", breadcrumb="Overview Dashboard")


@main_bp.get("/service-health")
def service_health():
    return render_template("health.html", active_page="health", page_title="Service Health", breadcrumb="Service Health")


@main_bp.get("/activity")
def activity():
    return render_template("activity.html", active_page="activity", page_title="API Activity", breadcrumb="API Activity")


@main_bp.get("/logs")
def logs():
    return render_template("logs.html", active_page="logs", page_title="System Logs", breadcrumb="System Logs")


@main_bp.get("/performance")
def performance():
    return render_template("performance.html", active_page="performance", page_title="System Performance", breadcrumb="System Performance")


@main_bp.get("/settings")
def settings():
    return render_template("settings.html", active_page="settings", page_title="Settings & Diagnostics", breadcrumb="Settings")


# --- Preview-only mock API adapters ---
@health_bp.get("/health")
def health_check():
    return jsonify({
        "status": "healthy",
        "application": "NexaCore (Frontend Preview)",
        "version": "2.4.0",
        "environment": "preview",
        "timestamp": _now_iso(),
        "uptime_seconds": 120,
        "uptime_formatted": "2m 0s",
        "note": "Preview mode stub — connect NexaCore_Backend for real health checks.",
    }), 200


@health_bp.get("/ready")
def readiness_check():
    return jsonify({"status": "ready", "mode": "frontend_preview", "timestamp": _now_iso()}), 200


@api_bp.get("/overview")
def overview():
    s = _sample_series()
    return jsonify({
        "application": "NexaCore",
        "version": "2.4.0",
        "environment": "preview",
        "status": "Preview Mode",
        "health_state": "healthy",
        "timestamp": _now_iso(),
        "uptime_formatted": "2m 0s",
        "data_source": "sample_demonstration",
        "metrics": {
            "total_requests": 6813,
            "successful_requests": 6693,
            "failed_requests": 120,
            "avg_response_time_ms": 43.0,
            "availability_pct": 98.24,
            "error_rate_pct": 1.76,
            "simulated_errors": 0,
            "warning_events_triggered": 0,
            "cpu_tests_executed": 0,
        },
        "log_summary": {"INFO": 18, "WARNING": 2, "ERROR": 1, "CRITICAL": 0},
        "time_series": {"live": s, "sample_demonstration": s},
        "recent_activity": [
            {"method": "GET", "path": "/api/overview", "status_code": 200, "response_time_ms": 4.2, "timestamp": _now_iso()},
            {"method": "GET", "path": "/health", "status_code": 200, "response_time_ms": 1.4, "timestamp": _now_iso()},
        ],
        "recent_events": [
            {"level": "INFO", "event": "preview_mode", "module": "frontend.preview", "message": "Standalone UI preview active (sample data only).", "timestamp": _now_iso()},
        ],
    })


@api_bp.get("/services")
def services():
    return jsonify({
        "overall_status": "healthy",
        "api_availability_pct": 98.24,
        "services": [
            {"name": "NexaCore Frontend Preview", "category": "UI Preview", "endpoint": "/", "status": "healthy", "response_time_ms": 2.1, "details": "Serving Jinja2 templates and static assets."},
            {"name": "NexaCore Backend API", "category": "Backend", "endpoint": "Not Attached", "status": "pending_integration", "response_time_ms": None, "details": "Extract NexaCore_Backend alongside frontend/ for real APIs."},
        ],
    })


@api_bp.get("/activity")
def api_activity():
    items = [
        {"request_id": "preview-req-001", "method": "GET", "path": "/api/overview", "status_code": 200, "outcome": "success", "response_time_ms": 4.2, "timestamp": _now_iso()},
        {"request_id": "preview-req-002", "method": "GET", "path": "/health", "status_code": 200, "outcome": "success", "response_time_ms": 1.1, "timestamp": _now_iso()},
    ]
    return jsonify({"count": len(items), "total_buffered": len(items), "data_source": "sample_demonstration", "items": items})


@api_bp.get("/events")
def api_events():
    items = [
        {"event_id": "evt-000001", "level": "INFO", "event": "preview_mode", "module": "frontend.preview", "message": "UI preview running with sample data.", "timestamp": _now_iso()},
        {"event_id": "evt-000002", "level": "WARNING", "event": "backend_detached", "module": "frontend.preview", "message": "Real backend telemetry is disabled in standalone frontend preview.", "timestamp": _now_iso()},
    ]
    return jsonify({"count": len(items), "total_buffered": len(items), "level_counts": {"INFO": 1, "WARNING": 1, "ERROR": 0, "CRITICAL": 0}, "modules": ["frontend.preview"], "items": items})


@api_bp.get("/performance")
def api_performance():
    s = _sample_series()
    return jsonify({
        "application_metrics": {
            "total_requests": 6813, "requests_per_minute": 113.5, "avg_response_time_ms": 43.0,
            "p95_response_time_ms": 61.3, "p99_response_time_ms": 74.8, "error_rate_pct": 1.76,
            "failed_requests": 120, "uptime_formatted": "2m 0s", "sample_window_size": 12,
        },
        "status_distribution": {"2xx": 6693, "3xx": 0, "4xx": 83, "5xx": 37},
        "time_series": {"live": s, "sample_demonstration": s},
        "top_endpoints": [{"method": "GET", "path": "/api/overview", "requests": 1820, "errors": 0, "error_rate_pct": 0.0, "avg_response_time_ms": 4.2}],
        "infrastructure_metrics": {"connected": False, "note": "EC2 infrastructure metrics are not connected in frontend preview mode."},
    })


@api_bp.get("/settings")
def api_settings():
    return jsonify({
        "application": {"name": "NexaCore", "version": "2.4.0", "environment": "preview", "debug_mode": False, "region": "local-preview", "observability_stack": "LogSphere / Amazon CloudWatch"},
        "runtime": {"python_version": "preview", "platform": "standalone-ui", "secret_key_configured": False},
        "logging": {"level": "INFO", "stdout_enabled": False, "file_enabled": False, "log_file_name": "preview_only", "max_file_bytes": 0, "backup_count": 0, "redaction_enabled": True},
        "diagnostics": {"control_token_configured": False, "max_cpu_test_seconds": 10},
        "endpoints": [{"method": "GET", "path": "/health", "category": "Preview", "auth": "Public"}],
    })


@api_bp.post("/test/<path:_sub>")
def preview_test_disabled(_sub: str):
    return jsonify({
        "error": "backend_required",
        "message": "Controlled failure simulations require NexaCore_Backend. This standalone frontend preview only serves static UI & sample data.",
    }), 503


app.register_blueprint(main_bp)
app.register_blueprint(health_bp)
app.register_blueprint(api_bp)


if __name__ == "__main__":
    host = os.getenv("PREVIEW_HOST", "127.0.0.1")
    port = int(os.getenv("PREVIEW_PORT", "5050"))
    print(f"NexaCore Frontend Preview running at http://{host}:{port} (sample preview data only)")
    app.run(host=host, port=port, debug=False)
