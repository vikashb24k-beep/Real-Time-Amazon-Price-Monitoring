from __future__ import annotations

import argparse
import http.cookiejar
import os
import random
import re
import shutil
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote_plus, urljoin
from urllib.request import HTTPCookieProcessor, Request, build_opener

from bs4 import BeautifulSoup, Tag

from config import SETTINGS
from database import finish_scrape_run, init_database, save_snapshot, start_scrape_run


def human_delay() -> None:
    """Sleep for a short random time to look less robotic."""

    time.sleep(random.uniform(SETTINGS.min_delay_seconds, SETTINGS.max_delay_seconds))


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", value).strip()


def parse_price(value: str | None) -> float | None:
    """Turn text like '₹1,499.00' into 1499.0."""

    if not value:
        return None
    cleaned = value.replace(",", "")
    match = re.search(r"(\d+(?:\.\d+)?)", cleaned)
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def first_text(root: BeautifulSoup | Tag, selectors: list[str]) -> str:
    """Try multiple CSS selectors and return the first non-empty text."""

    for selector in selectors:
        element = root.select_one(selector)
        if element:
            text = clean_text(element.get_text(" ", strip=True))
            if text:
                return text
    return ""


def first_element(root: BeautifulSoup | Tag, selectors: list[str]) -> Tag | None:
    """Try multiple CSS selectors and return the first matching element."""

    for selector in selectors:
        element = root.select_one(selector)
        if element:
            return element
    return None


def seller_names_match(left: str | None, right: str | None) -> bool:
    if not left or not right:
        return False

    def normalize(text: str) -> str:
        return re.sub(r"[^a-z0-9]+", "", text.lower())

    return normalize(left) == normalize(right)


@dataclass(slots=True)
class PageClient:
    mode: str
    user_agent: str
    driver: Any | None = None
    components: dict[str, Any] | None = None
    opener: Any | None = None
    profile_dir: Path | None = None
    cache_dir: Path | None = None
    driver_log_path: Path | None = None

    def get_html(
        self,
        url: str,
        *,
        wait_selector: str | None = None,
        referer: str | None = None,
    ) -> str:
        if self.driver is not None:
            self.driver.get(url)
            human_delay()
            if wait_selector and self.components:
                try:
                    self.components["WebDriverWait"](self.driver, SETTINGS.page_timeout_seconds).until(
                        self.components["EC"].presence_of_element_located(
                            (self.components["By"].CSS_SELECTOR, wait_selector)
                        )
                    )
                except self.components["TimeoutException"]:
                    pass
            return self.driver.page_source

        if self.opener is None:
            raise RuntimeError("HTTP client is not initialized.")

        request = Request(url, headers=build_http_headers(self.user_agent, referer=referer))
        try:
            with self.opener.open(request, timeout=SETTINGS.page_timeout_seconds) as response:
                charset = response.headers.get_content_charset() or "utf-8"
                html = response.read().decode(charset, errors="ignore")
        except HTTPError as exc:
            raise RuntimeError(
                f"HTTP mode could not load {url} (status {exc.code}). "
                "Amazon may have blocked the request."
            ) from exc
        except URLError as exc:
            raise RuntimeError(f"HTTP mode could not load {url}: {exc.reason}") from exc

        human_delay()
        return html

    def close(self) -> None:
        if self.driver is not None:
            self.driver.quit()
        for path in (self.profile_dir, self.cache_dir):
            if path:
                shutil.rmtree(path, ignore_errors=True)


def build_http_headers(user_agent: str, *, referer: str | None = None) -> dict[str, str]:
    headers = {
        "Accept": (
            "text/html,application/xhtml+xml,application/xml;q=0.9,"
            "image/avif,image/webp,*/*;q=0.8"
        ),
        "Accept-Language": "en-IN,en;q=0.9",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
        "Upgrade-Insecure-Requests": "1",
        "User-Agent": user_agent,
    }
    if referer:
        headers["Referer"] = referer
    return headers


