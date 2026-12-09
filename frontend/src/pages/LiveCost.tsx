import React, { useState, useEffect, useRef, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "react-toastify";
import Navbar from "../components/Navbar/Navbar";
import { isAdmin } from "../utils/pii";
import "./LiveCost.scss";

/**
 * LiveCost — LIVE LLM / Foundry spend visibility for the LAST 1 HOUR.
 *
 * Unlike the existing Cost Dashboard (which reads Azure Cost Management and
 * lags 8–24h), this reads the in-app token tracker on the interview backend
 * (`/api/costDashboard`), so numbers update on every AI call — genuinely live.
 * The existing Cost Dashboard page is intentionally untouched.
 */

const INTERVIEW_API = (
  import.meta.env.VITE_NOTIFICATION_API || import.meta.env.VITE_INTERVIEW_API || ""
).replace(/\/+$/, "");

interface CostBucket {
  calls: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  cost_usd: number;
  resume_id?: string;
}

interface RecentCall {
  ts: string;
  purpose: string;
  model: string;
  session_id: string;
  prompt_tokens: number;
  completion_tokens: number;
  cost_usd: number;
  latency_ms: number;
  stream: boolean;
}

interface CostDashboardData {
  window_minutes: number;
  totals: CostBucket;
  by_purpose: Record<string, CostBucket>;
  by_model: Record<string, CostBucket>;
  by_session: Record<string, CostBucket>;
  recent: RecentCall[];
  rates: {
    default_input_per_1m_usd: number;
    default_output_per_1m_usd: number;
    model_rates: string;
  };
}

const PURPOSE_LABELS: Record<string, string> = {
  question_generation: "AI Question Generation",
  nudge: "Candidate Nudges",
  semantic_vad: "Semantic VAD (speech checks)",
  interrupt_analysis: "Interrupt Analysis",
  technical_skill_grouping: "JD Skill Grouping",
  technical_scoring: "Technical Scoring",
  soft_skills_scoring: "Soft Skills Scoring",
  hiring_recommendation: "Hiring Recommendation",
  unknown: "Unattributed",
};

const WINDOW_OPTIONS = [
  { minutes: 60, label: "Last 1 hour" },
  { minutes: 30, label: "Last 30 min" },
  { minutes: 15, label: "Last 15 min" },
];

const fmtUsd = (v: number) =>
  `$${(v ?? 0).toLocaleString(undefined, { minimumFractionDigits: 4, maximumFractionDigits: 4 })}`;

const fmtTokens = (v: number) => (v ?? 0).toLocaleString();

const fmtTime = (iso: string) => {
  const d = new Date(iso);
  if (isNaN(d.getTime())) return iso;
  return d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" });
};

const LiveCost: React.FC = () => {
  const navigate = useNavigate();
  const [windowMinutes, setWindowMinutes] = useState(60);
  const [data, setData] = useState<CostDashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const fetchData = useCallback(async (minutes: number) => {
    try {
      const res = await fetch(`${INTERVIEW_API}/api/costDashboard?minutes=${minutes}`);
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.error || `Backend returned ${res.status}`);
      }
      const json = await res.json();
      setData(json);
      setError(null);
      setLastUpdated(new Date());
    } catch (e: any) {
      setError(e.message || "Failed to fetch live cost data");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!isAdmin()) {
      toast.error("Access denied. Admin required.");
      navigate("/dashboard");
      return;
    }
  }, [navigate]);

  useEffect(() => {
    if (!isAdmin()) return;
    setLoading(true);
    fetchData(windowMinutes);
    if (timerRef.current) clearInterval(timerRef.current);
    timerRef.current = setInterval(() => fetchData(windowMinutes), 30_000);
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, [windowMinutes, isAdmin, fetchData]);

  const totals = data?.totals ?? { calls: 0, prompt_tokens: 0, completion_tokens: 0, total_tokens: 0, cost_usd: 0 };
  const purposeRows = Object.entries(data?.by_purpose ?? {}).sort((a, b) => b[1].cost_usd - a[1].cost_usd);
  const sessionRows = Object.entries(data?.by_session ?? {}).sort((a, b) => b[1].cost_usd - a[1].cost_usd);
  const modelRows = Object.entries(data?.by_model ?? {}).sort((a, b) => b[1].cost_usd - a[1].cost_usd);

  return (
    <div className="dashboard">
      <Navbar />
      <main className="livecost-container">
        <section className="livecost-toolbar">
          <div className="livecost-scope-chip">
            <span className="live-label">LIVE</span>
            <span className="live-pulse" />
            <span className="live-scope">AI Interview · Foundry / Azure OpenAI spend</span>
          </div>

          <div className="livecost-windows">
            {WINDOW_OPTIONS.map((o) => (
              <button
                key={o.minutes}
                className={`window-btn ${windowMinutes === o.minutes ? "selected" : ""}`}
                onClick={() => setWindowMinutes(o.minutes)}
              >
                {o.label}
              </button>
            ))}
          </div>

          <div className="livecost-refresh">
            {loading && <span className="updated-at">Refreshing…</span>}
            {lastUpdated && !loading && (
              <span className="updated-at">Updated {fmtTime(lastUpdated.toISOString())}</span>
            )}
            <button className="refresh-btn" onClick={() => fetchData(windowMinutes)}>
              ⟳ Refresh
            </button>
          </div>
        </section>

        {error ? (
          <div className="livecost-error">
            <p>⚠ {error}</p>
            <p className="livecost-error-hint">
              Make sure the interview backend (port 5000) is running and reachable.
            </p>
            <button onClick={() => fetchData(windowMinutes)}>Retry</button>
          </div>
        ) : (
          <>
            {/* ── Headline totals ─────────────────────────────────────────── */}
            <section className="livecost-summary-grid">
              <div className="livecost-card livecost-card--total">
                <span className="card-caption">LIVE COST (USD)</span>
                <span className="card-value">{fmtUsd(totals.cost_usd)}</span>
                <span className="card-sub">estimated · last {data?.window_minutes ?? windowMinutes} min</span>
              </div>
              <div className="livecost-card">
                <span className="card-caption">AI CALLS</span>
                <span className="card-value">{fmtTokens(totals.calls)}</span>
              </div>
              <div className="livecost-card">
                <span className="card-caption">PROMPT TOKENS</span>
                <span className="card-value">{fmtTokens(totals.prompt_tokens)}</span>
              </div>
              <div className="livecost-card">
                <span className="card-caption">COMPLETION TOKENS</span>
                <span className="card-value">{fmtTokens(totals.completion_tokens)}</span>
              </div>
            </section>

            {/* ── By purpose ──────────────────────────────────────────────── */}
            <section className="livecost-card livecost-table-card">
              <h2>Cost by Function</h2>
              {purposeRows.length === 0 ? (
                <p className="livecost-empty">No AI calls in this window yet — start an interview or run an evaluation.</p>
              ) : (
                <table className="livecost-table">
                  <thead>
                    <tr>
                      <th>Function</th>
                      <th>Calls</th>
                      <th>Prompt tok</th>
                      <th>Completion tok</th>
                      <th>Cost</th>
                    </tr>
                  </thead>
                  <tbody>
                    {purposeRows.map(([key, b]) => (
                      <tr key={key}>
                        <td>{PURPOSE_LABELS[key] || key}</td>
                        <td>{b.calls}</td>
                        <td>{fmtTokens(b.prompt_tokens)}</td>
                        <td>{fmtTokens(b.completion_tokens)}</td>
                        <td className="cost-cell">{fmtUsd(b.cost_usd)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>

            {/* ── By interview session ────────────────────────────────────── */}
            <section className="livecost-card livecost-table-card">
              <h2>Cost by Interview Session</h2>
              {sessionRows.length === 0 ? (
                <p className="livecost-empty">No session activity in this window.</p>
              ) : (
                <table className="livecost-table">
                  <thead>
                    <tr>
                      <th>Session</th>
                      <th>Candidate (resume)</th>
                      <th>Calls</th>
                      <th>Tokens</th>
                      <th>Cost</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sessionRows.map(([sid, b]) => (
                      <tr key={sid}>
                        <td className="mono">{sid === "unknown" ? "—" : `${sid.slice(0, 8)}…`}</td>
                        <td>{b.resume_id || "—"}</td>
                        <td>{b.calls}</td>
                        <td>{fmtTokens(b.total_tokens)}</td>
                        <td className="cost-cell">{fmtUsd(b.cost_usd)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>

            {/* ── By model ────────────────────────────────────────────────── */}
            <section className="livecost-card livecost-table-card">
              <h2>Cost by Model</h2>
              {modelRows.length === 0 ? (
                <p className="livecost-empty">No model usage in this window.</p>
              ) : (
                <table className="livecost-table">
                  <thead>
                    <tr>
                      <th>Model</th>
                      <th>Calls</th>
                      <th>Tokens</th>
                      <th>Cost</th>
                    </tr>
                  </thead>
                  <tbody>
                    {modelRows.map(([model, b]) => (
                      <tr key={model}>
                        <td>{model}</td>
                        <td>{b.calls}</td>
                        <td>{fmtTokens(b.total_tokens)}</td>
                        <td className="cost-cell">{fmtUsd(b.cost_usd)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>

            {/* ── Recent calls ────────────────────────────────────────────── */}
            <section className="livecost-card livecost-table-card">
              <h2>Recent AI Calls</h2>
              {(data?.recent ?? []).length === 0 ? (
                <p className="livecost-empty">No calls recorded yet.</p>
              ) : (
                <table className="livecost-table">
                  <thead>
                    <tr>
                      <th>Time</th>
                      <th>Function</th>
                      <th>Prompt</th>
                      <th>Completion</th>
                      <th>Latency</th>
                      <th>Cost</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(data?.recent ?? []).slice().reverse().map((c, i) => (
                      <tr key={i}>
                        <td className="mono">{fmtTime(c.ts)}</td>
                        <td>{PURPOSE_LABELS[c.purpose] || c.purpose}</td>
                        <td>{fmtTokens(c.prompt_tokens)}</td>
                        <td>{fmtTokens(c.completion_tokens)}</td>
                        <td>{c.latency_ms ? `${Math.round(c.latency_ms)} ms` : "—"}</td>
                        <td className="cost-cell">{fmtUsd(c.cost_usd)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>

            {/* ── Pricing note ────────────────────────────────────────────── */}
            <section className="livecost-note">
              Cost is estimated from token usage at configured rates (default
              input ${data?.rates?.default_input_per_1m_usd ?? 0.15} / 1M, output
              ${data?.rates?.default_output_per_1m_usd ?? 0.60} / 1M tokens).
              Adjust with <code>OPENAI_INPUT_PRICE_PER_1M</code>,
              <code> OPENAI_OUTPUT_PRICE_PER_1M</code> or
              <code> OPENAI_MODEL_RATES</code> in the interview backend .env.
            </section>
          </>
        )}
      </main>
    </div>
  );
};

export default LiveCost;
