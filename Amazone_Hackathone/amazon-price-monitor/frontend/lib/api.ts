const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type JsonObject = Record<string, unknown>;

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`API ${path} -> ${res.status}`);
  return res.json() as Promise<T>;
}

function stringOrNull(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function numberOrNull(value: unknown): number | null {
  return typeof value === "number" ? value : null;
}

function labelOrFallback(value: unknown, fallback = "Unknown"): string {
  return typeof value === "string" && value.trim() ? value : fallback;
}

export interface Product {
  asin: string;
  title: string;
  brand: string | null;
  category: string | null;
  updated_at: string | null;
}

export interface ProductDetail extends Product {
  latest_price: number | null;
  buy_box_events: number;
}

export interface PricePoint {
  asin: string;
  seller_name: string | null;
  location: string | null;
  price: number | null;
  availability: string | null;
  captured_at: string;
}

export interface Seller {
  seller_id?: string;
  seller_name: string;
  rating: number | null;
  fulfillment_type: string | null;
}

export interface SellerRanking {
  seller_name: string;
  buy_box_win_rate_pct: number;
  market_share_pct: number;
}

export interface BuyBoxEvent {
  asin: string;
  seller_id?: string;
  seller_name: string | null;
  location: string | null;
  city?: string | null;
  price: number | null;
  captured_at: string;
}

export interface BuyBoxLocationSnapshot {
  location: string | null;
  city: string | null;
  seller_id: string | null;
  seller_name: string | null;
  price: number | null;
  captured_at: string;
  gap_to_lowest_price: number | null;
  is_lowest_price_location: boolean;
  seller_switched: boolean;
  previous_seller_name: string | null;
  previous_price: number | null;
  latest_price_change_pct: number | null;
  matches_cross_location_consensus: boolean;
}

export interface BuyBoxLocationMetric {
  location: string | null;
  city: string | null;
  current_seller_name: string | null;
  current_price: number | null;
  switch_count: number;
  price_change_events: number;
  significant_price_changes: number;
  min_price: number | null;
  max_price: number | null;
  avg_price: number | null;
  latest_price_change_pct: number | null;
  last_switch_at: string | null;
}

export interface BuyBoxSellerSwitch {
  location: string | null;
  city: string | null;
  previous_seller_name: string | null;
  new_seller_name: string | null;
  previous_price: number | null;
  new_price: number | null;
  captured_at: string;
}

export interface BuyBoxPriceFluctuation {
  location: string | null;
  city: string | null;
  seller_name: string | null;
  previous_price: number | null;
  new_price: number | null;
  change_pct: number | null;
  significant: boolean;
  captured_at: string;
}

export interface BuyBoxLocationIntelligence {
  asin: string;
  title: string | null;
  refreshed_at: string | null;
  significant_change_pct: number;
  summary: {
    location_count: number;
    distinct_current_sellers: number;
    same_seller_across_locations: boolean;
    current_price_spread: number | null;
    total_switch_events: number;
    total_price_change_events: number;
  };
  current_by_location: BuyBoxLocationSnapshot[];
  location_metrics: BuyBoxLocationMetric[];
  timeline: BuyBoxEvent[];
  recent_seller_switches: BuyBoxSellerSwitch[];
  recent_price_fluctuations: BuyBoxPriceFluctuation[];
}

export interface Offer {
  asin: string;
  title: string;
  seller_name: string;
  location: string | null;
  offer_price: number | null;
  is_buy_box: boolean;
  is_fba: boolean;
  availability: string | null;
  captured_at: string;
}

export interface Alert {
  alert_type: string;
  asin: string;
  seller_name: string | null;
  location: string | null;
  severity: string;
  message: string;
  created_at: string;
}

export interface AnalyticsSummary {
  price_points: number;
  products_tracked: number;
  average_market_price: number | null;
  min_price_seller: { seller_name: string; offer_price: number; asin: string } | null;
  frequent_price_changers: { seller_name: string; changes: number }[];
  buy_box_win_rate: { seller_name: string; win_rate_pct: number }[];
  undercutting_events: { asin: string; seller_name: string; price: number; undercut_pct: number }[];
  seller_market_share: { seller_name: string; market_share_pct: number }[];
}

export interface PriceTrend {
  asin: string;
  trends: { date: string; seller_name: string; price: number }[];
  overall_min: number | null;
  overall_max: number | null;
  overall_avg: number | null;
}

export interface BuyBoxOwnership {
  asin: string;
  seller_name: string;
  events: number;
  total: number;
  ownership_pct: number;
}

export interface CompetitorComparisonRow {
  seller_id: string;
  seller_name: string;
  price: number;
  mrp: number | null;
  seller_rating: number | null;
  is_buybox: boolean;
  is_fba: boolean;
  availability: string | null;
  gap_to_leader: number;
  gap_to_leader_pct: number;
  is_price_leader: boolean;
  price_changes: number;
  latest_change_pct: number | null;
  last_changed_at: string | null;
  significant_drop_detected: boolean;
  alert_severity: string | null;
  timestamp: string;
}

export interface PriceLeader {
  seller_id: string;
  seller_name: string;
  leader_events: number;
  leader_share_pct: number;
  avg_lead_margin_pct: number | null;
}

export interface FrequentPriceChanger {
  seller_id: string;
  seller_name: string;
  changes: number;
  drops: number;
  avg_change_pct: number | null;
  latest_change_pct: number | null;
  last_changed_at: string | null;
}

export interface UndercuttingStrategy {
  seller_id: string;
  seller_name: string;
  undercut_events: number;
  share_of_battles_pct: number;
  avg_undercut_pct: number;
  max_undercut_pct: number;
  latest_undercut_pct: number | null;
  dominant_strategy: string;
  last_event_at: string | null;
}

export interface SignificantDropAlert {
  seller_id: string;
  seller_name: string;
  previous_price: number;
  new_price: number;
  drop_pct: number;
  severity: string;
  message: string;
  timestamp: string;
}

export interface CompetitorIntelligence {
  asin: string;
  title: string | null;
  location: string | null;
  refreshed_at: string | null;
  significant_drop_threshold_pct: number;
  summary: {
    seller_count: number;
    current_average_price: number | null;
    current_spread: number | null;
    current_leader: {
      seller_id: string;
      seller_name: string;
      price: number;
    } | null;
  };
  current_comparison: CompetitorComparisonRow[];
  historical_trends: PriceTrend["trends"];
  price_leaders: PriceLeader[];
  frequent_price_changers: FrequentPriceChanger[];
  undercutting_strategies: UndercuttingStrategy[];
  significant_drop_alerts: SignificantDropAlert[];
  current_undercutting: {
    seller_id: string;
    seller_name: string;
    price: number;
    next_competitor_price: number;
    undercut_pct: number;
    strategy: string;
  } | null;
}

function normalizeOffer(raw: JsonObject): Offer {
  return {
    asin: String(raw.asin ?? ""),
    title: typeof raw.title === "string" ? raw.title : "",
    seller_name: String(raw.seller_name ?? raw.name ?? ""),
    location: stringOrNull(raw.location),
    offer_price: numberOrNull(raw.price),
    is_buy_box: Boolean(raw.is_buybox ?? raw.is_buy_box),
    is_fba: Boolean(raw.is_fba),
    availability: stringOrNull(raw.availability),
    captured_at: String(raw.timestamp ?? raw.captured_at ?? ""),
  };
}

export function normalizeAlert(raw: JsonObject): Alert {
  const condition =
    typeof raw.condition === "object" && raw.condition !== null
      ? (raw.condition as JsonObject)
      : {};

  return {
    alert_type: typeof condition.type === "string" ? condition.type : "alert",
    asin: String(raw.asin ?? ""),
    seller_name: stringOrNull(raw.seller_name) ?? stringOrNull(raw.seller_id),
    location: stringOrNull(raw.location),
    severity: typeof raw.severity === "string" ? raw.severity : "info",
    message: String(raw.message ?? ""),
    created_at: String(raw.triggered_at ?? raw.created_at ?? ""),
  };
}

function normalizeSummary(raw: JsonObject): AnalyticsSummary {
  const minPriceSeller =
    typeof raw.min_price_seller === "object" && raw.min_price_seller !== null
      ? (raw.min_price_seller as JsonObject)
      : null;

  return {
    price_points: typeof raw.price_points === "number" ? raw.price_points : 0,
    products_tracked: typeof raw.products_tracked === "number" ? raw.products_tracked : 0,
    average_market_price: numberOrNull(raw.average_market_price),
    min_price_seller: minPriceSeller
      ? {
          seller_name: String(minPriceSeller.seller_name ?? ""),
          offer_price:
            numberOrNull(minPriceSeller.offer_price) ?? numberOrNull(minPriceSeller.price) ?? 0,
          asin: String(minPriceSeller.asin ?? ""),
        }
      : null,
    frequent_price_changers: Array.isArray(raw.frequent_price_changers)
      ? (raw.frequent_price_changers as AnalyticsSummary["frequent_price_changers"])
      : [],
    buy_box_win_rate: Array.isArray(raw.buy_box_win_rate)
      ? (raw.buy_box_win_rate as AnalyticsSummary["buy_box_win_rate"])
      : [],
    undercutting_events: Array.isArray(raw.undercutting_events)
      ? (raw.undercutting_events as AnalyticsSummary["undercutting_events"])
      : [],
    seller_market_share: Array.isArray(raw.seller_market_share)
      ? (raw.seller_market_share as AnalyticsSummary["seller_market_share"])
      : [],
  };
}

export const api = {
  products: () => get<Product[]>("/products"),
  product: (asin: string) => get<ProductDetail>(`/product/${asin}`),
  priceHistory: async (asin: string, loc?: string) => {
    const rows = await get<JsonObject[]>(`/price-history/${asin}${loc ? `?location=${loc}` : ""}`);
    return rows.map((row) => ({
      asin: String(row.asin ?? ""),
      seller_name: stringOrNull(row.seller_name),
      location: stringOrNull(row.location),
      price: numberOrNull(row.price),
      availability: stringOrNull(row.availability),
      captured_at: String(row.timestamp ?? row.captured_at ?? ""),
    })) as PricePoint[];
  },
  sellers: async () => {
    const rows = await get<JsonObject[]>("/sellers");
    return rows.map((row) => ({
      seller_id: stringOrNull(row.seller_id) ?? stringOrNull(row.sellerId) ?? undefined,
      seller_name: labelOrFallback(row.name ?? row.seller_name ?? row.sellerName),
      rating: numberOrNull(row.rating),
      fulfillment_type: stringOrNull(row.fulfillment_type) ?? stringOrNull(row.fulfillmentType),
    })) as Seller[];
  },
  sellerRanking: async () => {
    const rows = await get<JsonObject[]>("/sellers/ranking");
    return rows.map((row) => ({
      seller_id: stringOrNull(row.seller_id) ?? stringOrNull(row.sellerId) ?? undefined,
      seller_name: labelOrFallback(row.seller_name ?? row.sellerName),
      buy_box_win_rate_pct:
        numberOrNull(row.buy_box_win_rate_pct) ?? numberOrNull(row.buyBoxWinRatePct) ?? 0,
      market_share_pct:
        numberOrNull(row.market_share_pct) ?? numberOrNull(row.marketSharePct) ?? 0,
    })) as SellerRanking[];
  },
  buyBoxHistory: (asin: string, location?: string) =>
    get<BuyBoxEvent[]>(`/buy-box-history/${asin}${location ? `?location=${location}` : ""}`),
  buyBoxCurrent: (options?: { asin?: string; locations?: string[] }) => {
    const params = new URLSearchParams();
    if (options?.asin) params.set("asin", options.asin);
    if (options?.locations?.length) params.set("locations", options.locations.join(","));
    const query = params.toString();
    return get<BuyBoxEvent[]>(`/buy-box/current${query ? `?${query}` : ""}`);
  },
  buyBoxLocationIntelligence: (
    asin: string,
    options?: { locations?: string[]; significantChangePct?: number },
  ) => {
    const params = new URLSearchParams();
    if (options?.locations?.length) params.set("locations", options.locations.join(","));
    if (typeof options?.significantChangePct === "number") {
      params.set("significant_change_pct", String(options.significantChangePct));
    }
    const query = params.toString();
    return get<BuyBoxLocationIntelligence>(
      `/analytics/buy-box-location-intelligence/${asin}${query ? `?${query}` : ""}`,
    );
  },
  offers: async (asin: string, loc?: string) => {
    const rows = await get<JsonObject[]>(`/listings/${asin}${loc ? `?location=${loc}` : ""}`);
    return rows.map(normalizeOffer);
  },
  marketSnapshot: async () => {
    const rows = await get<JsonObject[]>("/market/snapshot");
    return rows.map(normalizeOffer);
  },
  alerts: async (limit = 100) => {
    const rows = await get<JsonObject[]>(`/alerts?limit=${limit}`);
    return rows.map(normalizeAlert);
  },
  summary: async (asin?: string) => {
    const raw = await get<JsonObject>(`/analytics/summary${asin ? `?asin=${asin}` : ""}`);
    return normalizeSummary(raw);
  },
  priceTrends: (asin: string, loc?: string) =>
    get<PriceTrend>(`/analytics/price-trends/${asin}${loc ? `?location=${loc}` : ""}`),
  competitorIntelligence: (asin: string, options?: { location?: string; significantDropPct?: number }) => {
    const params = new URLSearchParams();
    if (options?.location) params.set("location", options.location);
    if (typeof options?.significantDropPct === "number") {
      params.set("significant_drop_pct", String(options.significantDropPct));
    }
    const query = params.toString();
    const suffix = query ? `?${query}` : "";
    return get<CompetitorIntelligence>(`/analytics/competitor-intelligence/${asin}${suffix}`);
  },
  undercutting: () => get<AnalyticsSummary["undercutting_events"]>("/analytics/undercutting"),
  buyBoxOwnership: () => get<BuyBoxOwnership[]>("/analytics/buy-box-ownership"),
  heatmap: (asin?: string) =>
    get<Record<string, number | string | null>[]>(`/analytics/heatmap${asin ? `?asin=${asin}` : ""}`),
  health: () => get<{ status: string }>("/health"),
};

export const WS_URL = `${BASE.replace(/^http/, "ws")}/ws/alerts`;
