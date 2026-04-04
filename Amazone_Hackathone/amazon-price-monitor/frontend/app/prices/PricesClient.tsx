"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  BarChart,
  Bar,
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
import { AlertTriangle, Bell, TrendingDown, TrendingUp, Users } from "lucide-react";
import Card from "@/components/Card";
import DataTable from "@/components/DataTable";
import StatCard from "@/components/StatCard";
import { api, CompetitorIntelligence, Product } from "@/lib/api";

const COLORS = ["#3b82f6", "#8b5cf6", "#06b6d4", "#10b981", "#f59e0b", "#ef4444"];
const LOCATION_LABELS: Record<string, string> = {
  "600001": "Chennai",
  "400001": "Mumbai",
  "560001": "Bangalore",
  "110001": "Delhi",
};
const DROP_THRESHOLDS = [5, 8, 10, 15];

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

function fmtTimestamp(value: string | null | undefined) {
  if (!value) return "N/A";
  return new Date(value).toLocaleString("en-IN");
}

function changeLabel(value: number | null | undefined) {
  if (value == null) return "No prior move";
  if (value === 0) return "No change";
  return `${value < 0 ? "Down" : "Up"} ${Math.abs(value).toFixed(2)}%`;
}

function severityColor(severity: string | null | undefined) {
  if (severity === "critical") return "#ef4444";
  if (severity === "warning") return "#f59e0b";
  return "#3b82f6";
}

