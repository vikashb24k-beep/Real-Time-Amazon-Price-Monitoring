# Amazon Price Monitoring System

A beginner-friendly hackathon project that:

- searches Amazon India for `SKF bearing [model]`
- extracts ASIN, title, price, seller name
- visits the product page to capture the Buy Box seller and visible offers
- stores timestamped snapshots in MongoDB
- tracks price history per ASIN
- detects price drops and Buy Box changes
- displays everything in a Streamlit dashboard
- schedules scraping every hour

Note:
The folder is still named `hackathon_sqlite_dashboard` so existing paths do not break, but the project now uses MongoDB end to end.

## Folder Structure

```text
hackathon_sqlite_dashboard/
|-- .streamlit/
|   `-- config.toml
|-- data/
|   `-- .gitkeep
|-- app.py
|-- config.py
|-- database.py
|-- docker-compose.yml
|-- README.md
|-- requirements.txt
|-- scheduler.py
|-- scraper.py
`-- seed_demo.py
```

## Tech Stack

- Python
- Selenium
- BeautifulSoup
- MongoDB
- Pandas
- Streamlit
- APScheduler

## Step-by-Step Setup

### 1. Create and activate a virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1
```

### 2. Start MongoDB

Option A: Docker

```powershell
docker compose up -d
```

Option B: local MongoDB service

```powershell
mongod --dbpath .\data\mongo-data
```

### 3. Install packages

```powershell
pip install -r requirements.txt
```

### 4. Optional environment variables

The app works with these defaults:

- `MONGO_URI=mongodb://localhost:27017/`
- `MONGO_DB_NAME=amazon_price_monitor`

You can create a local env file inside `hackathon_sqlite_dashboard`:

```powershell
Copy-Item .env.example .env
```

You can also run a no-server demo mode:

```powershell
$env:USE_MOCK_MONGO="true"
```

That mode is only for demos and local testing. Real runs should use a real MongoDB instance.

### 5. Load demo data

This is the fastest way to see the dashboard layout immediately.

```powershell
python seed_demo.py
streamlit run app.py
```

### 6. Run the real scraper

```powershell
python scraper.py --models 6205 6203 6202
```

The default `auto` mode is now the recommended real-data path:
- it starts with fast HTTP requests
- it switches to Selenium automatically if Amazon blocks a query or page

```powershell
python scraper.py --models 6205 6203 6202 --backend auto
```

If you want the fastest mode and are okay with possible Amazon 503 blocks on some searches, force plain HTTP:

```powershell
python scraper.py --models 6205 6203 6202 --backend http
```

If you want to see the browser window:

```powershell
python scraper.py --models 6205 6203 --headed
```

If ChromeDriver or Chrome cannot start on your machine, the scraper now falls back to plain HTTP mode automatically. You can also force that mode yourself:

```powershell
python scraper.py --models 6205 6203 --backend http
```

If you want Selenium only, without fallback:

```powershell
python scraper.py --models 6205 6203 --backend selenium
```

Optional overrides for local browser paths:

- `CHROMEDRIVER_PATH=C:\path\to\chromedriver.exe`
- `CHROME_BINARY=C:\Program Files\Google\Chrome\Application\chrome.exe`

When Selenium startup fails, a verbose ChromeDriver log is written under `data\selenium\`.
The scraper now normalizes search results to canonical Amazon product URLs, skips unrelated non-SKF matches, and uses HTTP-first auto fallback for faster live collection.

### 7. Run the scheduler every hour

```powershell
python scheduler.py
```

## MongoDB Collections

- `products`
- `product_snapshots`
- `seller_offers`
- `alerts`
- `scrape_runs`

## How the Project Works

### `scraper.py`

- opens Amazon India pages with Selenium
- parses HTML with BeautifulSoup
- uses random headers and delays to reduce bot detection risk
- saves snapshot data and seller offers into MongoDB

### `database.py`

- connects to MongoDB
- creates indexes for faster dashboard queries
- stores price history, seller offers, alerts, and scrape runs
- prepares Pandas DataFrames for Streamlit

### `app.py`

- shows summary cards
- shows tracked products
- draws price trend charts
- compares sellers for the selected ASIN
- highlights the lowest current price
- lists recent alerts and scrape runs

## Beginner Run Commands

### Start everything with Docker MongoDB

Terminal 1:

```powershell
cd hackathon_sqlite_dashboard
docker compose up -d
```

Terminal 2:

```powershell
cd hackathon_sqlite_dashboard
.\.venv\Scripts\Activate.ps1
python seed_demo.py
streamlit run app.py
```

Terminal 3:

```powershell
cd hackathon_sqlite_dashboard
.\.venv\Scripts\Activate.ps1
python scheduler.py
```

## Production Notes

This project is hackathon-ready, but Amazon can still block scraping. For a more reliable production setup:

- add rotating proxies
- use residential IPs
- switch from Selenium to Playwright
- add retry logic and CAPTCHA detection
- save raw HTML for debugging
- move from local MongoDB to MongoDB Atlas or a replica set when multiple users need access

## Suggested Next Upgrades

- email or Slack alerts
- product image support
- category filters
- multi-location price comparison
- deployment on Streamlit Community Cloud, Render, or Railway