def ensure_localhost_bypass() -> None:
    current = os.getenv("NO_PROXY", "").strip()
    needed = ["localhost", "127.0.0.1", "::1"]
    existing = {value.strip().lower() for value in current.split(",") if value.strip()}
    for item in needed:
        if item.lower() not in existing:
            current = f"{current},{item}" if current else item
    os.environ["NO_PROXY"] = current


def clear_inherited_chrome_env() -> None:
    for name in ("CHROME_CRASHPAD_PIPE_NAME", "CHROME_HEADLESS", "CHROME_WRAPPER"):
        os.environ.pop(name, None)


def resolve_chrome_binary() -> Path | None:
    override = os.getenv("CHROME_BINARY", "").strip()
    candidates = [Path(override)] if override else []
    candidates.extend(
        [
            Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
            Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
            Path.home() / "AppData" / "Local" / "Google" / "Chrome" / "Application" / "chrome.exe",
        ]
    )

    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate).lower()
        if key in seen:
            continue
        seen.add(key)
        if candidate.exists():
            return candidate
    return None


def resolve_chromedriver_path(components: dict[str, Any]) -> Path:
    override = os.getenv("CHROMEDRIVER_PATH", "").strip()
    candidates: list[Path] = []
    if override:
        candidates.append(Path(override))

    on_path = shutil.which("chromedriver")
    if on_path:
        candidates.append(Path(on_path))

    local_driver_dir = SETTINGS.base_dir / "drivers"
    if local_driver_dir.exists():
        candidates.extend(local_driver_dir.rglob("chromedriver.exe"))

    cache_root = Path.home() / ".wdm" / "drivers" / "chromedriver"
    if cache_root.exists():
        candidates.extend(cache_root.rglob("chromedriver.exe"))

    seen: set[str] = set()
    for candidate in sorted(
        candidates,
        key=lambda path: path.stat().st_mtime if path.exists() else 0,
        reverse=True,
    ):
        key = str(candidate).lower()
        if key in seen:
            continue
        seen.add(key)
        if candidate.exists():
            return candidate

    try:
        return Path(components["ChromeDriverManager"]().install())
    except Exception as exc:
        proxy_values = [
            f"{name}={value}"
            for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY")
            if (value := os.getenv(name))
        ]
        proxy_hint = ""
        if proxy_values:
            proxy_hint = f" Active proxy settings may be blocking downloads: {', '.join(proxy_values)}."
        raise RuntimeError(
            "Could not find a usable ChromeDriver binary. "
            "Set CHROMEDRIVER_PATH to a local chromedriver.exe or place one under a local drivers folder."
            f"{proxy_hint}"
        ) from exc


def detect_amazon_block(soup: BeautifulSoup, url: str) -> None:
    text = clean_text(soup.get_text(" ", strip=True)).lower()
    markers = (
        "sorry, we just need to make sure you're not a robot",
        "enter the characters you see below",
        "type the characters you see in this image",
        "api-services-support@amazon.com",
    )
    if any(marker in text for marker in markers):
        raise RuntimeError(
            f"Amazon served an anti-bot page for {url}. "
            "Try again later, run with --headed, or use a different network/proxy."
        )


def load_selenium_components() -> dict[str, Any]:
    """Import Selenium only when the scraper is actually used.

    This keeps the Streamlit dashboard usable even before Selenium is
    installed.
    """

    try:
        from selenium import webdriver
        from selenium.common.exceptions import TimeoutException
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.support.ui import WebDriverWait
        from webdriver_manager.chrome import ChromeDriverManager
    except ImportError as exc:
        raise RuntimeError(
            "Selenium dependencies are missing. Install them with:\n"
            "pip install -r requirements.txt"
        ) from exc

    return {
        "webdriver": webdriver,
        "TimeoutException": TimeoutException,
        "Options": Options,
        "Service": Service,
        "By": By,
        "EC": EC,
        "WebDriverWait": WebDriverWait,
        "ChromeDriverManager": ChromeDriverManager,
    }


