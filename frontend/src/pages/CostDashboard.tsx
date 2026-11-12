import React, { useState, useEffect, useMemo } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "react-toastify";
import Navbar from "../components/Navbar/Navbar";
import { isAdmin } from "../utils/pii";
import "./CostDashboard.scss";

interface CostSummary {
  service: string;
  amount: number;
  unit: string;
  change: number;
}

interface CostTrendPoint {
  date: string;
  cost: number;
}

type RangeKey =
  | "last7"
  | "last30"
  | "thisMonth"
  | "thisQuarter"
  | "thisYear"
  | "lastMonth"
  | "lastQuarter"
  | "last3"
  | "last6"
  | "last12"
  | "custom";

interface RangeOption {
  key: RangeKey;
  group: "relative" | "calendar" | "custom";
  label: string;
  rangeLabel?: string;
  from?: string;
  to?: string;
}

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ||
  "https://algo-recruitment-backend.niceflower-8d4e931c.eastus.azurecontainerapps.io";
const IST_OFFSET_MS = 5.5 * 60 * 60 * 1000;
const MONTHS_SHORT = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const DONUT_COLORS = ["#f2c811", "#f6a623", "#ef6c00", "#d9480f", "#2563eb", "#7c3aed", "#0d9488", "#dc3545", "#0ea5e9", "#84cc16"];

const pad2 = (n: number) => String(n).padStart(2, "0");

const istNow = () => {
  const d = new Date(Date.now() + IST_OFFSET_MS);
  return { y: d.getUTCFullYear(), m: d.getUTCMonth(), day: d.getUTCDate() };
};

const istDaysAgo = (n: number) => {
  const d = new Date(Date.now() + IST_OFFSET_MS - n * 86400000);
  return { y: d.getUTCFullYear(), m: d.getUTCMonth(), day: d.getUTCDate() };
};

const ymd = (p: { y: number; m: number; day: number }) => `${p.y}-${pad2(p.m + 1)}-${pad2(p.day)}`;

const endOfMonthDay = (y: number, m: number) => new Date(Date.UTC(y, m + 1, 0)).getUTCDate();

const monthAdd = (p: { y: number; m: number }, delta: number) => {
  const total = p.y * 12 + p.m + delta;
  return { y: Math.floor(total / 12), m: ((total % 12) + 12) % 12 };
};

const fmtShort = (p: { m: number; day: number }) => `${MONTHS_SHORT[p.m]} ${p.day}`;
const fmtMonYear = (p: { y: number; m: number }) => `${MONTHS_SHORT[p.m]} ${p.y}`;

const buildRangeOptions = (): RangeOption[] => {
  const now = istNow();
  const today = ymd(now);

  const qStart = Math.floor(now.m / 3) * 3;

  const prevMonth = monthAdd(now, -1);
  const prevMonthEnd = ymd({ y: prevMonth.y, m: prevMonth.m, day: endOfMonthDay(prevMonth.y, prevMonth.m) });

  const lqStartM = monthAdd({ y: now.y, m: qStart }, -3);
  const lqEndM = monthAdd({ y: now.y, m: qStart }, -1);
  const lqEnd = ymd({ y: lqEndM.y, m: lqEndM.m, day: endOfMonthDay(lqEndM.y, lqEndM.m) });

  const m3Start = monthAdd(now, -3);
  const m6Start = monthAdd(now, -6);
  const m12Start = monthAdd(now, -12);

  return [
    { key: "last7", group: "relative", label: "Last 7 days", rangeLabel: `${fmtShort(istDaysAgo(6))}-${fmtShort(now)}`, from: ymd(istDaysAgo(6)), to: today },
    { key: "last30", group: "relative", label: "Last 30 days", rangeLabel: `${fmtShort(istDaysAgo(29))}-${fmtShort(now)}`, from: ymd(istDaysAgo(29)), to: today },
    { key: "thisMonth", group: "calendar", label: "This month", rangeLabel: fmtMonYear(now), from: ymd({ y: now.y, m: now.m, day: 1 }), to: today },
    { key: "thisQuarter", group: "calendar", label: "This quarter", rangeLabel: `${fmtMonYear({ y: now.y, m: qStart })}-${MONTHS_SHORT[(qStart + 2) % 12]} ${qStart + 2 <= 11 ? now.y : now.y}`, from: ymd({ y: now.y, m: qStart, day: 1 }), to: today },
    { key: "thisYear", group: "calendar", label: "This year", rangeLabel: `${now.y}`, from: `${now.y}-01-01`, to: today },
    { key: "lastMonth", group: "calendar", label: "Last month", rangeLabel: fmtMonYear(prevMonth), from: ymd({ y: prevMonth.y, m: prevMonth.m, day: 1 }), to: prevMonthEnd },
    { key: "lastQuarter", group: "calendar", label: "Last quarter", rangeLabel: `${fmtMonYear(lqStartM)}-${fmtMonYear(lqEndM)}`, from: ymd({ y: lqStartM.y, m: lqStartM.m, day: 1 }), to: lqEnd },
    { key: "last3", group: "calendar", label: "Last 3 months", rangeLabel: `${fmtMonYear(m3Start)}-${fmtMonYear(prevMonth)}`, from: ymd({ y: m3Start.y, m: m3Start.m, day: 1 }), to: prevMonthEnd },
    { key: "last6", group: "calendar", label: "Last 6 months", rangeLabel: `${fmtMonYear(m6Start)}-${fmtMonYear(prevMonth)}`, from: ymd({ y: m6Start.y, m: m6Start.m, day: 1 }), to: prevMonthEnd },
    { key: "last12", group: "calendar", label: "Last 12 months", rangeLabel: `${fmtMonYear(m12Start)}-${fmtMonYear(prevMonth)}`, from: ymd({ y: m12Start.y, m: m12Start.m, day: 1 }), to: prevMonthEnd },
    { key: "custom", group: "custom", label: "Custom date range" },
  ];
};

