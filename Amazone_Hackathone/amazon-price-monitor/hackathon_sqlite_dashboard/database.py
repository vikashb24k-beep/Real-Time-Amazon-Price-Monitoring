from __future__ import annotations

from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any

import pandas as pd
from bson import ObjectId
from pymongo import ASCENDING, DESCENDING, MongoClient

from config import SETTINGS

UTC = timezone.utc


def utc_now() -> datetime:
    """Return the current UTC time without microseconds."""

    return datetime.now(UTC).replace(microsecond=0)


def normalize_timestamp(value: str | datetime | None) -> datetime:
    """Convert strings or datetimes into a MongoDB-friendly UTC datetime."""

    if value is None:
        return utc_now()

    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC, microsecond=0)
        return value.astimezone(UTC).replace(microsecond=0)

    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC, microsecond=0)
    return parsed.astimezone(UTC).replace(microsecond=0)


def _stringify_id(document: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(document)
    if "_id" in normalized:
        normalized["id"] = str(normalized.pop("_id"))
    return normalized


def _to_frame(documents: list[dict[str, Any]]) -> pd.DataFrame:
    if not documents:
        return pd.DataFrame()
    return pd.DataFrame(documents)


def _coerce_object_id(value: str | ObjectId) -> ObjectId | str:
    if isinstance(value, ObjectId):
        return value
    try:
        return ObjectId(str(value))
    except Exception:
        return str(value)


@lru_cache(maxsize=1)
def get_database():
    """Create one shared MongoDB connection for the app."""

    SETTINGS.ensure_directories()

    if SETTINGS.use_mock_mongo:
        try:
            import mongomock
        except ImportError as exc:
            raise RuntimeError(
                "mongomock is not installed. Run 'pip install -r requirements.txt' first."
            ) from exc

        client = mongomock.MongoClient()
        return client[SETTINGS.mongo_db_name]

    try:
        client = MongoClient(
            SETTINGS.mongo_uri,
            serverSelectionTimeoutMS=SETTINGS.mongo_connect_timeout_ms,
            tz_aware=True,
        )
        client.admin.command("ping")
        return client[SETTINGS.mongo_db_name]
    except Exception as exc:
        raise RuntimeError(
            "Could not connect to MongoDB. Start MongoDB locally, use the Docker command from "
            "README.md, or set USE_MOCK_MONGO=true for demo mode."
        ) from exc


def init_database() -> None:
    """Create MongoDB indexes used by the dashboard and scraper."""

    database = get_database()
    database["products"].create_index([("asin", ASCENDING)], unique=True)
    database["product_snapshots"].create_index([("asin", ASCENDING), ("scraped_at", DESCENDING)])
    database["seller_offers"].create_index([("snapshot_id", ASCENDING), ("seller_rank", ASCENDING)])
    database["alerts"].create_index([("alert_type", ASCENDING), ("created_at", DESCENDING)])
    database["scrape_runs"].create_index([("started_at", DESCENDING)])


def clear_all_data() -> None:
    """Delete all documents so demo data can be re-seeded cleanly."""

    database = get_database()
    for collection_name in ["seller_offers", "product_snapshots", "alerts", "scrape_runs", "products"]:
        database[collection_name].delete_many({})


def start_scrape_run(search_keyword: str) -> str:
    document = {
        "search_keyword": search_keyword,
        "started_at": utc_now(),
        "finished_at": None,
        "status": "running",
        "products_found": 0,
        "notes": "",
    }
    result = get_database()["scrape_runs"].insert_one(document)
    return str(result.inserted_id)


def finish_scrape_run(run_id: str, status: str, products_found: int, notes: str = "") -> None:
    get_database()["scrape_runs"].update_one(
        {"_id": _coerce_object_id(run_id)},
        {
            "$set": {
                "finished_at": utc_now(),
                "status": status,
                "products_found": int(products_found),
                "notes": notes,
            }
        },
    )


def cleanup_stale_scrape_runs(stale_after_minutes: int = 10) -> int:
    """Mark abandoned running jobs as failed after a reasonable grace period."""

    cutoff = utc_now() - timedelta(minutes=stale_after_minutes)
    result = get_database()["scrape_runs"].update_many(
        {
            "status": "running",
            "started_at": {"$lt": cutoff},
        },
        {
            "$set": {
                "status": "failed",
                "finished_at": utc_now(),
                "notes": "Marked failed because a previous scraper process did not finish cleanly.",
            }
        },
    )
    return int(result.modified_count)


def upsert_product(asin: str, title: str, search_keyword: str, product_url: str, updated_at: str | datetime) -> None:
    timestamp = normalize_timestamp(updated_at)
    get_database()["products"].update_one(
        {"asin": asin},
        {
            "$set": {
                "title": title,
                "search_keyword": search_keyword,
                "product_url": product_url,
                "updated_at": timestamp,
            },
            "$setOnInsert": {"created_at": timestamp},
        },
        upsert=True,
    )


def get_latest_snapshot(asin: str) -> dict[str, Any] | None:
    return get_database()["product_snapshots"].find_one(
        {"asin": asin},
        sort=[("scraped_at", DESCENDING)],
    )


def _insert_alert(
    asin: str,
    alert_type: str,
    previous_value: float | None,
    current_value: float | None,
    message: str,
    created_at: str | datetime,
    severity: str = "info",
) -> dict[str, Any]:
    document = {
        "asin": asin,
        "alert_type": alert_type,
        "previous_value": previous_value,
        "current_value": current_value,
        "message": message,
        "severity": severity,
        "is_read": False,
        "created_at": normalize_timestamp(created_at),
    }
    result = get_database()["alerts"].insert_one(document)
    return _stringify_id({**document, "_id": result.inserted_id})


def save_snapshot(
    snapshot: dict[str, Any],
    offers: list[dict[str, Any]],
    *,
    price_drop_threshold_pct: float | None = None,
    scraped_at: str | datetime | None = None,
    create_alerts: bool = True,
) -> list[dict[str, Any]]:
    """Save one snapshot and raise alerts when a price drops."""

    init_database()
    database = get_database()
    saved_at = normalize_timestamp(scraped_at)
    threshold_pct = price_drop_threshold_pct or SETTINGS.price_drop_threshold_pct
    upsert_product(
        asin=snapshot["asin"],
        title=snapshot["title"],
        search_keyword=snapshot.get("search_keyword", ""),
        product_url=snapshot.get("product_url", ""),
        updated_at=saved_at,
    )

    previous = get_latest_snapshot(snapshot["asin"])
    snapshot_document = {
        "asin": snapshot["asin"],
        "title": snapshot["title"],
        "price": snapshot.get("price"),
        "seller_name": snapshot.get("seller_name"),
        "buy_box_seller": snapshot.get("buy_box_seller"),
        "availability": snapshot.get("availability"),
        "search_keyword": snapshot.get("search_keyword", ""),
        "product_url": snapshot.get("product_url", ""),
        "scraped_at": saved_at,
    }
    snapshot_result = database["product_snapshots"].insert_one(snapshot_document)

    offer_documents = []
    for rank, offer in enumerate(offers, start=1):
        offer_documents.append(
            {
                "snapshot_id": snapshot_result.inserted_id,
                "asin": snapshot["asin"],
                "seller_name": offer.get("seller_name", "Unknown Seller"),
                "offer_price": offer.get("offer_price"),
                "is_buy_box": bool(offer.get("is_buy_box", False)),
                "availability": offer.get("availability"),
                "delivery_info": offer.get("delivery_info"),
                "seller_rank": rank,
                "scraped_at": saved_at,
            }
        )
    if offer_documents:
        database["seller_offers"].insert_many(offer_documents)

    alerts: list[dict[str, Any]] = []
    if create_alerts and previous is not None:
        previous_price = previous.get("price")
        current_price = snapshot.get("price")
        previous_buy_box = previous.get("buy_box_seller")
        current_buy_box = snapshot.get("buy_box_seller")

        if previous_price is not None and current_price is not None and current_price < previous_price:
            drop_amount = float(previous_price) - float(current_price)
            drop_pct = (drop_amount / float(previous_price)) * 100 if previous_price else 0.0
            if drop_pct >= threshold_pct:
                message = (
                    f"Price dropped for {snapshot['asin']}: Rs {previous_price:.2f} -> "
                    f"Rs {current_price:.2f} ({drop_pct:.2f}% down)"
                )
                alerts.append(
                    _insert_alert(
                        asin=snapshot["asin"],
                        alert_type="price_drop",
                        previous_value=float(previous_price),
                        current_value=float(current_price),
                        message=message,
                        severity="warning",
                        created_at=saved_at,
                    )
                )

        if previous_buy_box and current_buy_box and previous_buy_box != current_buy_box:
            message = f"Buy Box changed for {snapshot['asin']}: {previous_buy_box} -> {current_buy_box}"
            alerts.append(
                _insert_alert(
                    asin=snapshot["asin"],
                    alert_type="buy_box_change",
                    previous_value=None,
                    current_value=None,
                    message=message,
                    severity="info",
                    created_at=saved_at,
                )
            )

    return alerts


def get_dashboard_metrics() -> dict[str, int]:
    init_database()
    database = get_database()
    last_24h = utc_now() - timedelta(hours=24)

    return {
        "total_products": int(database["products"].count_documents({})),
        "price_drops_24h": int(
            database["alerts"].count_documents({"alert_type": "price_drop", "created_at": {"$gte": last_24h}})
        ),
        "buy_box_changes_24h": int(
            database["alerts"].count_documents(
                {"alert_type": "buy_box_change", "created_at": {"$gte": last_24h}}
            )
        ),
        "active_alerts": int(database["alerts"].count_documents({"is_read": {"$ne": True}})),
    }


def get_latest_products_df() -> pd.DataFrame:
    init_database()
    documents = list(
        get_database()["product_snapshots"].find(
            {},
            {
                "_id": 0,
                "asin": 1,
                "title": 1,
                "price": 1,
                "seller_name": 1,
                "buy_box_seller": 1,
                "availability": 1,
                "search_keyword": 1,
                "product_url": 1,
                "scraped_at": 1,
            },
        ).sort([("asin", ASCENDING), ("scraped_at", DESCENDING)])
    )

    if not documents:
        return pd.DataFrame(
            columns=[
                "asin",
                "title",
                "current_price",
                "previous_price",
                "seller_name",
                "buy_box_seller",
                "availability",
                "last_updated",
                "search_keyword",
                "product_url",
            ]
        )

    latest_by_asin: dict[str, dict[str, Any]] = {}
    previous_by_asin: dict[str, dict[str, Any]] = {}
    for document in documents:
        asin = str(document.get("asin", ""))
        if asin not in latest_by_asin:
            latest_by_asin[asin] = document
        elif asin not in previous_by_asin:
            previous_by_asin[asin] = document

    rows = []
    for asin, latest in latest_by_asin.items():
        previous = previous_by_asin.get(asin)
        rows.append(
            {
                "asin": asin,
                "title": latest.get("title"),
                "current_price": latest.get("price"),
                "previous_price": previous.get("price") if previous else None,
                "seller_name": latest.get("seller_name"),
                "buy_box_seller": latest.get("buy_box_seller"),
                "availability": latest.get("availability"),
                "last_updated": latest.get("scraped_at"),
                "search_keyword": latest.get("search_keyword"),
                "product_url": latest.get("product_url"),
            }
        )

    frame = _to_frame(rows)
    if not frame.empty:
        frame["last_updated"] = pd.to_datetime(frame["last_updated"], utc=True)
        frame = frame.sort_values("last_updated", ascending=False).reset_index(drop=True)
    return frame


def get_available_asins() -> list[str]:
    latest_products = get_latest_products_df()
    if latest_products.empty:
        return []
    return latest_products["asin"].dropna().astype(str).tolist()


def get_price_history_df(asin: str | None = None, days: int = 30) -> pd.DataFrame:
    init_database()
    query: dict[str, Any] = {"scraped_at": {"$gte": utc_now() - timedelta(days=days)}}
    if asin:
        query["asin"] = asin

    documents = list(
        get_database()["product_snapshots"].find(
            query,
            {
                "_id": 0,
                "asin": 1,
                "title": 1,
                "price": 1,
                "seller_name": 1,
                "buy_box_seller": 1,
                "availability": 1,
                "scraped_at": 1,
            },
        ).sort("scraped_at", ASCENDING)
    )

    frame = _to_frame(documents)
    if not frame.empty:
        frame["scraped_at"] = pd.to_datetime(frame["scraped_at"], utc=True)
    return frame


def get_seller_comparison_df(asin: str) -> pd.DataFrame:
    init_database()
    latest_snapshot = get_database()["product_snapshots"].find_one(
        {"asin": asin},
        sort=[("scraped_at", DESCENDING)],
    )
    if latest_snapshot is None:
        return pd.DataFrame(
            columns=["seller_name", "offer_price", "is_buy_box", "availability", "delivery_info", "scraped_at"]
        )

    documents = list(
        get_database()["seller_offers"].find(
            {"snapshot_id": latest_snapshot["_id"]},
            {
                "_id": 0,
                "seller_name": 1,
                "offer_price": 1,
                "is_buy_box": 1,
                "availability": 1,
                "delivery_info": 1,
                "scraped_at": 1,
            },
        ).sort([("offer_price", ASCENDING), ("seller_rank", ASCENDING)])
    )

    frame = _to_frame(documents)
    if not frame.empty:
        frame["scraped_at"] = pd.to_datetime(frame["scraped_at"], utc=True)
    return frame


def get_recent_alerts_df(limit: int = 20) -> pd.DataFrame:
    init_database()
    documents = [
        _stringify_id(document)
        for document in get_database()["alerts"]
        .find({}, {"asin": 1, "alert_type": 1, "previous_value": 1, "current_value": 1, "message": 1, "severity": 1, "created_at": 1})
        .sort("created_at", DESCENDING)
        .limit(limit)
    ]

    frame = _to_frame(documents)
    if not frame.empty:
        frame["created_at"] = pd.to_datetime(frame["created_at"], utc=True)
    return frame


def get_scrape_runs_df(limit: int = 15) -> pd.DataFrame:
    init_database()
    documents = [
        _stringify_id(document)
        for document in get_database()["scrape_runs"]
        .find(
            {},
            {
                "search_keyword": 1,
                "started_at": 1,
                "finished_at": 1,
                "status": 1,
                "products_found": 1,
                "notes": 1,
            },
        )
        .sort("started_at", DESCENDING)
        .limit(limit)
    ]

    frame = _to_frame(documents)
    if not frame.empty:
        frame["started_at"] = pd.to_datetime(frame["started_at"], utc=True)
        frame["finished_at"] = pd.to_datetime(frame["finished_at"], utc=True)
    return frame


def has_any_data() -> bool:
    init_database()
    return bool(get_database()["product_snapshots"].count_documents({}))
