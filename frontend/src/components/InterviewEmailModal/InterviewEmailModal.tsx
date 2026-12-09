import React, { useState, useEffect } from "react";
import "./InterviewEmailModal.scss";

const API_BASE = import.meta.env.VITE_API_BASE_URL;

// Candidate-facing interview link for the email body. Kept separate from
// VITE_INTERVIEW_API (which is the internal API base and may be a localhost
// URL in dev) so the email always carries the public interview URL.
const INTERVIEW_LINK =
  import.meta.env.VITE_INTERVIEW_LINK || import.meta.env.VITE_INTERVIEW_API || "";

interface HR {
  name: string;
  email: string;
}

interface Candidate {
  id: string;
  name: string;
  email: string;
  role: string;   // job role/title this interview is for — sourced from the matched JD
}

interface Props {
  isOpen: boolean;
  candidate: Candidate | null;
  onClose: () => void;
  onSent: () => void;
}

// Build the plain-text draft directly from candidate data already on screen.
// HR pastes the interview link manually into the body.
function buildDraft(candidate: Candidate): { subject: string; body: string } {
  const role = candidate.role?.trim() || "the position";
  const subject = `Interview Invitation – ${role}`;

  const body =
    `Dear ${candidate.name},\n\n` +
    `You have been shortlisted for the ${role} role at Algo Analytics.\n\n` +
    `Below are your interview details:\n\n` +
    `  Candidate Name  : ${candidate.name}\n` +
    `  Candidate ID    : ${candidate.id}\n` +
    `  Position        : ${role}\n` +
    `  Interview Link  : ${INTERVIEW_LINK}\n\n` +
    `Please use the interview link above to attend your AI-powered interview assessment.\n` +
    `Ensure you have a stable internet connection before joining.\n\n` +
    `If you have any questions, feel free to reply to this email.\n\n` +
    `We look forward to speaking with you.\n\n` +
    `Best regards,\n` +
    `Algo Analytics Recruitment Team`;

  return { subject, body };
}

const InterviewEmailModal: React.FC<Props> = ({
  isOpen,
  candidate,
  onClose,
  onSent,
}) => {
  const [hrList, setHrList]                   = useState<HR[]>([]);
  const [selectedHrEmail, setSelectedHrEmail] = useState<string>("");
  const [subject, setSubject]                 = useState<string>("");
  const [body, setBody]                       = useState<string>("");
  const [candidateEmail, setCandidateEmail]   = useState<string>("");
  const [emailMissing, setEmailMissing]       = useState<boolean>(false);
  const [hrLoading, setHrLoading]             = useState<boolean>(false);
  const [sending, setSending]                 = useState<boolean>(false);
  const [error, setError]                     = useState<string>("");

  const getToken = (): string => localStorage.getItem("token") || "";

  // ── Every time the modal opens, populate fields from the candidate row ──
  useEffect(() => {
    if (!isOpen || !candidate) return;

    // Reset
    setError("");
    setSending(false);
    setHrList([]);
    setSelectedHrEmail("");

    // Build draft from the candidate data already available on the page — no API needed
    const { subject: s, body: b } = buildDraft(candidate);
    setSubject(s);
    setBody(b);

    const email = (candidate.email || "").trim();
    const isBlank = email === "" || email === "N/A";
    setCandidateEmail(isBlank ? "" : email);
    setEmailMissing(isBlank);

    // Only fetch the HR list from the backend
    setHrLoading(true);
    fetch(`${API_BASE}/hr-list`, {
      headers: { Authorization: `Bearer ${getToken()}` },
    })
      .then((res) => res.json())
      .then((data) => {
        const hrs: HR[] = data.hrs ?? [];
        setHrList(hrs);
        if (hrs.length > 0) setSelectedHrEmail(hrs[0].email);
      })
      .catch(() => setError("Could not load HR list. Check HR_NAMES and HR_EMAILS environment variables."))
      .finally(() => setHrLoading(false));

  }, [isOpen, candidate]);

  const handleSend = async () => {
    if (!selectedHrEmail) { setError("Please select an HR."); return; }
    if (!candidateEmail.trim()) { setError("Please enter the candidate email."); return; }

    setSending(true);
    setError("");

    try {
      const res = await fetch(`${API_BASE}/send-interview-email`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${getToken()}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          candidate_id:    candidate?.id ?? "",
          hr_email:        selectedHrEmail,
          email_body:      body,
          subject:         subject,
          candidate_email: candidateEmail.trim(),
        }),
      });

      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || `Send failed (${res.status})`);
      onSent();
      handleClose();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to send email");
    } finally {
      setSending(false);
    }
  };

  const handleClose = () => {
    setError("");
    setSubject("");
    setBody("");
    setCandidateEmail("");
    setEmailMissing(false);
    setHrList([]);
    setSelectedHrEmail("");
    onClose();
  };

  if (!isOpen || !candidate) return null;

  return (
    <div className="iem-overlay">
      <div className="iem-modal">
        <h2>Send Interview Notification</h2>

        {/* ── HR Dropdown ── */}
        <div className="iem-field">
          <label>Select HR (will be CC'd)</label>
          {hrLoading ? (
            <p className="iem-loading-inline">Loading HR list…</p>
          ) : hrList.length === 0 ? (
            <div className="iem-config-warn">
              ⚠ No HRs found. Set <code>HR_NAMES</code> and <code>HR_EMAILS</code> in
              your Azure Container App environment variables.
            </div>
          ) : (
            <select
              value={selectedHrEmail}
              onChange={(e) => setSelectedHrEmail(e.target.value)}
            >
              {hrList.map((hr) => (
                <option key={hr.email} value={hr.email}>
                  {hr.name} — {hr.email}
                </option>
              ))}
            </select>
          )}
        </div>

        {/* ── Candidate Email ── */}
        <div className="iem-field">
          <label>
            To — Candidate Email
            {emailMissing && (
              <span className="iem-hint"> Not found in resume — enter manually</span>
            )}
          </label>
          <input
            type="email"
            value={candidateEmail}
            onChange={(e) => {
              setCandidateEmail(e.target.value);
              if (e.target.value.trim()) setEmailMissing(false);
            }}
            placeholder="candidate@email.com"
            className={emailMissing ? "iem-warn" : ""}
          />
        </div>

        {/* ── Subject ── */}
        <div className="iem-field">
          <label>Subject</label>
          <input
            type="text"
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
          />
        </div>

        {/* ── Body — pre-filled, HR pastes interview link inside ── */}
        <div className="iem-field">
          <label>Email Body</label>
          <textarea
            value={body}
            onChange={(e) => setBody(e.target.value)}
          />
        </div>

        {error && <div className="iem-error">{error}</div>}

        <div className="iem-actions">
          <button className="btn-cancel" onClick={handleClose} disabled={sending}>
            Cancel
          </button>
          <button
            className="btn-send"
            onClick={handleSend}
            disabled={sending || hrList.length === 0}
          >
            {sending ? "Sending…" : "Send Email"}
          </button>
        </div>
      </div>
    </div>
  );
};

export default InterviewEmailModal;