"""
AnalyticsService derives business insights from raw repository data.

All methods return plain Python dicts or Pandas DataFrames so callers
(FastAPI routes, Streamlit dashboards, notebooks) stay decoupled.
"""
from __future__ import annotations

from datetime import timezone
from typing import Any

import pandas as pd

from config.locations import city_for_pincode
from config.settings import get_settings
from database.repository import MonitoringRepository

UTC = timezone.utc
settings = get_settings()


class AnalyticsService:
    def __init__(self, repository: MonitoringRepository) -> None:
        self.repo = repository

    def _listing_history(
        self,
        asin: str | None = None,
        location: str | None = None,
    ) -> pd.DataFrame:
        """
        Normalize listing history to one row per ASIN × seller × timestamp.

        Listing snapshots may contain repeated rows across locations for the
        same scrape moment. For cross-location analysis we collapse those rows
        so repricing analytics are not artificially inflated.
        """
        frame = self.repo.listings_frame(asin)
        if frame.empty:
            return frame

        if location:
            frame = frame[frame["location"] == location].copy()
            if frame.empty:
                return frame

        grouped = (
            frame.sort_values(["asin", "seller_id", "timestamp", "price"])
            .groupby(["asin", "seller_id", "seller_name", "timestamp"], as_index=False)
            .agg(
                title=("title", "first"),
                price=("price", "mean"),
                mrp=("mrp", "first"),
                is_buybox=("is_buybox", "max"),
                is_fba=("is_fba", "max"),
                availability=("availability", "first"),
                seller_rating=("seller_rating", "mean"),
            )
        )
        grouped["price"] = grouped["price"].round(2)
        grouped["location"] = location
        if "seller_rating" in grouped.columns:
            grouped["seller_rating"] = grouped["seller_rating"].round(2)
        return grouped.sort_values(["timestamp", "price", "seller_name"]).reset_index(drop=True)

    def _change_activity(self, history: pd.DataFrame) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
        """Derive seller repricing activity metrics from normalized listing history."""
        if history.empty:
            return history, []

        ordered = history.sort_values(["seller_id", "timestamp"]).copy()
        ordered["prev_price"] = ordered.groupby("seller_id")["price"].shift(1)
        ordered["changed"] = ordered["prev_price"].notna() & (ordered["price"] != ordered["prev_price"])
        ordered["change_pct"] = (
            (ordered["price"] - ordered["prev_price"])
            .div(ordered["prev_price"])
            .mul(100)
            .round(2)
        )
        ordered["drop_pct"] = (
            (ordered["prev_price"] - ordered["price"])
            .div(ordered["prev_price"])
            .mul(100)
            .round(2)
        )

        stats: list[dict[str, Any]] = []
        for (seller_id, seller_name), group in ordered.groupby(["seller_id", "seller_name"], dropna=False):
            changed_rows = group[group["changed"]]
            latest_change = group[group["prev_price"].notna()].tail(1)
            latest_change_pct = (
                float(latest_change["change_pct"].iloc[0]) if not latest_change.empty else None
            )
            last_changed_at = (
                changed_rows["timestamp"].max().isoformat() if not changed_rows.empty else None
            )
            avg_change_pct = (
                round(float(changed_rows["change_pct"].abs().mean()), 2)
                if not changed_rows.empty else None
            )

            stats.append(
                {
                    "seller_id": seller_id,
                    "seller_name": seller_name,
                    "changes": int(changed_rows["changed"].sum()),
                    "drops": int((changed_rows["change_pct"] < 0).sum()),
                    "avg_change_pct": avg_change_pct,
                    "latest_change_pct": latest_change_pct,
                    "last_changed_at": last_changed_at,
                }
            )

        stats.sort(key=lambda item: (-item["changes"], str(item["seller_name"])))
        return ordered, stats

    def _classify_undercut(self, pct: float) -> str:
        if pct >= 5:
            return "aggressive"
        if pct >= 2:
            return "tactical"
        return "surgical"

    def _leaderboard_and_undercuts(
        self,
        history: pd.DataFrame,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """
        Calculate cheapest-seller leadership and undercut events over time.
        """
        if history.empty:
            return [], []

        snapshot_total = int(history["timestamp"].nunique())
        leader_rows: list[dict[str, Any]] = []
        undercutting_events: list[dict[str, Any]] = []

        for timestamp, group in history.groupby("timestamp", sort=True):
            priced = group.dropna(subset=["price"]).sort_values(["price", "seller_name"])
            if priced.empty:
                continue

            min_price = float(priced.iloc[0]["price"])
            leaders = priced[priced["price"] == min_price]
            distinct_prices = priced["price"].drop_duplicates().sort_values()
            second_price = float(distinct_prices.iloc[1]) if len(distinct_prices) > 1 else None
            lead_margin_pct = (
                round((second_price - min_price) / second_price * 100, 2)
                if second_price and second_price > 0 else None
            )

            for _, row in leaders.iterrows():
                leader_rows.append(
                    {
                        "seller_id": row["seller_id"],
                        "seller_name": row.get("seller_name"),
                        "timestamp": timestamp,
                        "lead_margin_pct": lead_margin_pct,
                    }
                )

            if lead_margin_pct and lead_margin_pct > 0 and len(leaders) == 1:
                winner = leaders.iloc[0]
                undercutting_events.append(
                    {
                        "asin": winner["asin"],
                        "seller_id": winner["seller_id"],
                        "seller_name": winner.get("seller_name"),
                        "price": min_price,
                        "next_competitor_price": second_price,
                        "undercut_pct": lead_margin_pct,
                        "strategy": self._classify_undercut(lead_margin_pct),
                        "timestamp": timestamp.isoformat(),
                    }
                )

        leaderboard: list[dict[str, Any]] = []
        if leader_rows:
            leader_df = pd.DataFrame(leader_rows)
            for (seller_id, seller_name), group in leader_df.groupby(["seller_id", "seller_name"], dropna=False):
                margins = group["lead_margin_pct"].dropna()
                leaderboard.append(
                    {
                        "seller_id": seller_id,
                        "seller_name": seller_name,
                        "leader_events": int(len(group)),
                        "leader_share_pct": round(float(len(group) / snapshot_total * 100), 2),
                        "avg_lead_margin_pct": (
                            round(float(margins.mean()), 2) if not margins.empty else None
                        ),
                    }
                )

        leaderboard.sort(key=lambda item: (-item["leader_events"], str(item["seller_name"])))
        return leaderboard, undercutting_events

    def _significant_drop_alerts(
        self,
        changed_history: pd.DataFrame,
        threshold_pct: float,
    ) -> list[dict[str, Any]]:
        if changed_history.empty:
            return []

        drops = changed_history[
            changed_history["prev_price"].notna() & (changed_history["drop_pct"] >= threshold_pct)
        ].copy()
        if drops.empty:
            return []

        drops = drops.sort_values(["timestamp", "drop_pct"], ascending=[False, False])
        return [
            {
                "seller_id": row["seller_id"],
                "seller_name": row.get("seller_name"),
                "previous_price": float(row["prev_price"]),
                "new_price": float(row["price"]),
                "drop_pct": float(row["drop_pct"]),
                "severity": self._severity_for_drop(float(row["drop_pct"]), threshold_pct),
                "message": (
                    f"{row.get('seller_name') or row['seller_id']} cut {row['asin']} "
                    f"by {float(row['drop_pct']):.1f}% to Rs {float(row['price']):.2f}"
                ),
                "timestamp": row["timestamp"].isoformat(),
            }
            for _, row in drops.iterrows()
        ]

    def _severity_for_drop(self, drop_pct: float, threshold_pct: float) -> str:
        if drop_pct >= max(10.0, threshold_pct * 2):
            return "critical"
        if drop_pct >= max(7.5, threshold_pct * 1.5):
            return "warning"
        return "info"

    # -----------------------------------------------------------------------
    # Summary dashboard
    # -----------------------------------------------------------------------

    def build_summary(self, asin: str | None = None) -> dict:
        """
        Aggregate KPIs for the main dashboard card grid.

        Returns:
            price_points, products_tracked, average_market_price,
            min_price_seller, frequent_price_changers,
            buy_box_win_rate, undercutting_events,
            seller_market_share, price_drop_events
        """
        prices = self.repo.price_history_frame(asin)
        buy_box = self.repo.buy_box_frame(asin)
        listings = self.repo.latest_market_snapshot()
        listing_history = self._listing_history(asin)

        if asin and not listings.empty:
            listings = listings[listings["asin"] == asin]

        empty = {
            "price_points": 0,
            "products_tracked": 0,
            "average_market_price": None,
            "min_price_seller": None,
            "frequent_price_changers": [],
            "buy_box_win_rate": [],
            "undercutting_events": [],
            "seller_market_share": [],
            "price_drop_events": [],
        }
        if prices.empty:
            return empty

        _, change_stats = self._change_activity(listing_history)
        frequent_price_changers = [
            {
                "seller_name": row["seller_name"],
                "changes": row["changes"],
            }
            for row in change_stats[:10]
        ]

        seller_market_share: list[dict] = []
        if not listings.empty:
            total_asins = listings["asin"].nunique()
            seller_market_share = (
                listings.groupby("seller_name")["asin"]
                .nunique()
                .div(total_asins)
                .mul(100)
                .round(2)
                .reset_index(name="market_share_pct")
                .to_dict(orient="records")
            )

        buy_box_win_rate: list[dict] = []
        if not buy_box.empty:
            buy_box_win_rate = (
                buy_box.groupby("seller_name")["asin"]
                .count()
                .div(len(buy_box))
                .mul(100)
                .round(2)
                .reset_index(name="win_rate_pct")
                .to_dict(orient="records")
            )

        min_price_seller = None
        if not listings.empty and "price" in listings.columns:
            min_row = listings.sort_values("price").iloc[0]
            min_price_seller = {
                "seller_name": min_row.get("seller_name"),
                "price": float(min_row["price"]),
                "asin": min_row["asin"],
            }

        return {
            "price_points": int(len(prices)),
            "products_tracked": int(prices["asin"].nunique()),
            "average_market_price": round(float(prices["price"].dropna().mean()), 2),
            "min_price_seller": min_price_seller,
            "frequent_price_changers": frequent_price_changers,
            "buy_box_win_rate": buy_box_win_rate,
            "undercutting_events": self.detect_undercutting(listings),
            "seller_market_share": seller_market_share,
            "price_drop_events": self.detect_price_drops(prices, threshold_pct=5.0),
        }

    # -----------------------------------------------------------------------
    # Price-drop detection
    # -----------------------------------------------------------------------

    def seller_price_trends(
        self,
        asin: str,
        location: str | None = None,
    ) -> dict[str, Any]:
        """Daily average price trend for every seller competing on one ASIN."""
        frame = self._listing_history(asin, location=location)
        if frame.empty:
            return {
                "asin": asin,
                "trends": [],
                "overall_min": None,
                "overall_max": None,
                "overall_avg": None,
            }

        frame = frame.dropna(subset=["price"]).copy()
        frame["date"] = frame["timestamp"].dt.strftime("%Y-%m-%d")
        daily = (
            frame.groupby(["date", "seller_name"])["price"]
            .mean()
            .round(2)
            .reset_index()
        )

        return {
            "asin": asin,
            "trends": daily.to_dict(orient="records"),
            "overall_min": float(frame["price"].min()),
            "overall_max": float(frame["price"].max()),
            "overall_avg": round(float(frame["price"].mean()), 2),
        }

    def build_competitor_intelligence(
        self,
        asin: str,
        location: str | None = None,
        significant_drop_pct: float | None = None,
    ) -> dict[str, Any]:
        """Assemble the ASIN-level competitor comparison payload for the dashboard."""
        threshold_pct = significant_drop_pct or settings.price_drop_threshold_pct
        history = self._listing_history(asin, location=location)
        trends = self.seller_price_trends(asin, location=location)

        if history.empty:
            return {
                "asin": asin,
                "title": None,
                "location": location,
                "refreshed_at": None,
                "significant_drop_threshold_pct": threshold_pct,
                "summary": {
                    "seller_count": 0,
                    "current_average_price": None,
                    "current_spread": None,
                    "current_leader": None,
                },
                "current_comparison": [],
                "historical_trends": [],
                "price_leaders": [],
                "frequent_price_changers": [],
                "undercutting_strategies": [],
                "significant_drop_alerts": [],
                "current_undercutting": None,
            }

        changed_history, change_stats = self._change_activity(history)
        price_leaders, undercutting_events = self._leaderboard_and_undercuts(history)
        significant_drop_alerts = self._significant_drop_alerts(changed_history, threshold_pct)

        latest_rows = (
            history.sort_values(["seller_id", "timestamp", "price"], ascending=[True, True, False])
            .groupby("seller_id", as_index=False)
            .tail(1)
            .sort_values(["price", "seller_name"])
            .reset_index(drop=True)
        )

        leader_row = latest_rows.iloc[0]
        leader_price = float(leader_row["price"])
        max_price = float(latest_rows["price"].max())
        current_spread = round(max_price - leader_price, 2)
        current_average_price = round(float(latest_rows["price"].mean()), 2)
        refreshed_at = latest_rows["timestamp"].max()

        change_map = {row["seller_id"]: row for row in change_stats}
        latest_alert_map: dict[str, dict[str, Any]] = {}
        for row in significant_drop_alerts:
            latest_alert_map.setdefault(str(row["seller_id"]), row)

        current_undercutting = None
        if len(latest_rows) > 1:
            second_price = float(latest_rows.iloc[1]["price"])
            undercut_pct = round((second_price - leader_price) / second_price * 100, 2)
            if undercut_pct > 0:
                current_undercutting = {
                    "seller_id": leader_row["seller_id"],
                    "seller_name": leader_row.get("seller_name"),
                    "price": leader_price,
                    "next_competitor_price": second_price,
                    "undercut_pct": undercut_pct,
                    "strategy": self._classify_undercut(undercut_pct),
                }

        current_comparison: list[dict[str, Any]] = []
        for _, row in latest_rows.iterrows():
            seller_id = row["seller_id"]
            seller_changes = change_map.get(seller_id, {})
            price_value = float(row["price"])
            gap_amount = round(price_value - leader_price, 2)
            gap_pct = round((gap_amount / leader_price) * 100, 2) if leader_price else 0.0
            drop_alert = latest_alert_map.get(seller_id)

            current_comparison.append(
                {
                    "seller_id": seller_id,
                    "seller_name": row.get("seller_name"),
                    "price": price_value,
                    "mrp": float(row["mrp"]) if pd.notna(row.get("mrp")) else None,
                    "seller_rating": (
                        float(row["seller_rating"]) if pd.notna(row.get("seller_rating")) else None
                    ),
                    "is_buybox": bool(row.get("is_buybox", False)),
                    "is_fba": bool(row.get("is_fba", False)),
                    "availability": row.get("availability"),
                    "gap_to_leader": gap_amount,
                    "gap_to_leader_pct": gap_pct,
                    "is_price_leader": seller_id == leader_row["seller_id"],
                    "price_changes": int(seller_changes.get("changes", 0)),
                    "latest_change_pct": seller_changes.get("latest_change_pct"),
                    "last_changed_at": seller_changes.get("last_changed_at"),
                    "significant_drop_detected": bool(drop_alert),
                    "alert_severity": drop_alert.get("severity") if drop_alert else None,
                    "timestamp": row["timestamp"].isoformat(),
                }
            )

        undercutting_strategies: list[dict[str, Any]] = []
        if undercutting_events:
            undercut_df = pd.DataFrame(undercutting_events)
            total_battles = len(undercut_df)
            for (seller_id, seller_name), group in undercut_df.groupby(["seller_id", "seller_name"], dropna=False):
                strategies = group["strategy"].value_counts()
                undercutting_strategies.append(
                    {
                        "seller_id": seller_id,
                        "seller_name": seller_name,
                        "undercut_events": int(len(group)),
                        "share_of_battles_pct": round(float(len(group) / total_battles * 100), 2),
                        "avg_undercut_pct": round(float(group["undercut_pct"].mean()), 2),
                        "max_undercut_pct": round(float(group["undercut_pct"].max()), 2),
                        "latest_undercut_pct": round(float(group.iloc[-1]["undercut_pct"]), 2),
                        "dominant_strategy": str(strategies.idxmax()),
                        "last_event_at": str(group.iloc[-1]["timestamp"]),
                    }
                )
            undercutting_strategies.sort(
                key=lambda item: (-item["undercut_events"], -item["avg_undercut_pct"])
            )

        return {
            "asin": asin,
            "title": leader_row.get("title"),
            "location": location,
            "refreshed_at": refreshed_at.isoformat() if hasattr(refreshed_at, "isoformat") else None,
            "significant_drop_threshold_pct": threshold_pct,
            "summary": {
                "seller_count": int(latest_rows["seller_id"].nunique()),
                "current_average_price": current_average_price,
                "current_spread": current_spread,
                "current_leader": {
                    "seller_id": leader_row["seller_id"],
                    "seller_name": leader_row.get("seller_name"),
                    "price": leader_price,
                },
            },
            "current_comparison": current_comparison,
            "historical_trends": trends["trends"],
            "price_leaders": price_leaders,
            "frequent_price_changers": change_stats,
            "undercutting_strategies": undercutting_strategies,
            "significant_drop_alerts": significant_drop_alerts[:20],
            "current_undercutting": current_undercutting,
        }

    def detect_price_drops(
        self,
        prices: pd.DataFrame | None = None,
        asin: str | None = None,
        threshold_pct: float = 5.0,
    ) -> list[dict]:
        """
        Return rows where price fell by >= threshold_pct vs previous reading.
        Operates on a pre-built DataFrame or fetches from repository.
        """
        if prices is None:
            prices = self.repo.price_history_frame(asin)
        if prices.empty:
            return []

        df = prices.sort_values("timestamp").copy()
        df["prev_price"] = df.groupby("asin")["price"].shift(1)
        df = df.dropna(subset=["prev_price"])
        df["drop_pct"] = ((df["prev_price"] - df["price"]) / df["prev_price"] * 100).round(2)
        drops = df[df["drop_pct"] >= threshold_pct].copy()
        drops = drops.sort_values("drop_pct", ascending=False)

        return [
            {
                "asin": row["asin"],
                "prev_price": float(row["prev_price"]),
                "new_price": float(row["price"]),
                "drop_pct": float(row["drop_pct"]),
                "seller_name": row.get("seller_name"),
                "timestamp": row["timestamp"].isoformat()
                if hasattr(row["timestamp"], "isoformat")
                else str(row["timestamp"]),
            }
            for _, row in drops.iterrows()
        ]

    # -----------------------------------------------------------------------
    # Undercutting detection
    # -----------------------------------------------------------------------

    def detect_undercutting(self, listings: pd.DataFrame | None = None) -> list[dict]:
        """
        For each ASIN, flag when the cheapest seller is > 0% cheaper than
        the second-cheapest.
        """
        if listings is None:
            listings = self.repo.latest_market_snapshot()
        if listings.empty:
            return []

        records: list[dict] = []
        price_col = "price" if "price" in listings.columns else "offer_price"
        for asin, group in listings.groupby("asin"):
            prices_sorted = group[price_col].dropna().sort_values()
            if len(prices_sorted) < 2:
                continue
            min_price = prices_sorted.iloc[0]
            second_price = prices_sorted.iloc[1]
            delta_pct = round((second_price - min_price) / second_price * 100, 2)
            if delta_pct <= 0:
                continue
            winner_row = group.loc[group[price_col] == min_price].iloc[0]
            records.append(
                {
                    "asin": str(asin),
                    "seller_name": winner_row.get("seller_name"),
                    "price": float(min_price),
                    "undercut_pct": delta_pct,
                }
            )
        return sorted(records, key=lambda record: record["undercut_pct"], reverse=True)

    # -----------------------------------------------------------------------
    # OHLC price bars
    # -----------------------------------------------------------------------

    def price_ohlc(self, asin: str, period: str = "D") -> pd.DataFrame:
        """
        Return open/high/low/close bars grouped by `period` ('D'=daily, 'W'=weekly).
        Tries the DB view first; falls back to in-memory computation.
        """
        try:
            df = self.repo.daily_price_ohlc(asin)
            if not df.empty:
                return df
        except Exception:
            pass

        raw = self.repo.price_history_frame(asin)
        if raw.empty:
            return raw

        raw["bucket"] = raw["timestamp"].dt.to_period(period).dt.start_time
        grouped = raw.groupby("bucket")["price"]
        ohlc = grouped.agg(
            low="min",
            high="max",
            open=lambda series: series.iloc[0],
            close=lambda series: series.iloc[-1],
            avg_price="mean",
            sample_count="count",
        ).reset_index().rename(columns={"bucket": "day"})
        return ohlc

    # -----------------------------------------------------------------------
    # Seller competitiveness
    # -----------------------------------------------------------------------

    def seller_competitiveness(self, asin: str) -> pd.DataFrame:
        """Buy-box win-rate + avg price per seller for a given ASIN."""
        return self.repo.seller_competitiveness_frame(asin)

    # -----------------------------------------------------------------------
    # Price heatmap
    # -----------------------------------------------------------------------

    def price_heatmap(self, asin: str | None = None) -> pd.DataFrame:
        """Pivot seller x location to the minimum price."""
        listings = self.repo.latest_market_snapshot()
        if asin and not listings.empty:
            listings = listings[listings["asin"] == asin]
        if listings.empty:
            return listings

        price_col = "price" if "price" in listings.columns else "offer_price"
        return listings.pivot_table(
            index="seller_name",
            columns="location",
            values=price_col,
            aggfunc="min",
        )

    # -----------------------------------------------------------------------
    # Buy-box location intelligence
    # -----------------------------------------------------------------------

    def current_buy_box_snapshot(
        self,
        asin: str | None = None,
        locations: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """
        Return the latest buy-box row per ASIN × location.
        """
        frame = self.repo.buy_box_frame(asin)
        if frame.empty:
            return []

        if locations:
            frame = frame[frame["location"].isin(locations)].copy()
            if frame.empty:
                return []

        ordered_locations = list(dict.fromkeys(locations or settings.location_pincodes))
        order_map = {location: index for index, location in enumerate(ordered_locations)}
        latest = (
            frame.sort_values("captured_at")
            .groupby(["asin", "location"], dropna=False, as_index=False)
            .tail(1)
            .assign(location_order=lambda df: df["location"].map(order_map).fillna(len(order_map)))
            .sort_values(["asin", "location_order", "captured_at"])
        )
        latest["city"] = latest["location"].map(city_for_pincode)

        return [
            {
                "asin": row["asin"],
                "seller_id": row.get("seller_id"),
                "seller_name": row.get("seller_name"),
                "location": row.get("location"),
                "city": row.get("city"),
                "price": float(row["price"]) if pd.notna(row["price"]) else None,
                "captured_at": row["captured_at"].isoformat()
                if hasattr(row["captured_at"], "isoformat")
                else str(row["captured_at"]),
            }
            for _, row in latest.iterrows()
        ]

    def build_buy_box_location_intelligence(
        self,
        asin: str,
        locations: list[str] | None = None,
        significant_change_pct: float | None = None,
    ) -> dict[str, Any]:
        """
        Compare current buy-box winners across locations, plus switches and price
        changes over time for a single ASIN.
        """
        threshold_pct = significant_change_pct or settings.price_drop_threshold_pct
        frame = self.repo.buy_box_frame(asin)
        product = self.repo.get_product(asin)

        if locations:
            frame = frame[frame["location"].isin(locations)].copy()

        if frame.empty:
            return {
                "asin": asin,
                "title": product.get("title") if product else None,
                "refreshed_at": None,
                "significant_change_pct": threshold_pct,
                "summary": {
                    "location_count": 0,
                    "distinct_current_sellers": 0,
                    "same_seller_across_locations": False,
                    "current_price_spread": None,
                    "total_switch_events": 0,
                    "total_price_change_events": 0,
                },
                "current_by_location": [],
                "location_metrics": [],
                "timeline": [],
                "recent_seller_switches": [],
                "recent_price_fluctuations": [],
            }

        frame = frame.sort_values(["location", "captured_at"]).copy()
        ordered_locations = list(dict.fromkeys(locations or settings.location_pincodes))
        order_map = {location: index for index, location in enumerate(ordered_locations)}
        frame["city"] = frame["location"].map(city_for_pincode)
        frame["prev_seller_id"] = frame.groupby("location")["seller_id"].shift(1)
        frame["prev_seller_name"] = frame.groupby("location")["seller_name"].shift(1)
        frame["prev_price"] = frame.groupby("location")["price"].shift(1)
        frame["seller_switched"] = frame["prev_seller_id"].notna() & (
            frame["seller_id"] != frame["prev_seller_id"]
        )
        frame["price_changed"] = frame["prev_price"].notna() & (frame["price"] != frame["prev_price"])
        frame["price_change_pct"] = (
            (frame["price"] - frame["prev_price"])
            .div(frame["prev_price"])
            .mul(100)
            .round(2)
        )
        frame["abs_price_change_pct"] = frame["price_change_pct"].abs()
        frame["significant_price_change"] = (
            frame["price_changed"] & (frame["abs_price_change_pct"] >= threshold_pct)
        )

        latest = (
            frame.groupby("location", dropna=False, as_index=False)
            .tail(1)
            .assign(location_order=lambda df: df["location"].map(order_map).fillna(len(order_map)))
            .sort_values(["location_order", "captured_at"])
        )
        current_lowest_price = float(latest["price"].min())
        current_highest_price = float(latest["price"].max())
        current_sellers = latest["seller_name"].dropna().tolist()
        current_by_location: list[dict[str, Any]] = []
        for _, row in latest.iterrows():
            current_by_location.append(
                {
                    "location": row.get("location"),
                    "city": row.get("city"),
                    "seller_id": row.get("seller_id"),
                    "seller_name": row.get("seller_name"),
                    "price": float(row["price"]) if pd.notna(row["price"]) else None,
                    "captured_at": row["captured_at"].isoformat()
                    if hasattr(row["captured_at"], "isoformat")
                    else str(row["captured_at"]),
                    "gap_to_lowest_price": round(float(row["price"] - current_lowest_price), 2),
                    "is_lowest_price_location": float(row["price"]) == current_lowest_price,
                    "seller_switched": bool(row.get("seller_switched", False)),
                    "previous_seller_name": row.get("prev_seller_name"),
                    "previous_price": (
                        float(row["prev_price"]) if pd.notna(row.get("prev_price")) else None
                    ),
                    "latest_price_change_pct": (
                        float(row["price_change_pct"]) if pd.notna(row.get("price_change_pct")) else None
                    ),
                    "matches_cross_location_consensus": row.get("seller_name") in current_sellers
                    and current_sellers.count(row.get("seller_name")) == max(
                        current_sellers.count(name) for name in set(current_sellers)
                    ),
                }
            )

        location_metrics: list[dict[str, Any]] = []
        for location, group in frame.groupby("location", dropna=False):
            current = group.iloc[-1]
            location_metrics.append(
                {
                    "location": location,
                    "city": current.get("city"),
                    "current_seller_name": current.get("seller_name"),
                    "current_price": float(current["price"]) if pd.notna(current["price"]) else None,
                    "switch_count": int(group["seller_switched"].sum()),
                    "price_change_events": int(group["price_changed"].sum()),
                    "significant_price_changes": int(group["significant_price_change"].sum()),
                    "min_price": round(float(group["price"].min()), 2),
                    "max_price": round(float(group["price"].max()), 2),
                    "avg_price": round(float(group["price"].mean()), 2),
                    "latest_price_change_pct": (
                        float(current["price_change_pct"]) if pd.notna(current.get("price_change_pct")) else None
                    ),
                    "last_switch_at": (
                        group.loc[group["seller_switched"], "captured_at"].max().isoformat()
                        if group["seller_switched"].any()
                        else None
                    ),
                }
            )
        location_metrics.sort(key=lambda item: order_map.get(str(item["location"]), len(order_map)))

        switch_rows = frame[frame["seller_switched"]].sort_values("captured_at", ascending=False)
        recent_seller_switches = [
            {
                "location": row.get("location"),
                "city": row.get("city"),
                "previous_seller_name": row.get("prev_seller_name"),
                "new_seller_name": row.get("seller_name"),
                "previous_price": float(row["prev_price"]) if pd.notna(row.get("prev_price")) else None,
                "new_price": float(row["price"]) if pd.notna(row["price"]) else None,
                "captured_at": row["captured_at"].isoformat()
                if hasattr(row["captured_at"], "isoformat")
                else str(row["captured_at"]),
            }
            for _, row in switch_rows.head(20).iterrows()
        ]

        price_change_rows = frame[frame["price_changed"]].sort_values("captured_at", ascending=False)
        recent_price_fluctuations = [
            {
                "location": row.get("location"),
                "city": row.get("city"),
                "seller_name": row.get("seller_name"),
                "previous_price": float(row["prev_price"]) if pd.notna(row.get("prev_price")) else None,
                "new_price": float(row["price"]) if pd.notna(row["price"]) else None,
                "change_pct": float(row["price_change_pct"]) if pd.notna(row.get("price_change_pct")) else None,
                "significant": bool(row.get("significant_price_change", False)),
                "captured_at": row["captured_at"].isoformat()
                if hasattr(row["captured_at"], "isoformat")
                else str(row["captured_at"]),
            }
            for _, row in price_change_rows.head(20).iterrows()
        ]

        timeline = [
            {
                "captured_at": row["captured_at"].isoformat()
                if hasattr(row["captured_at"], "isoformat")
                else str(row["captured_at"]),
                "location": row.get("location"),
                "city": row.get("city"),
                "seller_name": row.get("seller_name"),
                "price": float(row["price"]) if pd.notna(row["price"]) else None,
            }
            for _, row in frame.iterrows()
        ]

        return {
            "asin": asin,
            "title": product.get("title") if product else None,
            "refreshed_at": latest["captured_at"].max().isoformat(),
            "significant_change_pct": threshold_pct,
            "summary": {
                "location_count": int(latest["location"].nunique()),
                "distinct_current_sellers": int(latest["seller_name"].nunique()),
                "same_seller_across_locations": int(latest["seller_name"].nunique()) == 1,
                "current_price_spread": round(current_highest_price - current_lowest_price, 2),
                "total_switch_events": int(frame["seller_switched"].sum()),
                "total_price_change_events": int(frame["price_changed"].sum()),
            },
            "current_by_location": current_by_location,
            "location_metrics": location_metrics,
            "timeline": timeline,
            "recent_seller_switches": recent_seller_switches,
            "recent_price_fluctuations": recent_price_fluctuations,
        }

    # -----------------------------------------------------------------------
    # Buy-box ownership %
    # -----------------------------------------------------------------------

    def buy_box_ownership(self, asin: str | None = None) -> list[dict]:
        """Return pct of buy-box captures per seller and ASIN."""
        df = self.repo.buy_box_frame(asin)
        if df.empty:
            return []

        grouped = df.groupby(["asin", "seller_name"]).size().reset_index(name="events")
        totals = df.groupby("asin").size().reset_index(name="total")
        merged = grouped.merge(totals, on="asin")
        merged["ownership_pct"] = (merged["events"] / merged["total"] * 100).round(2)
        return merged.sort_values("ownership_pct", ascending=False).to_dict(orient="records")

    # -----------------------------------------------------------------------
    # Alert rule evaluation (called by scheduler / pipeline)
    # -----------------------------------------------------------------------

    def evaluate_alert_rules(self) -> list[dict]:
        """
        Check every active alert rule against the latest price data.
        Returns a list of newly fired alert payloads.
        """
        rules = self.repo.list_alert_rules(active_only=True)
        fired: list[dict] = []

        for rule in rules:
            asin = rule["asin"]
            cond = rule["condition"]
            cond_type = cond.get("type")
            seller_id = rule.get("seller_id")

            triggered = False
            msg = ""
            old_val: float | None = None
            new_val: float | None = None

            if cond_type == "buybox_change":
                buy_box_history = self.repo.get_buy_box_history(asin)
                if len(buy_box_history) < 2:
                    continue

                latest_buy_box = buy_box_history[-1]
                prev_buy_box = buy_box_history[-2]
                latest_sid = latest_buy_box.get("seller_id")
                prev_sid = prev_buy_box.get("seller_id")
                target_sid = cond.get("seller_id")

                if latest_sid != prev_sid and (not target_sid or target_sid in {latest_sid, prev_sid}):
                    triggered = True
                    old_val = prev_buy_box.get("price")
                    new_val = latest_buy_box.get("price")
                    msg = (
                        f"Buy Box changed for {asin}: "
                        f"{prev_buy_box.get('seller_name')} -> {latest_buy_box.get('seller_name')}"
                    )
            else:
                latest: dict[str, Any] | None = None
                prev: dict[str, Any] | None = None

                if seller_id:
                    listing_history = self._listing_history(asin)
                    listing_history = listing_history[listing_history["seller_id"] == seller_id]
                    if len(listing_history) >= 2:
                        rows = listing_history.sort_values("timestamp").to_dict(orient="records")
                        prev = rows[-2]
                        latest = rows[-1]

                if latest is None or prev is None:
                    history = self.repo.get_price_history(asin, seller_id=seller_id)
                    if len(history) < 2:
                        continue
                    latest = history[-1]
                    prev = history[-2]

                old_val = prev["price"]
                new_val = latest["price"]

                if cond_type == "price_drop":
                    threshold = float(cond.get("threshold_pct", 5))
                    if old_val and new_val < old_val:
                        drop_pct = (old_val - new_val) / old_val * 100
                        if drop_pct >= threshold:
                            triggered = True
                            seller_label = latest.get("seller_name") or seller_id or "market"
                            msg = (
                                f"{seller_label} dropped {asin} by {drop_pct:.1f}% "
                                f"(Rs {old_val} -> Rs {new_val})"
                            )

                elif cond_type == "price_above":
                    threshold = float(cond.get("value", 0))
                    if new_val and new_val > threshold:
                        triggered = True
                        msg = f"Price Rs {new_val} exceeded threshold Rs {threshold} for {asin}"

                elif cond_type == "price_below":
                    threshold = float(cond.get("value", 0))
                    if new_val and new_val < threshold:
                        triggered = True
                        msg = f"Price Rs {new_val} fell below threshold Rs {threshold} for {asin}"

                elif cond_type == "oos":
                    consecutive = int(cond.get("consecutive_checks", 3))
                    recent = history[-consecutive:]
                    if len(recent) == consecutive and all(
                        str(row.get("availability") or "").lower() in ("out of stock", "unavailable")
                        for row in recent
                    ):
                        triggered = True
                        msg = f"Product {asin} has been out of stock for {consecutive} consecutive checks"

            if triggered and not self.repo.has_recent_alert(
                cond_type,
                asin,
                seller_id=seller_id,
                cooldown_minutes=settings.alert_cooldown_minutes,
            ):
                fired.append(
                    {
                        "rule_id": rule["id"],
                        "asin": asin,
                        "seller_id": seller_id,
                        "condition": cond,
                        "message": msg,
                        "severity": rule["severity"],
                        "old_value": old_val,
                        "new_value": new_val,
                    }
                )

        return fired
