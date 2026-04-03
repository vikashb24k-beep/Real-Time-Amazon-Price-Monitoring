from __future__ import annotations

import os
import random
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(slots=True)
class Settings:
    """Central place for project settings."""

    project_name: str = "Amazon Price Monitoring System"
    base_dir: Path = field(default_factory=lambda: Path(__file__).resolve().parent)
    data_dir: Path = field(default_factory=lambda: Path(__file__).resolve().parent / "data")
    mongo_uri: str = field(default_factory=lambda: os.getenv("MONGO_URI", "mongodb://localhost:27017/"))
    mongo_db_name: str = field(default_factory=lambda: os.getenv("MONGO_DB_NAME", "amazon_price_monitor"))
    use_mock_mongo: bool = field(
        default_factory=lambda: os.getenv("USE_MOCK_MONGO", "").strip().lower() in {"1", "true", "yes", "on"}
    )
    mongo_connect_timeout_ms: int = 5000
    default_models: list[str] = field(default_factory=lambda: ["6205", "6203", "6202", "6206"])
    max_products_per_query: int = 5
    headless_browser: bool = True
    min_delay_seconds: float = 2.0
    max_delay_seconds: float = 4.5
    page_timeout_seconds: int = 30
    price_drop_threshold_pct: float = 3.0
    chart_days_default: int = 30
    user_agents: list[str] = field(
        default_factory=lambda: [
            (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            ),
            (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
            ),
            (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
                "(KHTML, like Gecko) Version/17.3 Safari/605.1.15"
            ),
        ]
    )

    def ensure_directories(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def build_search_query(self, model: str) -> str:
        return f"SKF bearing {model}"

    def random_user_agent(self) -> str:
        return random.choice(self.user_agents)


SETTINGS = Settings()
SETTINGS.ensure_directories()