def create_selenium_client(headless: bool = True, *, user_agent: str | None = None) -> PageClient:
    components = load_selenium_components()
    options = components["Options"]()
    clear_inherited_chrome_env()
    ensure_localhost_bypass()

    chrome_binary = resolve_chrome_binary()
    if chrome_binary:
        options.binary_location = str(chrome_binary)

    browser_user_agent = user_agent or SETTINGS.random_user_agent()
    selenium_dir = SETTINGS.data_dir / "selenium"
    selenium_dir.mkdir(parents=True, exist_ok=True)
    profile_dir = Path(tempfile.mkdtemp(prefix="amazon-monitor-chrome-profile-"))
    cache_dir = Path(tempfile.mkdtemp(prefix="amazon-monitor-chrome-cache-"))
    log_path = selenium_dir / f"chromedriver-{int(time.time())}.log"

    if headless:
        options.add_argument("--headless=new")

    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--no-sandbox")
    options.add_argument("--remote-debugging-pipe")
    options.add_argument("--disable-breakpad")
    options.add_argument("--disable-crash-reporter")
    options.add_argument("--lang=en-IN")
    options.add_argument("--window-size=1440,2200")
    options.add_argument(f"--user-agent={browser_user_agent}")
    options.add_argument(f"--user-data-dir={profile_dir}")
    options.add_argument(f"--disk-cache-dir={cache_dir}")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)

    driver_path = resolve_chromedriver_path(components)
    service = components["Service"](
        executable_path=str(driver_path),
        log_output=str(log_path),
        service_args=["--verbose"],
    )

    try:
        driver = components["webdriver"].Chrome(service=service, options=options)
    except Exception as exc:
        shutil.rmtree(profile_dir, ignore_errors=True)
        shutil.rmtree(cache_dir, ignore_errors=True)
        raise RuntimeError(
            "Chrome could not start. "
            f"ChromeDriver log: {log_path}. "
            "If Chrome itself opens normally on your desktop, try running the scraper with --backend http "
            "or set CHROMEDRIVER_PATH/CHROME_BINARY explicitly."
        ) from exc

    driver.set_page_load_timeout(SETTINGS.page_timeout_seconds)
    driver.execute_cdp_cmd(
        "Page.addScriptToEvaluateOnNewDocument",
        {
            "source": """
                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
                Object.defineProperty(navigator, 'languages', {get: () => ['en-IN', 'en']});
                Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4]});
            """
        },
    )
    return PageClient(
        mode="selenium",
        user_agent=browser_user_agent,
        driver=driver,
        components=components,
        profile_dir=profile_dir,
        cache_dir=cache_dir,
        driver_log_path=log_path,
    )


def create_http_client(*, user_agent: str | None = None) -> PageClient:
    browser_user_agent = user_agent or SETTINGS.random_user_agent()
    cookie_jar = http.cookiejar.CookieJar()
    opener = build_opener(HTTPCookieProcessor(cookie_jar))
    return PageClient(mode="http", user_agent=browser_user_agent, opener=opener)


def create_page_client(headless: bool = True, *, backend: str = "auto") -> PageClient:
    normalized_backend = backend.lower()
    if normalized_backend not in {"auto", "selenium", "http"}:
        raise ValueError(f"Unsupported backend '{backend}'.")

    shared_user_agent = SETTINGS.random_user_agent()
    if normalized_backend in {"auto", "selenium"}:
        try:
            return create_selenium_client(headless=headless, user_agent=shared_user_agent)
        except Exception as exc:
            if normalized_backend == "selenium":
                raise
            print(f"Selenium startup failed: {exc}")
            print("Falling back to HTTP mode for this run.")

    return create_http_client(user_agent=shared_user_agent)


