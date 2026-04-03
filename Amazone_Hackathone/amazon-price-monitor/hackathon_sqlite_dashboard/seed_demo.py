from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from database import clear_all_data, init_database, save_snapshot

UTC = timezone.utc


CATALOG = [
    {"asin": "B0SKF6205", "model": "6205", "title": "SKF 6205 Deep Groove Ball Bearing", "base_price": 420.0},
    {"asin": "B0SKF6203", "model": "6203", "title": "SKF 6203 Deep Groove Ball Bearing", "base_price": 295.0},
    {"asin": "B0SKF6202", "model": "6202", "title": "SKF 6202 Deep Groove Ball Bearing", "base_price": 252.0},
    {"asin": "B0SKF6206", "model": "6206", "title": "SKF 6206 Deep Groove Ball Bearing", "base_price": 510.0},
]

SELLERS = [
    {"name": "Appario Industrial", "multiplier": 1.00},
    {"name": "Cloudtail Bearings", "multiplier": 1.02},
    {"name": "Darshita Traders", "multiplier": 0.99},
    {"name": "WS Retail Tools", "multiplier": 1.03},
]


def _build_offers(base_price: float, rng: random.Random) -> list[dict]:
    offers: list[dict] = []
    for seller in SELLERS:
        noisy_price = base_price * seller["multiplier"] * rng.uniform(0.96, 1.05)
        if rng.random() < 0.10:
            noisy_price *= rng.uniform(0.90, 0.95)

        offers.append(
            {
                "seller_name": seller["name"],
                "offer_price": round(noisy_price, 2),
                "availability": "In Stock" if rng.random() > 0.08 else "Only 2 left",
                "delivery_info": rng.choice(["1-2 days", "2-3 days", "3-5 days"]),
                "is_buy_box": False,
            }
        )

    offers.sort(key=lambda offer: offer["offer_price"] or 0.0)
    offers[0]["is_buy_box"] = True
    return offers


def seed_demo_data(days: int = 30, snapshots_per_day: int = 2) -> None:
    """Generate realistic demo records so the dashboard looks complete."""

    init_database()
    clear_all_data()
    rng = random.Random(42)
    start = datetime.now(UTC) - timedelta(days=days)

    for day_index in range(days):
        for snapshot_index in range(snapshots_per_day):
            captured_at = start + timedelta(days=day_index, hours=8 + (snapshot_index * 8))
            captured_at_text = captured_at.replace(microsecond=0).isoformat()

            for product in CATALOG:
                market_base = product["base_price"] * rng.uniform(0.97, 1.04)
                offers = _build_offers(market_base, rng)
                buy_box_offer = next(offer for offer in offers if offer["is_buy_box"])
                snapshot = {
                    "asin": product["asin"],
                    "title": product["title"],
                    "price": buy_box_offer["offer_price"],
                    "seller_name": buy_box_offer["seller_name"],
                    "buy_box_seller": buy_box_offer["seller_name"],
                    "availability": buy_box_offer["availability"],
                    "search_keyword": f"SKF bearing {product['model']}",
                    "product_url": f"https://www.amazon.in/dp/{product['asin']}",
                }
                save_snapshot(snapshot, offers, scraped_at=captured_at_text, create_alerts=True)


if __name__ == "__main__":
    seed_demo_data()
    print("Demo data loaded into MongoDB successfully.")
