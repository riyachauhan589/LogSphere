"""Frontend page routes for NexaCore Cloud Service Operations Portal.

When the separated ``frontend/`` directory is present, these routes render the
enterprise SaaS HTML interface. When ``backend/`` is extracted and executed
standalone (``NexaCore_Backend.zip``), they return a clean JSON service summary
instead of raising ``TemplateNotFound``.
"""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, render_template

from app.utils.logger import utc_now_iso

main_bp = Blueprint("main", __name__)


def _render_or_api_info(template_name: str, *, active_page: str, page_title: str, breadcrumb: str):
    if current_app.config.get("UI_AVAILABLE"):
        return render_template(
            template_name,
            active_page=active_page,
            page_title=page_title,
            breadcrumb=breadcrumb,
        )
    return (
        jsonify(
            {
                "application": current_app.config["APP_NAME"],
                "version": current_app.config["APP_VERSION"],
                "environment": current_app.config["ENVIRONMENT"],
                "mode": "backend_only",
                "message": (
                    "NexaCore Backend API is running independently. "
                    "Place NexaCore_Frontend templates/static in ../frontend (or set FRONTEND_DIR) to enable the web UI."
                ),
                "timestamp": utc_now_iso(),
                "endpoints": [
                    "/health",
                    "/ready",
                    "/api/overview",
                    "/api/services",
                    "/api/activity",
                    "/api/events",
                    "/api/performance",
                    "/api/settings",
                    "/api/test/warning",
                    "/api/test/error",
                    "/api/test/cpu-load",
                ],
            }
        ),
        200,
    )


@main_bp.get("/")
@main_bp.get("/dashboard")
def dashboard():
    """Overview Dashboard landing page."""
    return _render_or_api_info(
        "dashboard.html",
        active_page="dashboard",
        page_title="Overview Dashboard",
        breadcrumb="Overview Dashboard",
    )


@main_bp.get("/service-health")
def service_health():
    """Service Health page (connected to live /health, /ready, and /api/services)."""
    return _render_or_api_info(
        "health.html",
        active_page="health",
        page_title="Service Health",
        breadcrumb="Service Health",
    )


@main_bp.get("/activity")
def activity():
    """API Activity page displaying live HTTP request history with filters."""
    return _render_or_api_info(
        "activity.html",
        active_page="activity",
        page_title="API Activity",
        breadcrumb="API Activity",
    )


@main_bp.get("/logs")
def logs():
    """System Logs structured event viewer page."""
    return _render_or_api_info(
        "logs.html",
        active_page="logs",
        page_title="System Logs",
        breadcrumb="System Logs",
    )


@main_bp.get("/performance")
def performance():
    """System Performance analytics page."""
    return _render_or_api_info(
        "performance.html",
        active_page="performance",
        page_title="System Performance",
        breadcrumb="System Performance",
    )


@main_bp.get("/settings")
def settings():
    """Application settings, safe configuration summary, and controlled diagnostics."""
    return _render_or_api_info(
        "settings.html",
        active_page="settings",
        page_title="Settings & Diagnostics",
        breadcrumb="Settings",
    )
