"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Activity, MapPin, RefreshCw, Repeat, TrendingUp } from "lucide-react";
import Card from "@/components/Card";
import DataTable from "@/components/DataTable";
import StatCard from "@/components/StatCard";
import { api, BuyBoxLocationIntelligence, Product } from "@/lib/api";

const TARGET_LOCATIONS = ["600001", "110001", "400001"];
const LOCATION_LABELS: Record<string, string> = {
  "600001": "Chennai",
  "110001": "Delhi",
  "400001": "Mumbai",
  "560001": "Bangalore",
};
const LOCATION_COLORS: Record<string, string> = {
  "600001": "#3b82f6",
  "110001": "#8b5cf6",
  "400001": "#10b981",
  "560001": "#f59e0b",
};
const THRESHOLDS = [5, 8, 10, 15];

function fmtCurrency(value: number | null | undefined) {
  if (value == null) return "N/A";
  return `Rs ${value.toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

function fmtPct(value: number | null | undefined) {
  if (value == null) return "N/A";
  return `${value.toFixed(2)}%`;
}

function fmtTime(value: string | null | undefined) {
  if (!value) return "N/A";
  return new Date(value).toLocaleString("en-IN");
}

function Loader() {
  return (
    <div style={{ display: "flex", justifyContent: "center", padding: 60 }}>
      <div
        className="animate-spin"
        style={{
          width: 28,
          height: 28,
          borderRadius: "50%",
          border: "3px solid var(--border)",
          borderTopColor: "#3b82f6",
        }}
      />
    </div>
  );
}

type TimelineRow = { captured_at: string; [key: string]: string | number | null };

export default function BuyBoxClient() {
  const [products, setProducts] = useState<Product[]>([]);
  const [selectedAsin, setSelectedAsin] = useState("");
  const [thresholdPct, setThresholdPct] = useState(8);
  const [intel, setIntel] = useState<BuyBoxLocationIntelligence | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.products()
      .then((rows) => {
        setProducts(rows);
        if (rows.length > 0) {
          setSelectedAsin(rows[0].asin);
        }
        setLoading(false);
      })
      .catch(() => {
        setError("Could not load tracked products.");
        setLoading(false);
      });
  }, []);

  useEffect(() => {
    if (!selectedAsin) return;

    let cancelled = false;

    const load = async (background = false) => {
      if (background) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }

      try {
        const next = await api.buyBoxLocationIntelligence(selectedAsin, {
          locations: TARGET_LOCATIONS,
          significantChangePct: thresholdPct,
        });
        if (!cancelled) {
          setIntel(next);
          setError(null);
        }
      } catch {
        if (!cancelled) {
          setError("Could not load multi-location Buy Box data.");
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
          setRefreshing(false);
        }
      }
    };

    void load(false);
    const timer = window.setInterval(() => void load(true), 30000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [selectedAsin, thresholdPct]);

  const timelineData = useMemo<TimelineRow[]>(() => {
    if (!intel) return [];

    const grouped: Record<string, TimelineRow> = {};
    for (const row of intel.timeline) {
      if (!grouped[row.captured_at]) {
        grouped[row.captured_at] = { captured_at: row.captured_at };
      }
      if (row.location) {
        grouped[row.captured_at][row.location] = row.price;
      }
    }

    return Object.values(grouped).sort((a, b) =>
      String(a.captured_at).localeCompare(String(b.captured_at)),
    );
  }, [intel]);

  const switchChartData = useMemo(
    () =>
      intel?.location_metrics.map((row) => ({
        location: row.city ?? LOCATION_LABELS[row.location ?? ""] ?? row.location ?? "Unknown",
        locationCode: row.location,
        switches: row.switch_count,
        significant: row.significant_price_changes,
      })) ?? [],
    [intel],
  );

  const currentLocationCards = useMemo(() => {
    if (!intel) return [];
    return TARGET_LOCATIONS.map((location) => {
      return (
        intel.current_by_location.find((row) => row.location === location) ?? {
          location,
          city: LOCATION_LABELS[location] ?? location,
          seller_id: null,
          seller_name: null,
          price: null,
          captured_at: null,
          gap_to_lowest_price: null,
          is_lowest_price_location: false,
          seller_switched: false,
          previous_seller_name: null,
          previous_price: null,
          latest_price_change_pct: null,
          matches_cross_location_consensus: false,
        }
      );
    });
  }, [intel]);

  if (loading && !intel) return <Loader />;

  if (!selectedAsin && !loading) {
    return <p style={{ color: "var(--text-muted)" }}>No tracked ASINs found yet.</p>;
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }} className="animate-fade-in">
      <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "center" }}>
        <select
          value={selectedAsin}
          onChange={(event) => setSelectedAsin(event.target.value)}
          style={{
            padding: "9px 14px",
            background: "var(--bg-card)",
            border: "1px solid var(--border)",
            borderRadius: 10,
            color: "var(--text-primary)",
            fontSize: 13,
            minWidth: 280,
            outline: "none",
          }}
        >
          {products.map((product) => (
            <option key={product.asin} value={product.asin}>
              {product.asin} - {product.title}
            </option>
          ))}
        </select>

        <select
          value={thresholdPct}
          onChange={(event) => setThresholdPct(Number(event.target.value))}
          style={{
            padding: "9px 14px",
            background: "var(--bg-card)",
            border: "1px solid var(--border)",
            borderRadius: 10,
            color: "var(--text-primary)",
            fontSize: 13,
            outline: "none",
          }}
        >
          {THRESHOLDS.map((value) => (
            <option key={value} value={value}>
              Significant move {value}%+
            </option>
          ))}
        </select>

        <div
          style={{
            marginLeft: "auto",
            padding: "8px 12px",
            borderRadius: 999,
            background: refreshing ? "rgba(16,185,129,0.10)" : "rgba(59,130,246,0.10)",
            border: `1px solid ${refreshing ? "rgba(16,185,129,0.25)" : "rgba(59,130,246,0.25)"}`,
            fontSize: 12,
            color: refreshing ? "#10b981" : "#3b82f6",
            fontWeight: 600,
          }}
        >
          {refreshing ? "Refreshing live locations..." : "Auto-refresh every 30s"}
        </div>
      </div>

      {error && (
        <div
          style={{
            padding: "12px 16px",
            borderRadius: 10,
            background: "rgba(239,68,68,0.08)",
            border: "1px solid rgba(239,68,68,0.25)",
            color: "#ef4444",
            fontSize: 13,
          }}
        >
          {error}
        </div>
      )}

      {intel && (
        <>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(220px,1fr))", gap: 16 }}>
            <StatCard
              label="Locations Compared"
              value={intel.summary.location_count}
              sub="Chennai, Delhi, Mumbai"
              icon={<MapPin size={20} color="#3b82f6" />}
              accent="blue"
            />
            <StatCard
              label="Current Price Spread"
              value={fmtCurrency(intel.summary.current_price_spread)}
              sub="Highest minus lowest live Buy Box price"
              icon={<TrendingUp size={20} color="#8b5cf6" />}
              accent="purple"
            />
            <StatCard
              label="Seller Alignment"
              value={
                intel.summary.same_seller_across_locations
                  ? "Aligned"
                  : `${intel.summary.distinct_current_sellers} sellers`
              }
              sub="Do all locations show the same Buy Box winner?"
              icon={<RefreshCw size={20} color="#10b981" />}
              accent="green"
            />
            <StatCard
              label="Seller Switches"
              value={intel.summary.total_switch_events}
              sub="Historical Buy Box winner changes"
              icon={<Repeat size={20} color="#ef4444" />}
              accent="red"
            />
            <StatCard
              label="Price Move Events"
              value={intel.summary.total_price_change_events}
              sub={`Tracking movements >= ${intel.significant_change_pct}%`}
              icon={<Activity size={20} color="#f59e0b" />}
              accent="amber"
            />
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(260px,1fr))", gap: 16 }}>
            {currentLocationCards.map((row) => {
              const label = row.city ?? LOCATION_LABELS[row.location ?? ""] ?? row.location ?? "Unknown";
              const accent = LOCATION_COLORS[row.location ?? ""] ?? "#3b82f6";
              return (
                <div
                  key={row.location ?? label}
                  style={{
                    background: "var(--bg-card)",
                    border: `1px solid ${accent}33`,
                    borderRadius: 14,
                    padding: "18px 20px",
                    borderTop: `3px solid ${accent}`,
                  }}
                >
                  <p
                    style={{
                      fontSize: 11,
                      color: "var(--text-muted)",
                      textTransform: "uppercase",
                      letterSpacing: "0.06em",
                      fontWeight: 700,
                    }}
                  >
                    {label}
                  </p>
                  <p style={{ fontSize: 18, fontWeight: 700, color: "var(--text-primary)", marginTop: 8 }}>
                    {row.seller_name ?? "Awaiting scrape"}
                  </p>
                  <p style={{ fontSize: 26, fontWeight: 700, color: accent, marginTop: 6 }}>
                    {fmtCurrency(row.price)}
                  </p>
                  <p style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 8 }}>
                    Captured {fmtTime(row.captured_at)}
                  </p>
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 12 }}>
                    <span
                      style={{
                        fontSize: 11,
                        fontWeight: 700,
                        color: row.is_lowest_price_location ? "#10b981" : "var(--text-muted)",
                        background: row.is_lowest_price_location
                          ? "rgba(16,185,129,0.14)"
                          : "var(--bg-surface)",
                        padding: "3px 8px",
                        borderRadius: 999,
                      }}
                    >
                      {row.is_lowest_price_location
                        ? "Lowest live price"
                        : `+${fmtCurrency(row.gap_to_lowest_price)}`}
                    </span>
                    <span
                      style={{
                        fontSize: 11,
                        fontWeight: 700,
                        color: row.seller_switched ? "#ef4444" : "#3b82f6",
                        background: row.seller_switched
                          ? "rgba(239,68,68,0.14)"
                          : "rgba(59,130,246,0.12)",
                        padding: "3px 8px",
                        borderRadius: 999,
                      }}
                    >
                      {row.seller_switched ? "Seller switched" : "Seller stable"}
                    </span>
                  </div>
                  <p style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 10 }}>
                    Previous seller:{" "}
                    <strong style={{ color: "var(--text-primary)" }}>
                      {row.previous_seller_name ?? "No prior event"}
                    </strong>
                  </p>
                  <p style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>
                    Latest price move:{" "}
                    <strong
                      style={{
                        color:
                          row.latest_price_change_pct == null
                            ? "var(--text-primary)"
                            : row.latest_price_change_pct < 0
                              ? "#10b981"
                              : row.latest_price_change_pct > 0
                                ? "#ef4444"
                                : "var(--text-primary)",
                      }}
                    >
                      {fmtPct(row.latest_price_change_pct)}
                    </strong>
                  </p>
                </div>
              );
            })}
          </div>

          <Card
            title="Buy Box Price Timeline by Location"
            subtitle="Track price fluctuations over time for Chennai, Delhi, and Mumbai"
          >
            {timelineData.length === 0 ? (
              <p style={{ color: "var(--text-muted)", padding: 20 }}>No Buy Box history for this ASIN yet.</p>
            ) : (
              <ResponsiveContainer width="100%" height={340}>
                <LineChart data={timelineData} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border-muted)" />
                  <XAxis
                    dataKey="captured_at"
                    tick={{ fill: "var(--text-muted)", fontSize: 10 }}
                    tickFormatter={(value) =>
                      new Date(String(value)).toLocaleDateString("en-IN", { month: "short", day: "numeric" })
                    }
                  />
                  <YAxis
                    tick={{ fill: "var(--text-muted)", fontSize: 11 }}
                    tickFormatter={(value) => `Rs ${value}`}
                  />
                  <Tooltip
                    contentStyle={{
                      background: "var(--bg-card)",
                      border: "1px solid var(--border)",
                      borderRadius: 10,
                      fontSize: 12,
                    }}
                    labelFormatter={(value) => fmtTime(String(value))}
                    formatter={(value, name) => [fmtCurrency(value as number), LOCATION_LABELS[String(name)] ?? String(name)]}
                  />
                  <Legend formatter={(value) => LOCATION_LABELS[String(value)] ?? String(value)} />
                  {TARGET_LOCATIONS.map((location) => (
                    <Line
                      key={location}
                      type="monotone"
                      dataKey={location}
                      stroke={LOCATION_COLORS[location]}
                      strokeWidth={2}
                      dot={false}
                      activeDot={{ r: 4 }}
                      connectNulls
                    />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            )}
          </Card>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(320px,1fr))", gap: 20 }}>
            <Card title="Seller Switches by Location" subtitle="How often the Buy Box owner changed">
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={switchChartData} margin={{ top: 4, right: 10, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border-muted)" vertical={false} />
                  <XAxis dataKey="location" tick={{ fill: "var(--text-muted)", fontSize: 11 }} />
                  <YAxis tick={{ fill: "var(--text-muted)", fontSize: 11 }} />
                  <Tooltip
                    contentStyle={{
                      background: "var(--bg-card)",
                      border: "1px solid var(--border)",
                      borderRadius: 8,
                      fontSize: 12,
                    }}
                  />
                  <Bar dataKey="switches" radius={[4, 4, 0, 0]}>
                    {switchChartData.map((row) => (
                      <Cell
                        key={String(row.locationCode)}
                        fill={LOCATION_COLORS[String(row.locationCode ?? "")] ?? "#3b82f6"}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </Card>

            <Card title="Significant Price Moves by Location" subtitle="Large Buy Box price changes for each city">
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={switchChartData} margin={{ top: 4, right: 10, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border-muted)" vertical={false} />
                  <XAxis dataKey="location" tick={{ fill: "var(--text-muted)", fontSize: 11 }} />
                  <YAxis tick={{ fill: "var(--text-muted)", fontSize: 11 }} />
                  <Tooltip
                    contentStyle={{
                      background: "var(--bg-card)",
                      border: "1px solid var(--border)",
                      borderRadius: 8,
                      fontSize: 12,
                    }}
                    formatter={(value) => [value, `Moves >= ${intel.significant_change_pct}%`]}
                  />
                  <Bar dataKey="significant" radius={[4, 4, 0, 0]}>
                    {switchChartData.map((row) => (
                      <Cell
                        key={String(row.locationCode)}
                        fill={LOCATION_COLORS[String(row.locationCode ?? "")] ?? "#10b981"}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </Card>
          </div>

          <Card title="Location Summary" subtitle="Current winner, price range, switches, and latest movement per city">
            <DataTable
              columns={[
                {
                  key: "city",
                  header: "Location",
                  render: (row) => (
                    <strong style={{ color: LOCATION_COLORS[String(row.location ?? "")] ?? "var(--text-primary)" }}>
                      {String(row.city ?? LOCATION_LABELS[String(row.location ?? "")] ?? row.location ?? "Unknown")}
                    </strong>
                  ),
                },
                { key: "current_seller_name", header: "Current Seller" },
                { key: "current_price", header: "Current Price", render: (row) => fmtCurrency(row.current_price as number | null) },
                { key: "switch_count", header: "Switches" },
                { key: "price_change_events", header: "Price Moves" },
                {
                  key: "range",
                  header: "Range",
                  render: (row) =>
                    `${fmtCurrency(row.min_price as number | null)} - ${fmtCurrency(row.max_price as number | null)}`,
                },
                {
                  key: "latest_price_change_pct",
                  header: "Last Move",
                  render: (row) => fmtPct(row.latest_price_change_pct as number | null),
                },
              ]}
              data={intel.location_metrics}
              maxHeight={280}
              emptyText="No location summary available"
            />
          </Card>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(320px,1fr))", gap: 20 }}>
            <Card title="Recent Seller Switches" subtitle="Detected Buy Box ownership changes across locations">
              <DataTable
                columns={[
                  {
                    key: "city",
                    header: "Location",
                    render: (row) => String(row.city ?? LOCATION_LABELS[String(row.location ?? "")] ?? row.location ?? "Unknown"),
                  },
                  { key: "previous_seller_name", header: "Previous Seller" },
                  { key: "new_seller_name", header: "New Seller" },
                  { key: "new_price", header: "New Price", render: (row) => fmtCurrency(row.new_price as number | null) },
                  { key: "captured_at", header: "When", render: (row) => fmtTime(row.captured_at as string) },
                ]}
                data={intel.recent_seller_switches}
                maxHeight={320}
                emptyText="No seller switches detected yet"
              />
            </Card>

            <Card title="Recent Price Fluctuations" subtitle="Buy Box price movements detected over time">
              <DataTable
                columns={[
                  {
                    key: "city",
                    header: "Location",
                    render: (row) => String(row.city ?? LOCATION_LABELS[String(row.location ?? "")] ?? row.location ?? "Unknown"),
                  },
                  { key: "seller_name", header: "Seller" },
                  {
                    key: "change_pct",
                    header: "Change",
                    render: (row) => {
                      const changePct = row.change_pct as number | null;
                      return (
                        <span
                          style={{
                            color: changePct == null ? "var(--text-primary)" : changePct < 0 ? "#10b981" : "#ef4444",
                            fontWeight: 700,
                          }}
                        >
                          {fmtPct(changePct)}
                        </span>
                      );
                    },
                  },
                  {
                    key: "new_price",
                    header: "New Price",
                    render: (row) => fmtCurrency(row.new_price as number | null),
                  },
                  {
                    key: "significant",
                    header: "Flag",
                    render: (row) =>
                      row.significant ? (
                        <span style={{ color: "#ef4444", fontWeight: 700 }}>Significant</span>
                      ) : (
                        <span style={{ color: "var(--text-muted)" }}>Normal</span>
                      ),
                  },
                  { key: "captured_at", header: "When", render: (row) => fmtTime(row.captured_at as string) },
                ]}
                data={intel.recent_price_fluctuations}
                maxHeight={320}
                emptyText="No Buy Box price fluctuations detected yet"
              />
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