def search_products(client: PageClient, search_keyword: str) -> list[dict[str, Any]]:
    """Open Amazon search and collect basic product information."""

    search_url = f"https://www.amazon.in/s?k={quote_plus(search_keyword)}"
    html = client.get_html(search_url, wait_selector="div.s-result-item[data-asin]")
    soup = BeautifulSoup(html, "lxml")
    detect_amazon_block(soup, search_url)
    results: list[dict[str, Any]] = []

    for card in soup.select("div.s-result-item[data-asin]"):
        asin = clean_text(card.get("data-asin"))
        if not asin:
            continue

        title = first_text(card, ["h2 span", "span.a-size-medium"])
        link = first_element(
            card,
            [
                "h2 a[href]",
                "a.s-line-clamp-4[href]",
                "a.s-line-clamp-2[href]",
                "a.a-link-normal.s-no-outline[href]",
                "a.a-link-normal[href*='/dp/']",
                "a.a-link-normal[href*='url=%2F']",
            ],
        )
        price = parse_price(first_text(card, [".a-price .a-offscreen", ".a-price-whole"]))
        seller_name = first_text(
            card,
            [
                ".a-row.a-size-base.a-color-secondary .a-size-base",
                ".a-size-base-plus.a-color-base",
                ".a-size-base.a-color-secondary",
            ],
        )

        if not title or not link:
            continue

        product_url = urljoin("https://www.amazon.in", link.get("href", ""))
        results.append(
            {
                "asin": asin,
                "title": title,
                "price": price,
                "seller_name": seller_name,
                "product_url": product_url,
                "search_keyword": search_keyword,
            }
        )

    deduped: list[dict[str, Any]] = []
    seen_asins: set[str] = set()
    for result in results:
        if result["asin"] in seen_asins:
            continue
        deduped.append(result)
        seen_asins.add(result["asin"])
        if len(deduped) >= SETTINGS.max_products_per_query:
            break

    return deduped


