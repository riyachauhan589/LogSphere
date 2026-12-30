# NexaCore Documentation & Deployment Guide

This directory consolidates architecture, deployment, and CloudWatch observability documentation for **NexaCore – Enterprise Cloud Service Operations Portal**.

---

## Related Deployment Files (`../deployment/`)

| File | Target Location on Ubuntu EC2 | Purpose |
| --- | --- | --- |
| `nginx.conf` | `/etc/nginx/sites-available/nexacore` | Reverse proxy binding HTTP 80 -> `127.0.0.1:8000` and serving `/static/` |
| `nexacore.service` | `/etc/systemd/system/nexacore.service` | `systemd` service running Gunicorn from `/opt/nexacore/backend` |
| `cloudwatch-agent.json` | `/opt/aws/amazon-cloudwatch-agent/etc/amazon-cloudwatch-agent.json` | Ships `/opt/nexacore/backend/logs/nexacore.log` & host metrics to CloudWatch |

---

## CloudWatch Metric Filter Patterns (LogSphere)

Apply these filters to Log Group `/logsphere/nexacore/application`:

| Metric Name | Filter Pattern |
| --- | --- |
| `NexaCoreErrorCount` | `{ $.level = "ERROR" || $.level = "CRITICAL" }` |
| `NexaCoreWarningCount` | `{ $.level = "WARNING" }` |
| `NexaCoreHttp5xx` | `{ $.status_code >= 500 }` |
| `NexaCoreControlledFaults` | `{ $.event = "controlled_error" }` |

Wire these metrics (plus `AWS/EC2 CPUUtilization`) to **Amazon CloudWatch Alarms** and an **Amazon SNS** topic for alerting.

---

## Security Checklist Before EC2 Deployment

1. Set a strong random `SECRET_KEY` and `DEMO_CONTROL_TOKEN` in `/opt/nexacore/backend/.env`.
2. Ensure `.env` permissions are restricted: `chmod 600 /opt/nexacore/backend/.env`.
3. Never commit `.env`, private keys, or actual tokens to Git or release ZIPs.
4. Keep `FLASK_ENV=production` (`DEBUG=False`).
5. Bind Gunicorn exclusively to `127.0.0.1:8000` behind Nginx.
6. Attach an EC2 **IAM Role** with `CloudWatchAgentServerPolicy` rather than storing AWS keys on disk.
7. Enable HTTPS (e.g., Certbot / ALB) and set `SESSION_COOKIE_SECURE=true`.
