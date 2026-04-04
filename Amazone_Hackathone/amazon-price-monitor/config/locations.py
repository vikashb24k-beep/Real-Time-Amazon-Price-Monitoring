"""
Shared delivery-location catalogue and helpers.

This keeps scraper headers, Playwright geo contexts, repository location
metadata, and analytics labels aligned around the same pincode map.
"""
from __future__ import annotations

from typing import Any

LOCATION_DETAILS: dict[str, dict[str, Any]] = {
    "600001": {
        "city": "Chennai",
        "state": "Tamil Nadu",
        "latitude": 13.0827,
        "longitude": 80.2707,
    },
    "110001": {
        "city": "Delhi",
        "state": "Delhi",
        "latitude": 28.6139,
        "longitude": 77.2090,
    },
    "400001": {
        "city": "Mumbai",
        "state": "Maharashtra",
        "latitude": 18.9388,
        "longitude": 72.8354,
    },
    "560001": {
        "city": "Bangalore",
        "state": "Karnataka",
        "latitude": 12.9716,
        "longitude": 77.5946,
    },
    "700001": {
        "city": "Kolkata",
        "state": "West Bengal",
        "latitude": 22.5726,
        "longitude": 88.3639,
    },
}

DEFAULT_LOCATION_PINCODES = ["600001", "110001", "400001"]


def city_state_for_pincode(pincode: str | None) -> tuple[str | None, str | None]:
    details = LOCATION_DETAILS.get(pincode or "")
    if not details:
        return None, None
    return details["city"], details["state"]


def city_for_pincode(pincode: str | None) -> str | None:
    return city_state_for_pincode(pincode)[0]


def location_headers(pincode: str) -> dict[str, str]:
    """
    Build Amazon delivery-context headers for a given pincode.

    We keep this lightweight and deterministic: pincode cookie for delivery
    context plus standard India locale headers. Proxy rotation remains handled
    separately by downloader middleware.
    """
    return {
        "Cookie": (
            "x-main=; i18n-prefs=INR; lc-acbin=en_IN; "
            "session-id=; ubid-acbin=; sp-cdn=L5Z9:IN; "
            f"pincode={pincode}"
        ),
        "Accept-Language": "en-IN,en;q=0.9",
        "X-Requested-With": "XMLHttpRequest",
    }


def playwright_context_name(pincode: str) -> str:
    return f"location_{pincode}" if pincode else "default"


def build_playwright_contexts(
    pincodes: list[str],
    viewport: dict[str, int],
) -> dict[str, dict[str, Any]]:
    """
    Return one Playwright context per location plus a default alias.
    """
    ordered = list(dict.fromkeys(pincodes or DEFAULT_LOCATION_PINCODES))
    if not ordered:
        ordered = list(DEFAULT_LOCATION_PINCODES)

    contexts: dict[str, dict[str, Any]] = {
        "default": _playwright_context(ordered[0], viewport),
    }
    for pincode in ordered:
        contexts[playwright_context_name(pincode)] = _playwright_context(pincode, viewport)
    return contexts


def _playwright_context(pincode: str, viewport: dict[str, int]) -> dict[str, Any]:
    details = LOCATION_DETAILS.get(pincode, {})
    return {
        "viewport": viewport,
        "locale": "en-IN",
        "timezone_id": "Asia/Kolkata",
        "geolocation": {
            "longitude": details.get("longitude", 78.9629),
            "latitude": details.get("latitude", 20.5937),
        },
        "permissions": ["geolocation"],
        "java_script_enabled": True,
        "bypass_csp": True,
        "color_scheme": "light",
        "extra_http_headers": {
            "Accept-Language": "en-IN,en;q=0.9",
        },
    }
