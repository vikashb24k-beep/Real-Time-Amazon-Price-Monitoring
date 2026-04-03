from __future__ import annotations

import argparse
from datetime import datetime

from apscheduler.schedulers.blocking import BlockingScheduler

from config import SETTINGS
from scraper import run_monitoring_job


def scheduled_scrape() -> None:
    print(f"[{datetime.now().isoformat(timespec='seconds')}] Starting scheduled scrape job...")
    summary = run_monitoring_job(models=SETTINGS.default_models, headless=SETTINGS.headless_browser)
    print(
        f"[{datetime.now().isoformat(timespec='seconds')}] Job finished. "
        f"Saved {summary['products_saved']} products and raised {summary['alerts_raised']} alerts."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Amazon monitor on a schedule.")
    parser.add_argument("--run-once", action="store_true", help="Run one scrape immediately and exit.")
    parser.add_argument(
        "--interval-hours",
        type=int,
        default=1,
        help="How often the scraper should run. Default is 1 hour.",
    )
    args = parser.parse_args()

    if args.run_once:
        scheduled_scrape()
        return

    scheduler = BlockingScheduler(timezone="Asia/Kolkata")
    scheduler.add_job(
        scheduled_scrape,
        trigger="interval",
        hours=args.interval_hours,
        next_run_time=datetime.now(),
        id="amazon_price_monitor",
        max_instances=1,
        coalesce=True,
    )
    print(f"Scheduler started. The scraper will run every {args.interval_hours} hour(s).")
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        print("Scheduler stopped.")


if __name__ == "__main__":
    main()
