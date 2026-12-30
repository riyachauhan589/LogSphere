# NexaCore – Enterprise Cloud Service Operations Portal

**NexaCore** is a lightweight, production-style Python Flask web application built as a realistic enterprise sample workload for the **LogSphere** AWS Cloud Observability platform.

Frontend, backend, deployment configurations, and documentation are cleanly separated so the full system — or either tier individually — can be extracted and run independently.

---

## Project Structure

```text
NexaCore/
├── frontend/                  # HTML5, CSS3, JS, Bootstrap 5, Chart.js, Lucide Icons
│   ├── templates/             # All 6 portal pages + custom 404/500 templates
│   ├── static/                # css/style.css, js/*.js, images/logo-mark.svg
│   ├── preview.py             # Standalone UI preview helper (sample data)
│   ├── requirements-preview.txt
│   └── README.md
├── backend/                   # Python Flask backend, REST APIs, JSON logging, tests
│   ├── app/
│   │   ├── __init__.py        # App factory, security headers, instrumentation, errors
│   │   ├── routes/            # main.py, health.py, api.py
│   │   ├── services/          # monitoring.py
│   │   └── utils/             # logger.py, security.py
│   ├── tests/
│   │   └── test_app.py        # 16 automated backend & security tests
│   ├── config.py
│   ├── run.py
│   ├── wsgi.py
│   ├── requirements.txt
│   ├── .env.example
│   └── README.md
├── deployment/                # Production EC2 deployment configs
│   ├── nginx.conf
│   ├── nexacore.service
│   └── cloudwatch-agent.json
├── docs/                      # Operations & CloudWatch integration docs
│   └── README.md
├── .gitignore
└── README.md
```

---

## Quick Start (Full Integrated Application – Ubuntu / Linux)

```bash
cd NexaCore/backend
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt

cp .env.example .env
# Edit .env and set strong SECRET_KEY and DEMO_CONTROL_TOKEN:
python3 -c "import secrets; print(secrets.token_hex(32))"

export FLASK_ENV=development
python3 run.py
```

Open `http://127.0.0.1:5000`. The backend automatically loads `../frontend/templates` and `../frontend/static`.

---

## Independent Package Archives (`release/`)

- **`NexaCore_Complete.zip`** — Complete integrated project (`frontend/`, `backend/`, `deployment/`, `docs/`, `README.md`, `.gitignore`).
- **`NexaCore_Frontend.zip`** — Standalone UI package with `templates/`, `static/`, `preview.py`, `requirements-preview.txt`, and `README.md`.
- **`NexaCore_Backend.zip`** — Standalone Flask API package with `app/`, `tests/`, `config.py`, `run.py`, `wsgi.py`, `requirements.txt`, `.env.example`, and `README.md`. When run without `frontend/`, `/` returns a clean JSON API descriptor and all `/health`, `/ready`, and `/api/*` endpoints run independently.

---

## Running Automated Tests

```bash
cd NexaCore/backend
pytest -v
# Or without pytest:
python3 -m unittest discover -s tests -v
```

---

## REST APIs

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Live health, version, uptime, component checks |
| `GET` | `/ready` | Readiness check (`200 ready` / `503 not_ready`) |
| `GET` | `/api/overview` | Live KPIs, log summary, live & sample trend series, activity & events |
| `GET` | `/api/services` | Subsystem status & CloudWatch integration status |
| `GET` | `/api/activity` | Filtered real HTTP request ledger |
| `GET` | `/api/events` | Filtered sanitized structured JSON log events |
| `GET` | `/api/performance` | App latency percentiles, RPM, status distribution, unconnected EC2 placeholders |
| `GET` | `/api/settings` | Non-secret app, logging, and API directory metadata |
| `POST` | `/api/test/warning` | Token-protected controlled `WARNING` event |
| `POST` | `/api/test/error` | Token-protected controlled `ERROR`/`CRITICAL` (`500`/`502`/`503`) |
| `POST` | `/api/test/cpu-load` | Token-protected bounded SHA-256 workload (hard cap enforced) |

See [backend/README.md](backend/README.md), [frontend/README.md](frontend/README.md), and [docs/README.md](docs/README.md) for detailed configuration, cURL examples, and AWS EC2 + CloudWatch Agent deployment steps.

---

## AWS EC2 Deployment Quick Summary

```bash
sudo apt update && sudo apt install -y python3-venv python3-pip nginx
sudo mkdir -p /opt/nexacore && sudo chown -R ubuntu:www-data /opt/nexacore
# Copy frontend/, backend/, deployment/, docs/ into /opt/nexacore
cd /opt/nexacore/backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env && nano .env
mkdir -p logs

# systemd + Gunicorn
sudo cp /opt/nexacore/deployment/nexacore.service /etc/systemd/system/nexacore.service
sudo systemctl daemon-reload && sudo systemctl enable --now nexacore

# Nginx
sudo cp /opt/nexacore/deployment/nginx.conf /etc/nginx/sites-available/nexacore
sudo rm -f /etc/nginx/sites-enabled/default
sudo ln -s /etc/nginx/sites-available/nexacore /etc/nginx/sites-enabled/nexacore
sudo nginx -t && sudo systemctl reload nginx

# Verify
curl -s http://127.0.0.1/health
```
