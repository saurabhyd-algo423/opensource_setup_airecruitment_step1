import React from "react";
import "./JdPill.scss";

interface JdPillProps {
  role: string;
  fullName?: string;
  className?: string;
}

// Renders a job description role name in a small rounded pill with two-line wrap and full name hover tooltip.
const JdPill: React.FC<JdPillProps> = ({ role, fullName, className = "" }) => {
  const displayRole = (role || "").trim();
  if (!displayRole || displayRole === "—" || displayRole === "-") {
    return <span className="jd-pill-empty">—</span>;
  }

  const tooltip = (fullName || displayRole).trim();

  return (
    <span
      className={`jd-pill ${className}`.trim()}
      title={tooltip}
      aria-label={`Job description: ${tooltip}`}
    >
      {displayRole}
    </span>
  );
};

export default JdPill;
