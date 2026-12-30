"""Health and readiness probe endpoints for load balancers and monitoring."""

from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify

health_bp = Blueprint("health", __name__)


@health_bp.get("/health")
def health_check():
    """Return live application health, version, timestamp, and uptime."""
    monitor = current_app.extensions["monitoring"]
    logger = current_app.extensions["nexacore_logger"]

    payload = monitor.get_health_payload(
        app_name=current_app.config["APP_NAME"],
        version=current_app.config["APP_VERSION"],
        environment=current_app.config["ENVIRONMENT"],
    )
    status_code = 200 if payload["status"] == "healthy" else 503

    logger.info(
        "Health check executed",
        extra={
            "event": "health_check",
            "source_module": "routes.health",
            "status_code": status_code,
            "request_id": getattr(g, "request_id", None),
            "metadata": {"health_status": payload["status"]},
        },
    )
    return jsonify(payload), status_code


@health_bp.get("/ready")
def readiness_check():
    """Verify whether the application is ready to accept production traffic."""
    monitor = current_app.extensions["monitoring"]
    logger = current_app.extensions["nexacore_logger"]

    payload, status_code = monitor.get_readiness_payload(
        app_name=current_app.config["APP_NAME"],
        version=current_app.config["APP_VERSION"],
    )

    logger.info(
        "Readiness check executed",
        extra={
            "event": "readiness_check",
            "source_module": "routes.health",
            "status_code": status_code,
            "request_id": getattr(g, "request_id", None),
            "metadata": {"readiness_status": payload["status"]},
        },
    )
    return jsonify(payload), status_code
