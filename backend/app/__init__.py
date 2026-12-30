"""Application factory for NexaCore – Enterprise Cloud Service Operations Portal."""

from __future__ import annotations

import atexit
import time
import uuid
from pathlib import Path

from flask import Flask, Response, g, jsonify, render_template, request
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from app.routes.api import api_bp
from app.routes.health import health_bp
from app.routes.main import main_bp
from app.services.monitoring import MonitoringService
from app.utils.logger import configure_logging, utc_now_iso
from app.utils.security import apply_security_headers, get_or_create_csrf_token
from config import get_config


def _wants_json_response() -> bool:
    return (
        request.path.startswith(("/api/", "/health", "/ready"))
        or request.accept_mimetypes.best == "application/json"
    )


def create_app(config_name: str | None = None) -> Flask:
    """Create and configure the Flask application instance."""
    cfg = get_config(config_name)
    frontend_dir = Path(cfg.FRONTEND_DIR).resolve()
    templates_dir = frontend_dir / "templates"
    static_dir = frontend_dir / "static"
    ui_available = templates_dir.is_dir() and static_dir.is_dir()

    app = Flask(
        __name__,
        template_folder=str(templates_dir) if ui_available else None,
        static_folder=str(static_dir) if ui_available else None,
    )
    app.config.from_object(cfg)
    app.config["UI_AVAILABLE"] = ui_available

    if app.config.get("TRUSTED_PROXY"):
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)  # type: ignore[assignment]

    # Initialize monitoring store and structured JSON logging
    monitor = MonitoringService(
        activity_maxlen=app.config["ACTIVITY_BUFFER_SIZE"],
        event_maxlen=app.config["EVENT_BUFFER_SIZE"],
    )
    logger, log_meta = configure_logging(
        app_name=app.config["APP_NAME"],
        environment=app.config["ENVIRONMENT"],
        log_level=app.config["LOG_LEVEL"],
        log_file=app.config["LOG_FILE"],
        log_to_file=app.config["LOG_TO_FILE"],
        max_bytes=app.config["LOG_MAX_BYTES"],
        backup_count=app.config["LOG_BACKUP_COUNT"],
        event_buffer=monitor.events,
    )

    app.extensions["monitoring"] = monitor
    app.extensions["nexacore_logger"] = logger
    app.extensions["log_meta"] = log_meta

    # Register blueprints
    app.register_blueprint(main_bp)
    app.register_blueprint(health_bp)
    app.register_blueprint(api_bp)

    # Inject shared safe template variables
    @app.context_processor
    def inject_globals():
        return {
            "app_name": app.config["APP_NAME"],
            "app_version": app.config["APP_VERSION"],
            "app_env": app.config["ENVIRONMENT"],
            "deployment_region": app.config["DEPLOYMENT_REGION"],
            "csrf_token": get_or_create_csrf_token(),
        }

    # Request lifecycle instrumentation
    @app.before_request
    def start_request_tracking() -> None:
        g.request_start_mono = time.monotonic()
        incoming_id = request.headers.get("X-Request-ID", "").strip()
        if incoming_id and len(incoming_id) <= 64 and incoming_id.replace("-", "").isalnum():
            g.request_id = incoming_id
        else:
            g.request_id = str(uuid.uuid4())

    @app.after_request
    def finish_request_tracking(response: Response) -> Response:
        start_mono = getattr(g, "request_start_mono", time.monotonic())
        duration_ms = round((time.monotonic() - start_mono) * 1000.0, 2)
        req_id = getattr(g, "request_id", "unknown")
        response.headers["X-Request-ID"] = req_id

        # Record metrics & structured request logs (exclude static assets from telemetry noise)
        if not request.path.startswith("/static/"):
            monitor.record_request(
                request_id=req_id,
                method=request.method,
                path=request.path,
                status_code=response.status_code,
                response_time_ms=duration_ms,
            )

            log_extra = {
                "event": "http_request",
                "source_module": "app.http",
                "method": request.method,
                "path": request.path,
                "status_code": response.status_code,
                "response_time_ms": duration_ms,
                "request_id": req_id,
            }
            if response.status_code >= 500:
                logger.error("API request failed with server error", extra=log_extra)
            elif response.status_code >= 400:
                logger.warning("Request completed with client error", extra=log_extra)
            elif request.path not in {"/health", "/ready"}:
                logger.info("Request completed", extra=log_extra)

        return apply_security_headers(response, app)

    # Error handlers (safe responses — never leak tracebacks or internals)
    @app.errorhandler(404)
    def handle_not_found(error: HTTPException):
        if _wants_json_response() or not app.config.get("UI_AVAILABLE"):
            return (
                jsonify(
                    {
                        "error": "not_found",
                        "message": "The requested resource was not found.",
                        "path": request.path,
                        "request_id": getattr(g, "request_id", None),
                        "timestamp": utc_now_iso(),
                    }
                ),
                404,
            )
        return (
            render_template(
                "errors/404.html",
                active_page="",
                page_title="Page Not Found",
                breadcrumb="404 Not Found",
            ),
            404,
        )

    @app.errorhandler(405)
    def handle_method_not_allowed(error: HTTPException):
        return (
            jsonify(
                {
                    "error": "method_not_allowed",
                    "message": "HTTP method is not allowed for this endpoint.",
                    "path": request.path,
                    "request_id": getattr(g, "request_id", None),
                    "timestamp": utc_now_iso(),
                }
            ),
            405,
        )

    @app.errorhandler(413)
    def handle_payload_too_large(error: HTTPException):
        return (
            jsonify(
                {
                    "error": "payload_too_large",
                    "message": "Request payload exceeds the 64 KB limit.",
                    "request_id": getattr(g, "request_id", None),
                    "timestamp": utc_now_iso(),
                }
            ),
            413,
        )

    @app.errorhandler(500)
    @app.errorhandler(Exception)
    def handle_unexpected_error(error: Exception):
        if isinstance(error, HTTPException):
            return error

        logger.error(
            "Unhandled application exception intercepted",
            extra={
                "event": "unhandled_exception",
                "source_module": "app.errors",
                "status_code": 500,
                "error_type": type(error).__name__,
                "request_id": getattr(g, "request_id", None),
            },
            exc_info=True,
        )
        if _wants_json_response() or not app.config.get("UI_AVAILABLE"):
            return (
                jsonify(
                    {
                        "error": "internal_server_error",
                        "message": "An unexpected internal error occurred. Reference the request ID when reviewing logs.",
                        "request_id": getattr(g, "request_id", None),
                        "timestamp": utc_now_iso(),
                    }
                ),
                500,
            )
        return (
            render_template(
                "errors/500.html",
                active_page="",
                page_title="Internal Server Error",
                breadcrumb="500 Error",
            ),
            500,
        )

    # Emit structured startup event
    logger.info(
        f"{app.config['APP_NAME']} v{app.config['APP_VERSION']} started in {app.config['ENVIRONMENT']} mode",
        extra={
            "event": "app_startup",
            "source_module": "app.lifecycle",
            "category": "lifecycle",
            "metadata": {
                "version": app.config["APP_VERSION"],
                "region": app.config["DEPLOYMENT_REGION"],
                "file_logging": log_meta["file_enabled"],
            },
        },
    )

    if not app.config.get("TESTING"):
        def _log_shutdown() -> None:
            try:
                logger.info(
                    f"{app.config['APP_NAME']} shutting down gracefully",
                    extra={
                        "event": "app_shutdown",
                        "source_module": "app.lifecycle",
                        "category": "lifecycle",
                    },
                )
            except Exception:
                pass

        atexit.register(_log_shutdown)

    return app
