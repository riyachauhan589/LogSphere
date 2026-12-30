# NexaCore – Frontend Package (`NexaCore_Frontend`)

Enterprise dark-navy SaaS user interface for **NexaCore – Cloud Service Operations Portal** (monitored by LogSphere).

Built with **HTML5, CSS3, JavaScript (ES6+), Bootstrap 5.3, Chart.js 4.4, and Lucide Icons**.

---

## Directory Structure

```text
frontend/
├── templates/
│   ├── base.html
│   ├── dashboard.html
│   ├── health.html
│   ├── activity.html
│   ├── logs.html
│   ├── performance.html
│   ├── settings.html
│   └── errors/
│       ├── 404.html
│       └── 500.html
├── static/
│   ├── css/style.css
│   ├── js/
│   │   ├── app.js
│   │   ├── charts.js
│   │   ├── dashboard.js
│   │   ├── health.js
│   │   ├── activity.js
│   │   ├── logs.js
│   │   ├── performance.js
│   │   └── settings.js
│   └── images/logo-mark.svg
├── preview.py                 # Lightweight standalone UI preview server
├── requirements-preview.txt
└── README.md
```

---

## Option A: Run With Full Backend (Recommended)

Place this `frontend/` directory alongside `backend/` (matching `NexaCore_Complete.zip`):

```text
NexaCore/
├── frontend/
└── backend/
```

Then start the backend from `backend/` (`python3 run.py`). Flask automatically discovers `../frontend/templates` and `../frontend/static` (or override via `FRONTEND_DIR=/path/to/frontend`).

---

## Option B: Standalone UI Preview Mode

To inspect the HTML/CSS/JS/Chart.js interface independently without running the full monitoring backend:

```bash
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-preview.txt
python3 preview.py
```

Open `http://127.0.0.1:5050`.

> **Note:** `preview.py` serves clearly labeled sample preview responses for UI inspection only. Controlled failure simulation endpoints (`/api/test/*`) return HTTP `503` in preview mode until connected to `NexaCore_Backend`.

---

## Expected Backend API Contract

| Endpoint | Used By |
| --- | --- |
| `GET /health`, `GET /ready` | Topbar status pill, `health.js` |
| `GET /api/overview` | `dashboard.js` |
| `GET /api/services` | `health.js` |
| `GET /api/activity` | `activity.js` |
| `GET /api/events` | `logs.js`, topbar notifications |
| `GET /api/performance` | `performance.js` |
| `GET /api/settings` | `settings.js` |
| `POST /api/test/warning`, `/error`, `/cpu-load` | `settings.js` (requires `X-Demo-Token`) |