function strategyColor(strategy: string) {
  if (strategy === "aggressive") return "#ef4444";
  if (strategy === "tactical") return "#f59e0b";
  return "#3b82f6";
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

type TrendChartRow = { date: string; [sellerName: string]: string | number };

export default function PricesClient() {
  const [products, setProducts] = useState<Product[]>([]);
  const [selectedAsin, setSelectedAsin] = useState("");
  const [selectedLocation, setSelectedLocation] = useState("");
  const [dropThreshold, setDropThreshold] = useState(8);
  const [intelligence, setIntelligence] = useState<CompetitorIntelligence | null>(null);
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

    const loadIntelligence = async (background = false) => {
      if (background) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }

      try {
        const next = await api.competitorIntelligence(selectedAsin, {
          location: selectedLocation || undefined,
          significantDropPct: dropThreshold,
        });
        if (!cancelled) {
          setIntelligence(next);
          setError(null);
        }
      } catch {
        if (!cancelled) {
          setError("Could not load competitor intelligence data.");
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
          setRefreshing(false);
        }
      }
    };

    void loadIntelligence(false);
    const timer = window.setInterval(() => void loadIntelligence(true), 30000);

    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [selectedAsin, selectedLocation, dropThreshold]);

  const chartData = useMemo<TrendChartRow[]>(() => {
    if (!intelligence) return [];

    const grouped: Record<string, TrendChartRow> = {};
    for (const row of intelligence.historical_trends) {
      if (!grouped[row.date]) {
        grouped[row.date] = { date: row.date };
      }
      grouped[row.date][row.seller_name] = row.price;
    }

    return Object.values(grouped).sort((a, b) => String(a.date).localeCompare(String(b.date)));
  }, [intelligence]);

  const sellerSeries = useMemo(() => {
    if (!intelligence) return [];
    return Array.from(new Set(intelligence.historical_trends.map((row) => row.seller_name)));
  }, [intelligence]);

  const leaderChartData = useMemo(
    () =>
      intelligence?.price_leaders.slice(0, 6).map((row) => ({
        seller_name: row.seller_name,
        leader_share_pct: row.leader_share_pct,
      })) ?? [],
    [intelligence],
  );

  const changeChartData = useMemo(
    () =>
      intelligence?.frequent_price_changers.slice(0, 6).map((row) => ({
        seller_name: row.seller_name,
        changes: row.changes,
      })) ?? [],
    [intelligence],
  );

  if (loading && !intelligence) return <Loader />;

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
            minWidth: 300,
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
          value={selectedLocation}
          onChange={(event) => setSelectedLocation(event.target.value)}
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
          <option value="">All locations</option>
          {Object.entries(LOCATION_LABELS).map(([code, city]) => (
            <option key={code} value={code}>
              {city} ({code})
            </option>
          ))}
        </select>

        <select
          value={dropThreshold}
          onChange={(event) => setDropThreshold(Number(event.target.value))}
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
          {DROP_THRESHOLDS.map((value) => (
            <option key={value} value={value}>
              Alert on drops of {value}%+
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
          {refreshing ? "Refreshing live data..." : "Auto-refresh every 30s"}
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

      {intelligence && (
        <>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(220px,1fr))", gap: 16 }}>
            <StatCard
              label="Current Price Leader"
              value={intelligence.summary.current_leader?.seller_name ?? "N/A"}
              sub={
                intelligence.summary.current_leader
                  ? fmtCurrency(intelligence.summary.current_leader.price)
                  : "Waiting for offer data"
              }
              icon={<TrendingDown size={20} color="#10b981" />}
              accent="green"
            />
            <StatCard
              label="Competitors Live"
              value={intelligence.summary.seller_count}
              sub={
                intelligence.location
                  ? `Scoped to ${LOCATION_LABELS[intelligence.location] ?? intelligence.location}`
                  : "All tracked locations"
              }
              icon={<Users size={20} color="#3b82f6" />}
              accent="blue"
            />
            <StatCard
              label="Current Market Spread"
              value={fmtCurrency(intelligence.summary.current_spread)}
              sub={`Average offer ${fmtCurrency(intelligence.summary.current_average_price)}`}
              icon={<TrendingUp size={20} color="#8b5cf6" />}
              accent="purple"
            />
            <StatCard
              label="Significant Drop Alerts"
              value={intelligence.significant_drop_alerts.length}
              sub={`Threshold ${intelligence.significant_drop_threshold_pct}% or more`}
              icon={<AlertTriangle size={20} color="#ef4444" />}
              accent="red"
            />
          </div>

          <div
            style={{
              display: "flex",
              gap: 12,
              flexWrap: "wrap",
              alignItems: "center",
              padding: "12px 16px",
              borderRadius: 12,
              background: "var(--bg-card)",
              border: "1px solid var(--border)",
            }}
          >
            <Bell size={16} color="#3b82f6" />
            <span style={{ fontSize: 13, color: "var(--text-secondary)" }}>
              Last refresh:{" "}
              <strong style={{ color: "var(--text-primary)" }}>{fmtTimestamp(intelligence.refreshed_at)}</strong>
            </span>
            {intelligence.current_undercutting && (
              <span style={{ fontSize: 13, color: "var(--text-secondary)" }}>
                Current undercut:{" "}
                <strong style={{ color: "#ef4444" }}>
                  {intelligence.current_undercutting.seller_name}
                </strong>{" "}
                is {fmtPct(intelligence.current_undercutting.undercut_pct)} below the next competitor
              </span>
            )}
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(320px,1fr))", gap: 20 }}>
            <Card
              title="Real-Time Competitor Price Comparison"
              subtitle="Latest offer per seller with leader gap, last move and alert status"
            >
              <DataTable
                columns={[
                  {
                    key: "seller_name",
                    header: "Seller",
                    render: (row) => (
                      <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
                        <span
                          style={{
                            color: row.is_price_leader ? "#10b981" : "var(--text-primary)",
                            fontWeight: 700,
                          }}
                        >
                          {String(row.seller_name)}
                        </span>
                        <span style={{ color: "var(--text-muted)", fontSize: 11 }}>
                          Rating {row.seller_rating ? Number(row.seller_rating).toFixed(1) : "N/A"} |{" "}
                          {row.is_fba ? "FBA" : "MFN"}
                        </span>
                      </div>
                    ),
                  },
                  {
                    key: "price",
                    header: "Current Price",
                    render: (row) => (
                      <span style={{ color: row.is_price_leader ? "#10b981" : "var(--text-primary)", fontWeight: 700 }}>
                        {fmtCurrency(row.price as number)}
                      </span>
                    ),
                  },
                  {
                    key: "gap_to_leader",
                    header: "Gap vs Leader",
                    render: (row) =>
                      row.is_price_leader ? (
                        <span style={{ color: "#10b981", fontWeight: 700 }}>Leader</span>
                      ) : (
                        <span style={{ color: "var(--text-secondary)" }}>
                          +{fmtCurrency(row.gap_to_leader as number)} ({fmtPct(row.gap_to_leader_pct as number)})
                        </span>
                      ),
                  },
                  {
                    key: "price_changes",
                    header: "Price Changes",
                    render: (row) => (
                      <span style={{ color: "#8b5cf6", fontWeight: 700 }}>
                        {String(row.price_changes)}
                      </span>
                    ),
                  },
                  {
                    key: "latest_change_pct",
                    header: "Last Move",
                    render: (row) => {
                      const latestChangePct = row.latest_change_pct as number | null;
                      return (
                        <span
                          style={{
                            color:
                              latestChangePct == null
                                ? "var(--text-muted)"
                                : latestChangePct < 0
                                  ? "#ef4444"
                                  : latestChangePct > 0
                                    ? "#10b981"
                                    : "var(--text-secondary)",
                            fontWeight: 600,
                          }}
                        >
                          {changeLabel(latestChangePct)}
                        </span>
                      );
                    },
                  },
                  {
                    key: "alert_severity",
                    header: "Alert",
                    render: (row) =>
                      row.significant_drop_detected ? (
                        <span
                          style={{
                            fontSize: 11,
                            fontWeight: 700,
                            textTransform: "uppercase",
                            color: severityColor(row.alert_severity as string | null),
                            background: `${severityColor(row.alert_severity as string | null)}22`,
                            padding: "3px 8px",
                            borderRadius: 999,
                          }}
                        >
                          {String(row.alert_severity ?? "info")}
                        </span>
                      ) : (
                        <span style={{ color: "var(--text-muted)" }}>Clear</span>
                      ),
                  },
                ]}
                data={intelligence.current_comparison}
                maxHeight={360}
                emptyText="No live competitor offers found"
              />
            </Card>

            <Card
              title="Significant Competitor Drop Alerts"
              subtitle="Latest price cuts above the configured threshold"
            >
              <DataTable
                columns={[
                  { key: "seller_name", header: "Seller" },
                  {
                    key: "drop_pct",
                    header: "Drop",
                    render: (row) => (
                      <span style={{ color: severityColor(row.severity as string), fontWeight: 700 }}>
                        {fmtPct(row.drop_pct as number)}
                      </span>
                    ),
                  },
                  {
                    key: "new_price",
                    header: "New Price",
                    render: (row) => fmtCurrency(row.new_price as number),
                  },
                  {
                    key: "previous_price",
                    header: "Previous",
                    render: (row) => fmtCurrency(row.previous_price as number),
                  },
                  {
                    key: "timestamp",
                    header: "When",
                    render: (row) => fmtTimestamp(row.timestamp as string),
                  },
                ]}
                data={intelligence.significant_drop_alerts}
                maxHeight={360}
                emptyText="No competitor drop alerts for the selected threshold"
              />
            </Card>
          </div>

          <Card
            title="Historical Price Trends"
            subtitle="Daily average price for each competing seller on the selected ASIN"
          >
            {chartData.length === 0 ? (
              <p style={{ color: "var(--text-muted)", padding: 20 }}>No historical trend data available.</p>
            ) : (
              <ResponsiveContainer width="100%" height={360}>
                <LineChart data={chartData} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border-muted)" />
                  <XAxis
                    dataKey="date"
                    tick={{ fill: "var(--text-muted)", fontSize: 10 }}
                    tickFormatter={(value) => String(value).slice(5)}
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
                    formatter={(value) => [fmtCurrency(value as number), "Price"]}
                  />
                  <Legend wrapperStyle={{ fontSize: 12, color: "var(--text-secondary)" }} />
                  {sellerSeries.map((sellerName, index) => (
                    <Line
                      key={sellerName}
                      type="monotone"
                      dataKey={sellerName}
                      stroke={COLORS[index % COLORS.length]}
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
            <Card title="Price Leaders" subtitle="Who most often holds the lowest market price">
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={leaderChartData} margin={{ top: 4, right: 10, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border-muted)" vertical={false} />
                  <XAxis
                    dataKey="seller_name"
                    tick={{ fill: "var(--text-muted)", fontSize: 10 }}
                    tickFormatter={(value) => String(value).split(" ")[0]}
                  />
                  <YAxis tick={{ fill: "var(--text-muted)", fontSize: 11 }} unit="%" />
                  <Tooltip
                    contentStyle={{
                      background: "var(--bg-card)",
                      border: "1px solid var(--border)",
                      borderRadius: 8,
                      fontSize: 12,
                    }}
                    formatter={(value) => [`${value}%`, "Leader Share"]}
                  />
                  <Bar dataKey="leader_share_pct" radius={[4, 4, 0, 0]}>
                    {leaderChartData.map((_, index) => (
                      <Cell key={index} fill={COLORS[index % COLORS.length]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </Card>

            <Card title="Frequent Price Changers" subtitle="Sellers repricing most aggressively over time">
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={changeChartData} margin={{ top: 4, right: 10, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border-muted)" vertical={false} />
                  <XAxis
                    dataKey="seller_name"
                    tick={{ fill: "var(--text-muted)", fontSize: 10 }}
                    tickFormatter={(value) => String(value).split(" ")[0]}
                  />
                  <YAxis tick={{ fill: "var(--text-muted)", fontSize: 11 }} />
                  <Tooltip
                    contentStyle={{
                      background: "var(--bg-card)",
                      border: "1px solid var(--border)",
                      borderRadius: 8,
                      fontSize: 12,
                    }}
                    formatter={(value) => [value, "Price Changes"]}
                  />
                  <Bar dataKey="changes" radius={[4, 4, 0, 0]}>
                    {changeChartData.map((_, index) => (
                      <Cell key={index} fill={COLORS[index % COLORS.length]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </Card>
          </div>

          <Card
            title="Undercutting Strategies"
            subtitle="Competitors winning price battles by staying below the next best offer"
          >
            <DataTable
              columns={[
                { key: "seller_name", header: "Seller" },
                {
                  key: "undercut_events",
                  header: "Battles Won",
                  render: (row) => (
                    <span style={{ color: "#ef4444", fontWeight: 700 }}>
                      {String(row.undercut_events)}
                    </span>
                  ),
                },
                {
                  key: "share_of_battles_pct",
                  header: "Share",
                  render: (row) => fmtPct(row.share_of_battles_pct as number),
                },
                {
                  key: "avg_undercut_pct",
                  header: "Avg Undercut",
                  render: (row) => fmtPct(row.avg_undercut_pct as number),
                },
                {
                  key: "max_undercut_pct",
                  header: "Max Undercut",
                  render: (row) => fmtPct(row.max_undercut_pct as number),
                },
                {
                  key: "dominant_strategy",
                  header: "Style",
                  render: (row) => (
                    <span
                      style={{
                        color: strategyColor(String(row.dominant_strategy)),
                        background: `${strategyColor(String(row.dominant_strategy))}22`,
                        padding: "3px 8px",
                        borderRadius: 999,
                        fontSize: 11,
                        fontWeight: 700,
                        textTransform: "uppercase",
                      }}
                    >
                      {String(row.dominant_strategy)}
                    </span>
                  ),
                },
              ]}
              data={intelligence.undercutting_strategies}
              maxHeight={320}
              emptyText="No undercutting patterns detected yet"
            />
          </Card>
        </>
      )}
    </div>
  );
}
