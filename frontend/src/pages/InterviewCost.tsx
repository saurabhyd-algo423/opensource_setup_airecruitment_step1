import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "react-toastify";
import Navbar from "../components/Navbar/Navbar";
import { isAdmin } from "../utils/pii";
import "./CostDashboard.scss";
import "./InterviewCost.scss";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL;
const IST_OFFSET_MS = 5.5 * 60 * 60 * 1000;

type Row = Record<string, any>;

// Cost lines shown in both the "This month" cards and the estimate table.
// Keys match the `services` object returned by Step 2 (/api/monthlyCost and /api/costEstimate), values in INR.
const COST_LINES: { key: string; label: string }[] = [
  { key: "azure_openai", label: "Azure OpenAI" },
  { key: "inworld_stt", label: "Inworld STT" },
  { key: "inworld_tts", label: "Inworld TTS" },
  { key: "blob_storage", label: "Blob storage (per month)" },
  { key: "cosmos_storage", label: "Cosmos storage (per month)" },
];

const inr = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const num = (v: unknown): number | null =>
  typeof v === "number" && Number.isFinite(v) ? v : null;

const money = (v: unknown) => {
  const n = num(v);
  return n === null ? "n/a" : inr.format(n);
};

const plain = (v: unknown, digits = 0) => {
  const n = num(v);
  return n === null ? "n/a" : n.toLocaleString("en-IN", { maximumFractionDigits: digits });
};

const currentMonth = () => {
  const d = new Date(Date.now() + IST_OFFSET_MS);
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
};

const InterviewCost: React.FC = () => {
  const navigate = useNavigate();
  const [month, setMonth] = useState<string>(currentMonth());
  const [monthly, setMonthly] = useState<Row | null>(null);
  const [estimate, setEstimate] = useState<Row | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    if (!isAdmin()) {
      toast.error("Access denied. Admin required.");
      navigate("/dashboard");
      return;
    }
    if (!month) return;

    let cancelled = false;
    const headers = { Authorization: `Bearer ${localStorage.getItem("token")}` };

    const load = async () => {
      setLoading(true);
      setError(false);
      try {
        const [mRes, eRes] = await Promise.all([
          fetch(`${API_BASE_URL}/api/interview-cost/monthly?month=${month}`, { headers }),
          fetch(`${API_BASE_URL}/api/interview-cost/estimate`, { headers }),
        ]);
        if (!mRes.ok || !eRes.ok) throw new Error("cost data unavailable");
        const [m, e] = await Promise.all([mRes.json(), eRes.json()]);
        if (!cancelled) {
          setMonthly(m);
          setEstimate(e);
        }
      } catch {
        if (!cancelled) setError(true);
      } finally {
        if (!cancelled) setLoading(false);
      }
    };

    load();
    return () => {
      cancelled = true;
    };
  }, [month]);

  // Step 2 returns { enabled: false, message } when ENABLE_COST_TRACKING is off.
  const disabled = monthly?.enabled === false || estimate?.enabled === false;
  const estimateRows: Row[] = Array.isArray(estimate?.estimates) ? estimate!.estimates : [];
  const estimateFor = (minutes: number) => estimateRows.find((r) => Number(r?.duration_min) === minutes) || null;
  const estimateValue = (minutes: number, key: string) => {
    const row = estimateFor(minutes);
    return key === "interview_cost_inr" ? row?.interview_cost_inr : row?.services?.[key];
  };
  const ratesDate = monthly?.rates_used?.rates_date ?? estimate?.rates_used?.rates_date;
  const usdToInr = monthly?.rates_used?.usd_to_inr ?? estimate?.rates_used?.usd_to_inr;

  return (
    <div className="dashboard">
      <Navbar />
      <main className="cost-dashboard-container">
        <section className="cost-toolbar">
          <div className="scope-chip">
            <span className="scope-label">Report :</span>
            <span className="scope-value">Interview Cost</span>
          </div>
          <input
            type="month"
            className="range-btn ic-month-input"
            value={month}
            max={currentMonth()}
            onChange={(e) => setMonth(e.target.value)}
            aria-label="Select month"
          />
        </section>

        {loading ? (
          <div className="cost-loading-container">
            <div className="cost-spinner" />
            <p>Loading interview cost...</p>
          </div>
        ) : error ? (
          <div className="cost-error-container">
            <p>Cost data is not available right now.</p>
          </div>
        ) : disabled ? (
          <div className="cost-error-container">
            <p>Cost tracking is disabled.</p>
          </div>
        ) : (
          <>
            <section className="cost-total-card">
              <h2>This month</h2>
              <div className="ic-grid">
                <div className="ic-card">
                  <span className="ic-label">Interviews</span>
                  <span className="ic-value">{plain(monthly?.interview_count)}</span>
                </div>
                {COST_LINES.map((l) => (
                  <div className="ic-card" key={l.key}>
                    <span className="ic-label">{l.label}</span>
                    <span className="ic-value">{money(monthly?.services?.[l.key])}</span>
                  </div>
                ))}
                <div className="ic-card ic-card--total">
                  <span className="ic-label">Interview cost total</span>
                  <span className="ic-value">{money(monthly?.interview_cost_total_inr)}</span>
                </div>
                <div className="ic-card">
                  <span className="ic-label">Average per interview</span>
                  <span className="ic-value">{money(monthly?.average_per_interview_inr)}</span>
                </div>
                <div className="ic-card">
                  <span className="ic-label">Data stored (GB)</span>
                  <span className="ic-value">{plain(monthly?.total_data_gb, 2)}</span>
                </div>
              </div>

              {/* Hosting is fixed and kept apart: never added to any total or average. */}
              <div className="ic-hosting-card">
                <span className="ic-label">Hosting (fixed, monthly)</span>
                <span className="ic-value">{money(monthly?.hosting_monthly_inr)}</span>
                <span className="ic-hint">Not included in the interview totals or average.</span>
              </div>
            </section>

            <section className="cost-trends-card">
              <h2>Estimate</h2>
              {estimate?.source === "defaults" && (
                <div className="cost-note">Estimate uses assumed values (fewer than 5 finished interviews)</div>
              )}
              {estimate?.source === "history" && (
                <p className="ic-hint">Based on {plain(estimate?.interviews_used)} finished interviews</p>
              )}
              <div className="ic-table-wrap">
                <table className="ic-table">
                  <thead>
                    <tr>
                      <th>Line</th>
                      <th>20 min</th>
                      <th>30 min</th>
                      <th>40 min</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...COST_LINES, { key: "interview_cost_inr", label: "Interview cost total" }].map((l) => (
                      <tr key={l.key} className={l.key === "interview_cost_inr" ? "ic-total-row" : ""}>
                        <td>{l.label}</td>
                        {[20, 30, 40].map((m) => (
                          <td key={m}>{money(estimateValue(m, l.key))}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            <p className="ic-footer">
              Rates as of {ratesDate ?? "n/a"} · USD to INR: {plain(usdToInr, 4)}
            </p>
          </>
        )}
      </main>
    </div>
  );
};

export default InterviewCost;