def extract_product_detail(
    client: PageClient,
    basic_result: dict[str, Any],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Visit the product page and offer page for richer product data."""

    html = client.get_html(
        basic_result["product_url"],
        wait_selector="#productTitle, #title",
        referer=f"https://www.amazon.in/s?k={quote_plus(basic_result['search_keyword'])}",
    )
    soup = BeautifulSoup(html, "lxml")
    detect_amazon_block(soup, basic_result["product_url"])
    title = first_text(soup, ["#productTitle", "#title span"]) or basic_result["title"]
    price = parse_price(
        first_text(
            soup,
            [
                "#corePriceDisplay_desktop_feature_div .a-price .a-offscreen",
                "#corePrice_feature_div .a-price .a-offscreen",
                ".a-price .a-offscreen",
            ],
        )
    ) or basic_result["price"]
    availability = first_text(soup, ["#availability span", "#outOfStock", "#deliveryBlockMessage"])
    buy_box_seller = first_text(
        soup,
        [
            "#sellerProfileTriggerId",
            "#merchantInfo a",
            "#tabular-buybox-text a",
            "#merchant-info a",
        ],
    )
    search_seller = basic_result.get("seller_name") or buy_box_seller

    offers = extract_offers_page(
        client,
        basic_result["asin"],
        referer=basic_result["product_url"],
        buy_box_seller=buy_box_seller,
        fallback_price=price,
        fallback_availability=availability or "Unknown",
    )

    if not buy_box_seller and offers:
        buy_box_offer = next((offer for offer in offers if offer["is_buy_box"]), offers[0])
        buy_box_seller = buy_box_offer["seller_name"]

    snapshot = {
        "asin": basic_result["asin"],
        "title": title,
        "price": price,
        "seller_name": search_seller or buy_box_seller or "Unknown Seller",
        "buy_box_seller": buy_box_seller or search_seller or "Unknown Seller",
        "availability": availability or "Unknown",
        "search_keyword": basic_result["search_keyword"],
        "product_url": basic_result["product_url"],
    }
    return snapshot, offers


def extract_offers_page(
    client: PageClient,
    asin: str,
    *,
    referer: str,
    buy_box_seller: str,
    fallback_price: float | None,
    fallback_availability: str,
) -> list[dict[str, Any]]:
    """Load the Amazon offer listing page and capture visible sellers."""

    offers_url = f"https://www.amazon.in/gp/offer-listing/{asin}"
    html = client.get_html(offers_url, wait_selector="div.aod-offer", referer=referer)
    soup = BeautifulSoup(html, "lxml")
    detect_amazon_block(soup, offers_url)

    offers: list[dict[str, Any]] = []
    for card in soup.select("div.aod-offer"):
        seller_name = first_text(
            card,
            [
                "#aod-offer-soldBy .a-size-small a",
                "#aod-offer-soldBy .a-size-small",
                ".a-fixed-left-grid-col.a-col-right .a-size-small a",
                ".a-fixed-left-grid-col.a-col-right .a-size-small",
            ],
        ) or "Unknown Seller"
        offer_price = parse_price(first_text(card, [".a-price .a-offscreen", ".a-offscreen"]))
        availability = first_text(card, [".aod-delivery-promise", "#delivery-message"]) or fallback_availability
        delivery_info = first_text(card, [".aod-delivery-promise", ".aod-delivery-column"])
        offers.append(
            {
                "seller_name": seller_name,
                "offer_price": offer_price if offer_price is not None else fallback_price,
                "availability": availability,
                "delivery_info": delivery_info,
                "is_buy_box": seller_names_match(seller_name, buy_box_seller),
            }
        )

    if not offers and fallback_price is not None:
        offers = [
            {
                "seller_name": buy_box_seller or "Unknown Seller",
                "offer_price": fallback_price,
                "availability": fallback_availability,
                "delivery_info": "Not available",
                "is_buy_box": True,
            }
        ]

    if offers and not any(offer["is_buy_box"] for offer in offers):
        offers = sorted(offers, key=lambda offer: offer.get("offer_price") or float("inf"))
        offers[0]["is_buy_box"] = True

    return offers


def run_monitoring_job(
    models: list[str] | None = None,
    *,
    headless: bool | None = None,
    backend: str = "auto",
) -> dict[str, int]:
    """Run the full scraping pipeline for all configured SKF models."""

    init_database()
    active_models = models or SETTINGS.default_models
    use_headless = SETTINGS.headless_browser if headless is None else headless
    client = create_page_client(headless=use_headless, backend=backend)
    print(f"Scraper backend: {client.mode}")

    products_saved = 0
    alerts_raised = 0
    processed_asins: set[str] = set()

    try:
        for model in active_models:
            search_keyword = SETTINGS.build_search_query(model)
            run_id = start_scrape_run(search_keyword)

            try:
                search_results = search_products(client, search_keyword)
                for result in search_results:
                    asin = result["asin"]
                    if asin in processed_asins:
                        continue

                    try:
                        snapshot, offers = extract_product_detail(client, result)
                        alerts = save_snapshot(
                            snapshot,
                            offers,
                            price_drop_threshold_pct=SETTINGS.price_drop_threshold_pct,
                        )
                        processed_asins.add(asin)
                        products_saved += 1
                        alerts_raised += len(alerts)

                        print(
                            f"Saved {asin} | {snapshot['title']} | "
                            f"Rs {(snapshot.get('price') or 0):.2f} | Buy Box: {snapshot['buy_box_seller']}"
                        )
                        for alert in alerts:
                            print(f"[ALERT] {alert['message']}")
                    except Exception as exc:
                        print(f"Could not process ASIN {asin}: {exc}")

                finish_scrape_run(
                    run_id,
                    status="success",
                    products_found=len(search_results),
                    notes=f"Saved {products_saved} products so far.",
                )
            except Exception as exc:
                finish_scrape_run(run_id, status="failed", products_found=0, notes=str(exc))
                print(f"Search failed for '{search_keyword}': {exc}")
    finally:
        client.close()

    return {"products_saved": products_saved, "alerts_raised": alerts_raised}


def main() -> None:
    parser = argparse.ArgumentParser(description="Scrape Amazon India for SKF bearing products.")
    parser.add_argument(
        "--models",
        nargs="*",
        default=None,
        help="Bearing models to search, for example: 6205 6203 6202",
    )
    parser.add_argument(
        "--headed",
        action="store_true",
        help="Open a visible browser window instead of running headless.",
    )
    parser.add_argument(
        "--backend",
        choices=["auto", "selenium", "http"],
        default="auto",
        help="Choose Selenium, plain HTTP, or auto-fallback if Chrome cannot start.",
    )
    args = parser.parse_args()

    summary = run_monitoring_job(models=args.models, headless=not args.headed, backend=args.backend)
    print(
        f"Scraping complete. Products saved: {summary['products_saved']}, "
        f"alerts raised: {summary['alerts_raised']}"
    )


if __name__ == "__main__":
    main()
