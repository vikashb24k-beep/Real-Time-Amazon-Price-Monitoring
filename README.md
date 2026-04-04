# Amazon India Bearing Price Monitor

Real-time competitive intelligence platform for Amazon India industrial bearing products.

---

## System Architecture

```
┌─────────────────────┐     ┌────────────────────┐     ┌──────────────────┐
│  Scrapy + Playwright │────▶│   PostgreSQL (DB)   │────▶│  FastAPI (API)   │
│  (Scraper Engine)   │     │  + Redis (Cache/MQ) │     │  Port 8000       │
└─────────────────────┘     └────────────────────┘     └──────────────────┘
         ▲                             ▲                        ▲
         │                             │                        │
┌────────┴──────────────┐    ┌────────┴──────────┐  ┌─────────┴────────┐
│  Celery Workers        │    │  Pandas Analytics  │  │ Next.js Dashboard│
│  + Beat Scheduler      │    │  Engine            │  │ Port 3000        │
└────────────────────────┘    └───────────────────┘  └──────────────────┘
```

## Features (SRS Compliance)

| SRS Req | Feature | Status |
|---|---|---|
| FR-1.1/1.2/1.3 | Real-time prices, multi-seller comparison, min/max/avg | ✅ |
| FR-2.1/2.2/2.3 | Historical tracking, trend charts, 7D/30D/90D filters | ✅ |
| FR-3.1/3.2/3.3 | Price change detection, spike/drop events, variance | ✅ |
| FR-4.1/4.2/4.3 | Undercutting detection, aggressive pricing insights | ✅ |
| FR-5.1/5.2/5.3 | Alerts: price drops, new competitors, email notifications | ✅ |
| FR-6.1/6.2/6.3 | Buy Box tracking, ownership changes, switch frequency | ✅ |
| FR-7.1/7.2/7.3 | Location proxies, Buy Box variation, region dominance map | ✅ |
| FR-8.1/8.2 | Add/remove ASINs to monitor (custom monitoring UI) | ✅ |
| SR-1 | Scrapy + Playwright + PostgreSQL + Pandas + Next.js | ✅ |
| SR-2 | Celery scheduler, 15–30 min default intervals | ✅ |
| OF-2 | Predictive analytics (linear regression trendline) | ✅ |

---

## Prerequisites

- **Python** 3.10+
- **Node.js** 18+
- **PostgreSQL** 14+ (local or managed)
- **Redis** 6+ (for Celery broker)

---

## Setup

### 1. Clone & Configure Environment

```bash
git clone <repo-url>
cd amazon-price-monitor
cp .env.example .env        # Edit with your settings
```

### 2. Environment Variables (`.env`)

```env
# Database
DATABASE_URL=postgresql://user:password@localhost:5432/amazon_monitor

# Redis / Celery
REDIS_URL=redis://localhost:6379/0

# Scraper Scheduler (intervals in minutes)
CRAWL_INTERVAL_MINUTES=30
PRODUCT_REFRESH_MINUTES=15
ALERT_EVAL_MINUTES=10

# Email Notifications (FR-5.3)
EMAIL_ALERTS=true
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your@gmail.com
SMTP_PASSWORD=your-app-password
ALERT_EMAIL_TO=recipient@example.com

# Proxy (optional)
PROXY_LIST=http://proxy1:port,http://proxy2:port
```

### 3. Python Backend

```bash
# Create virtualenv
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Install Playwright browsers
playwright install chromium

# Run DB migrations
python -c "from database.schema import run_migrations; run_migrations()"
```

### 4. Frontend

```bash
cd frontend
npm install
```

---

## Running the Application

Open **4 terminal tabs**:

### Tab 1 — FastAPI Backend
```bash
cd amazon-price-monitor
.venv/bin/uvicorn api.fastapi_app:app --reload --port 8000
```
API docs: http://localhost:8000/docs

### Tab 2 — Next.js Frontend
```bash
cd amazon-price-monitor/frontend
npm run dev
```
Dashboard: http://localhost:3000

### Tab 3 — Celery Worker
```bash
cd amazon-price-monitor
.venv/bin/celery -A scheduler.celery_app worker --loglevel=info --concurrency=2 -Q scrape,default
```

### Tab 4 — Celery Beat (Periodic Scheduler)
```bash
cd amazon-price-monitor
.venv/bin/celery -A scheduler.celery_app beat --loglevel=info
```

### Optional — Flower Monitoring UI
```bash
.venv/bin/celery -A scheduler.celery_app flower --port=5555
```
Flower UI: http://localhost:5555

---

## Running the Scraper Manually

```bash
# Scrape all configured ASINs
cd amazon-price-monitor
.venv/bin/python run_spider.py

# Or via Scrapy directly
.venv/bin/scrapy crawl product_spider -a asin=B0SKF62090
```

---

## Dashboard Pages

| Page | URL | Description |
|---|---|---|
| Overview | `/` | KPIs, 7-day price trend, recent alerts |
| Products | `/products` | Product cards, add/remove ASINs (FR-8.1) |
| Prices | `/prices` | Price history, time filters, forecast, spike detection |
| Buy Box | `/buybox` | Ownership changes, duration analysis |
| Analytics | `/analytics` | Radar chart, heatmap, region dominance (FR-7.3) |
| Sellers | `/sellers` | Seller directory, win rates |
| Alerts | `/alerts` | Alert feed, email notifications (FR-5.3) |
| Scheduler | `/scheduler` | Job history, manual triggers, system status |

---

## API Endpoints

```
GET  /products                  — List monitored products
POST /products                  — Add new ASIN to monitor (FR-8.1)
DELETE /products/{asin}         — Stop monitoring ASIN (FR-8.2)

GET  /prices/history?asin=...   — Price history (with optional time filter)
GET  /analytics/summary         — Full analytics summary
GET  /analytics/heatmap         — Location × seller price heatmap
GET  /buy-box-history/{asin}    — Buy Box ownership timeline
GET  /buy-box/changes           — Buy Box ownership transitions

GET  /scheduler/status          — Celery worker health
GET  /scheduler/jobs            — Recent scrape job history
POST /scheduler/trigger         — Trigger manual scrape

GET  /alerts                    — Alert feed (sorted by created_at desc)
WS   /ws/alerts                 — WebSocket real-time alert stream
```

---

## Docker (Optional)

```bash
docker-compose up -d
```

This starts PostgreSQL, Redis, the API, Celery worker, Celery beat, and the frontend.

---

## Configuring Email Alerts (FR-5.3)

1. Enable in the Alerts page → toggle "Email Alerts"
2. Enter recipient email and select alert threshold
3. Configure SMTP in `.env` (Gmail example):
   - Create a Gmail App Password at https://myaccount.google.com/apppasswords
   - Set `SMTP_USER=you@gmail.com` and `SMTP_PASSWORD=<app-password>`
4. Click "Send Test Email" to verify

---

## Data Retention

- Price history is partitioned by month in PostgreSQL
- Raw HTML snapshots are stored in `raw_html/` for debugging
- `scrape_jobs` table retains last 10,000 job records

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `uvicorn` not found | Run `.venv/bin/uvicorn` instead of `uvicorn` |
| Scraper blocked by Amazon | Enable proxy rotation in `.env` |
| No data on dashboard | Check Celery workers are running; run spider manually |
| Email not sending | Verify SMTP config in `.env`; check Gmail App Password |
| TypeScript errors | Run `npm install` then `npx next build` |