const CostDashboard: React.FC = () => {
  const navigate = useNavigate();
  const [costs, setCosts] = useState<CostSummary[]>([]);
  const [trends, setTrends] = useState<CostTrendPoint[]>([]);
  const [totalCost, setTotalCost] = useState<number>(0);
  const [currency, setCurrency] = useState<string>("USD");
  const [source, setSource] = useState<string>("");
  const [message, setMessage] = useState<string>("");
  const [selected, setSelected] = useState<RangeOption>(buildRangeOptions()[2]);
  const [customFrom, setCustomFrom] = useState<string>("");
  const [customTo, setCustomTo] = useState<string>("");
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const rangeOptions = useMemo(() => buildRangeOptions(), []);

  const fetchCosts = async (from: string, to: string) => {
    setLoading(true);
    try {
      const url = `${API_BASE_URL}/api/costs?timeframe=custom&from_date=${from}&to_date=${to}`;
      const res = await fetch(url, {
        method: "GET",
        headers: {
          Authorization: `Bearer ${localStorage.getItem("token")}`,
        },
      });

      if (res.status === 401) {
        localStorage.removeItem("token");
        toast.error("Session expired. Please login again.");
        navigate("/");
        return;
      }

      if (!res.ok) {
        const errData = await res.json();
        throw new Error(errData.detail || "Failed to fetch cost data");
      }

      const data = await res.json();
      setCosts(data.costs || []);
      setTrends(data.trends || []);
      setTotalCost(data.total || 0);
      setCurrency(data.currency || "USD");
      setSource(data.source || "");
      setMessage(data.message || "");
      setError(null);
    } catch (err: any) {
      setError(err.message || "Failed to load cost data");
      toast.error(err.message || "Failed to load cost data");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!isAdmin()) {
      toast.error("Access denied. Admin required.");
      navigate("/dashboard");
      return;
    }
    const opts = buildRangeOptions();
    const thisMonth = opts.find((o) => o.key === "thisMonth");
    if (thisMonth && thisMonth.from && thisMonth.to) {
      fetchCosts(thisMonth.from, thisMonth.to);
    }
  }, []);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      const target = e.target as HTMLElement;
      if (!target.closest(".range-select")) {
        setDropdownOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const applyOption = (opt: RangeOption) => {
    if (opt.key === "custom") {
      setSelected(opt);
      return;
    }
    if (!opt.from || !opt.to) return;
    setSelected(opt);
    setDropdownOpen(false);
    fetchCosts(opt.from, opt.to);
  };

  const applyCustom = () => {
    if (!customFrom || !customTo) {
      toast.error("Please select both from and to dates");
      return;
    }
    const opt: RangeOption = {
      key: "custom",
      group: "custom",
      label: "Custom date range",
      rangeLabel: `${customFrom} to ${customTo}`,
      from: customFrom,
      to: customTo,
    };
    setSelected(opt);
    setDropdownOpen(false);
    fetchCosts(customFrom, customTo);
  };

  const currencySymbol = currency === "USD" ? "$" : `${currency} `;
  const fmtMoney = (v: number) => `${currencySymbol}${v.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;

  const trendGeometry = useMemo(() => {
    if (trends.length === 0) return null;
    const W = 800;
    const H = 220;
    const padL = 56;
    const padR = 16;
    const padT = 14;
    const padB = 30;
    const maxCost = Math.max(...trends.map((p) => p.cost), 0.01);
    const innerW = W - padL - padR;
    const innerH = H - padT - padB;
    const pts = trends.map((p, i) => ({
      x: padL + (trends.length === 1 ? innerW / 2 : (i / (trends.length - 1)) * innerW),
      y: padT + innerH - (p.cost / maxCost) * innerH,
      ...p,
    }));
    const line = pts.map((p) => `${p.x.toFixed(2)},${p.y.toFixed(2)}`).join(" ");
    const area = `${padL},${(padT + innerH).toFixed(2)} ${line} ${W - padR},${(padT + innerH).toFixed(2)}`;
    const yTicks = [0, maxCost / 2, maxCost].map((v, i) => ({
      value: v,
      y: padT + innerH - (v / maxCost) * innerH,
      label: i === 0 ? "₹0" : `₹${v >= 1000 ? `${(v / 1000).toFixed(1)}K` : Math.round(v)}`,
    }));
    const xTickIdx = trends.length <= 8
      ? trends.map((_, i) => i)
      : [0, Math.floor((trends.length - 1) / 3), Math.floor((2 * (trends.length - 1)) / 3), trends.length - 1];
    const xTicks = xTickIdx.map((i) => ({ x: pts[i].x, label: formatDateLabel(trends[i].date) }));
    return { pts, line, area, yTicks, xTicks, W, H, padT, innerH };
  }, [trends]);

  function formatDateLabel(iso: string): string {
    const d = new Date(iso);
    if (isNaN(d.getTime())) return iso;
    return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
  }

  const donutSegments = useMemo(() => {
    const positive = costs.filter((c) => c.amount > 0);
    if (positive.length === 0) return [];
    const total = positive.reduce((s, c) => s + c.amount, 0);
    const R = 40;
    const C = 2 * Math.PI * R;
    let acc = 0;
    return positive.map((c, i) => {
      const frac = c.amount / total;
      const dash = frac * C;
      const seg = {
        service: c.service,
        amount: c.amount,
        color: DONUT_COLORS[i % DONUT_COLORS.length],
        dasharray: `${dash} ${C - dash}`,
        dashoffset: -acc,
        pct: frac * 100,
      };
      acc += dash;
      return seg;
    });
  }, [costs]);

  if (loading && costs.length === 0 && !error) {
    return (
      <div className="dashboard">
        <Navbar />
        <div className="cost-loading-container">
          <div className="cost-spinner" />
          <p>Loading cost dashboard...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="dashboard">
      <Navbar />
      <main className="cost-dashboard-container">
        {source === "estimate" && message && (
          <div className="cost-note">{message}</div>
        )}

        <section className="cost-toolbar">
          <div className="scope-chip" title="Azure resource group scope">
            <span className="scope-label">Scope :</span>
            <span className="scope-value">AI-based_Recruiting_Assistant</span>
          </div>

          <button
            className="livecost-link-btn"
            title="Live Foundry / Azure OpenAI spend for the last hour (updates every 30s)"
            onClick={() => navigate("/live-cost")}
          >
            <span className="live-dot" />
            LIVE COST (1H)
          </button>

          <div className="range-select">
            <button className={`range-btn ${dropdownOpen ? "open" : ""}`} onClick={() => setDropdownOpen(!dropdownOpen)}>
              {selected.rangeLabel || selected.label}
              <span className="range-caret">▾</span>
            </button>

            {dropdownOpen && (
              <div className="range-dropdown">
                <div className="range-group-title">Relative dates</div>
                {rangeOptions.filter((o) => o.group === "relative").map((o) => (
                  <button
                    key={o.key}
                    className={`range-option ${selected.key === o.key ? "selected" : ""}`}
                    onClick={() => applyOption(o)}
                  >
                    <span>{o.label}</span>
                    <span className="range-hint">{o.rangeLabel}</span>
                  </button>
                ))}

                <div className="range-group-title">Calendar months</div>
                {rangeOptions.filter((o) => o.group === "calendar").map((o) => (
                  <button
                    key={o.key}
                    className={`range-option ${selected.key === o.key ? "selected" : ""}`}
                    onClick={() => applyOption(o)}
                  >
                    <span>{o.label}</span>
                    <span className="range-hint">{o.rangeLabel}</span>
                  </button>
                ))}

                <div className="range-group-title">Custom</div>
                <button
                  className={`range-option ${selected.key === "custom" ? "selected" : ""}`}
                  onClick={() => applyOption(rangeOptions[rangeOptions.length - 1])}
                >
                  <span>Custom date range</span>
                  <span className="range-caret">›</span>
                </button>

                {selected.key === "custom" && (
                  <div className="custom-range-picker">
                    <label>
                      From
                      <input type="date" value={customFrom} onChange={(e) => setCustomFrom(e.target.value)} />
                    </label>
                    <label>
                      To
                      <input type="date" value={customTo} onChange={(e) => setCustomTo(e.target.value)} />
                    </label>
                    <button className="apply-btn" onClick={applyCustom}>Apply</button>
                  </div>
                )}
              </div>
            )}
          </div>
        </section>

        {error ? (
          <div className="cost-error-container">
            <p>{error}</p>
            <button onClick={() => selected.from && selected.to && fetchCosts(selected.from, selected.to)}>
              Retry
            </button>
          </div>
        ) : (
          <>
            <section className="cost-total-card">
              <div className="total-block">
                <span className="total-caption">ACTUAL COST {currency === "USD" ? "(USD)" : `(${currency})`}</span>
                <span className="total-value">{fmtMoney(totalCost)}</span>
                <span className="total-range">{selected.rangeLabel || selected.label}</span>
              </div>
            </section>

            <section className="cost-trends-card">
              <h2>Cost Trend</h2>
              {!trendGeometry ? (
                <p className="cost-empty">No trend data available</p>
              ) : (
                <div className="trend-chart">
                  <svg className="trend-svg" viewBox={`0 0 ${trendGeometry.W} ${trendGeometry.H}`} preserveAspectRatio="none">
                    <defs>
                      <linearGradient id="trendFill" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#22c55e" stopOpacity="0.85" />
                        <stop offset="100%" stopColor="#22c55e" stopOpacity="0.25" />
                      </linearGradient>
                    </defs>
                    {trendGeometry.yTicks.map((t, i) => (
                      <g key={i}>
                        <line x1="56" y1={t.y} x2={trendGeometry.W - 16} y2={t.y} stroke="#e2e8f0" strokeWidth="1" />
                        <text x="48" y={t.y + 4} textAnchor="end" fontSize="11" fill="#64748b">{t.label}</text>
                      </g>
                    ))}
                    <polygon points={trendGeometry.area} fill="url(#trendFill)" />
                    <polyline points={trendGeometry.line} fill="none" stroke="#16a34a" strokeWidth="2" />
                    {trendGeometry.pts.map((p, i) => (
                      <circle key={i} cx={p.x} cy={p.y} r="3.5" fill="#16a34a" stroke="#fff" strokeWidth="1.5">
                        <title>{`${formatDateLabel(p.date)} — ${fmtMoney(p.cost)}`}</title>
                      </circle>
                    ))}
                    {trendGeometry.xTicks.map((t, i) => (
                      <text key={`x${i}`} x={t.x} y={trendGeometry.H - 8} textAnchor="middle" fontSize="11" fill="#64748b">
                        {t.label}
                      </text>
                    ))}
                  </svg>
                </div>
              )}
            </section>

            <section className="cost-donut-card">
              <h2>Cost by Service</h2>
              {donutSegments.length === 0 ? (
                <p className="cost-empty">No service cost data for this period</p>
              ) : (
                <div className="donut-layout">
                  <div className="donut-wrap">
                    <svg className="donut-svg" viewBox="0 0 120 120">
                      <circle cx="60" cy="60" r="40" fill="none" stroke="#f1f5f9" strokeWidth="18" />
                      {donutSegments.map((s) => (
                        <circle
                          key={s.service}
                          cx="60"
                          cy="60"
                          r="40"
                          fill="none"
                          stroke={s.color}
                          strokeWidth="18"
                          strokeDasharray={s.dasharray}
                          strokeDashoffset={s.dashoffset}
                          transform="rotate(-90 60 60)"
                        >
                          <title>{`${s.service} — ${fmtMoney(s.amount)} (${s.pct.toFixed(1)}%)`}</title>
                        </circle>
                      ))}
                      <text x="60" y="56" textAnchor="middle" fontSize="10" fill="#64748b">Total</text>
                      <text x="60" y="70" textAnchor="middle" fontSize="12" fontWeight="700" fill="#1e293b">
                        {fmtMoney(totalCost)}
                      </text>
                    </svg>
                  </div>
                  <div className="donut-legend">
                    {donutSegments.map((s) => (
                      <div key={s.service} className="legend-item">
                        <span className="legend-box" style={{ background: s.color }} />
                        <span className="legend-name" style={{ color: s.color }}>{s.service}</span>
                        <span className="legend-amount">{fmtMoney(s.amount)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </section>
          </>
        )}
      </main>
    </div>
  );
};

export default CostDashboard;
