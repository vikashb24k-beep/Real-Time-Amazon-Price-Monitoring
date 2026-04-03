from __future__ import annotations

import os
import random
from dataclasses import dataclass, field
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional during very early setup
    load_dotenv = None


BASE_DIR = Path(__file__).resolve().parent


def load_local_env_files() -> None:
    """Load root and local .env files when python-dotenv is available."""

    if load_dotenv is None:
        return

    root_env = BASE_DIR.parent / ".env"
    local_env = BASE_DIR / ".env"

    if root_env.exists():
        load_dotenv(root_env, override=False)
    if local_env.exists():
        # Let the dashboard-specific .env override broader repo defaults.
        load_dotenv(local_env, override=True)


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


load_local_env_files()


@dataclass(slots=True)
class Settings:
    """Central place for project settings."""

    project_name: str = "Amazon Price Monitoring System"
    base_dir: Path = field(default_factory=lambda: BASE_DIR)
    data_dir: Path = field(default_factory=lambda: BASE_DIR / "data")
    mongo_uri: str = field(default_factory=lambda: os.getenv("MONGO_URI", "mongodb://localhost:27017/"))
    mongo_db_name: str = field(default_factory=lambda: os.getenv("MONGO_DB_NAME", "amazon_price_monitor"))
    use_mock_mongo: bool = field(
        default_factory=lambda: _env_bool("USE_MOCK_MONGO", False)
    )
    mongo_connect_timeout_ms: int = field(default_factory=lambda: _env_int("MONGO_CONNECT_TIMEOUT_MS", 5000))
    default_models: list[str] = field(default_factory=lambda: ["6205", "6203", "6202", "6206"])
    max_products_per_query: int = field(default_factory=lambda: _env_int("MAX_PRODUCTS_PER_QUERY", 5))
    headless_browser: bool = field(default_factory=lambda: _env_bool("HEADLESS_BROWSER", True))
    min_delay_seconds: float = field(default_factory=lambda: _env_float("MIN_DELAY_SECONDS", 1.0))
    max_delay_seconds: float = field(default_factory=lambda: _env_float("MAX_DELAY_SECONDS", 2.0))
    page_timeout_seconds: int = field(default_factory=lambda: _env_int("PAGE_TIMEOUT_SECONDS", 20))
    price_drop_threshold_pct: float = field(default_factory=lambda: _env_float("PRICE_DROP_THRESHOLD_PCT", 3.0))
    chart_days_default: int = field(default_factory=lambda: _env_int("CHART_DAYS_DEFAULT", 30))
    user_agents: list[str] = field(
        default_factory=lambda: [
            (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/146.0.7680.178 Safari/537.36"
            ),
            (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36"
            ),
            (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/144.0.0.0 Safari/537.36"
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
