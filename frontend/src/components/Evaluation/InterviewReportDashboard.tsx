import React from "react";
import "./InterviewReportDashboard.scss";

/* ================= TYPES ================= */

/**
 * Represents a single skill with name and score
 */
interface Skill {
  name: string;
  score: number;
}

/**
 * Candidate basic information
 */
interface CandidateData {
  id: string;
  name: string;
  location: string;
  email: string;
  mobile: string;
  resumeUrl: string;
}

/**
 * Full interview report structure
 */
interface InterviewReport {
  candidateData: CandidateData;
  overallResult: string;
  technicalSkills: Skill[];
  softSkills: Skill[];
  interviewScore: number;

  technicalQualitative: string;
  softSkillsQualitative: string;
}

/**
 * Component props
 */
interface Props {
  data: InterviewReport;
  onClose: () => void;
}

/* ================= COMPONENT ================= */

const InterviewReportDashboard: React.FC<Props> = ({ data, onClose }) => {

  // Safe destructuring with fallback values
  const {
    candidateData,
    overallResult,
    technicalSkills = [],
    softSkills = [],
    interviewScore,
    technicalQualitative = "",
    softSkillsQualitative = "",
  } = data || {};

  // Default overall score if missing
  const overallScore = interviewScore || 0;

  /* ================= HELPERS ================= */

  /**
   * Converts paragraph text into bullet points
   * Splits sentences and formats each line
   */
  const formatPoints = (text?: string) => {
    if (!text || typeof text !== "string") {
      return <div>Not Available</div>;
    }

    return text
      .split(". ")
      .filter(Boolean)
      .map((line, i) => (
        <div key={i}>• {line.trim()}</div>
      ));
  };

  /* ================= SAFETY CHECK ================= */

  // Prevent rendering if candidate data is missing
  if (!candidateData) {
    return null;
  }

  /* ================= UI ================= */

  return (
    <div className="modal-overlay" onClick={onClose}>

      {/* Modal container */}
      <div
        className="modal-content"
        onClick={(e) => e.stopPropagation()} // prevent closing when clicking inside
      >

        {/* Close button */}
        <button className="close-btn" onClick={onClose}>
          ✕
        </button>

        {/* Header section */}
        <div className="modal-header">

          <div className="score-section">

            {/* Overall score display */}
            <div className="score-box">
              {overallScore}
              <span>/100</span>
            </div>

            <div className="divider" />

            {/* Candidate details */}
            <div className="candidate-details">
              <h2>{candidateData.name}</h2>

              <div className="info-row">
                <span>📍 {candidateData.location || "N/A"}</span>
                <span>✉️ {candidateData.email || "N/A"}</span>
                <span>📞 {candidateData.mobile || "N/A"}</span>
              </div>
            </div>

          </div>

        </div>

        {/* Body section */}
        <div className="modal-body">

          {/* Overall result summary */}
          <div className="result-box">
            <h3>Overall Summary</h3>
            <p>{overallResult || "No result available"}</p>
          </div>

          {/* Skills section */}
          <div className="skills-grid">

            {/* Technical skills */}
            <div>

              <div className="section-title">Technical Evaluation</div>

              {/* Skill list or fallback */}
              {technicalSkills.length === 0 ? (
                <p>No technical skills data</p>
              ) : (
                technicalSkills.map((s, i) => (
                  <div key={i} className="skill">

                    <div className="skill-top">
                      <span>{s.name}</span>
                      <span>{s.score}/100</span>
                    </div>

                    {/* Progress bar */}
                    <div className="skill-bar">
                      <div
                        className="skill-fill"
                        style={{ width: `${s.score}%` }}
                      />
                    </div>

                  </div>
                ))
              )}

              {/* Technical qualitative feedback */}
              <div className="qualitative-box result-box">
                <h4>Technical Skills Summary</h4>

                <div className="qual-text">
                  {technicalQualitative
                    ? formatPoints(technicalQualitative)
                    : "No technical feedback available"}
                </div>
              </div>

            </div>

            {/* Soft skills */}
            <div>

              <div className="section-title">Soft Skills Evaluation</div>

              {/* Skill list or fallback */}
              {softSkills.length === 0 ? (
                <p>No soft skills data</p>
              ) : (
                softSkills.map((s, i) => (
                  <div key={i} className="skill">

                    <div className="skill-top">
                      <span>{s.name}</span>
                      <span>{s.score}/100</span>
                    </div>

                    {/* Progress bar */}
                    <div className="skill-bar">
                      <div
                        className="skill-fill"
                        style={{ width: `${s.score}%` }}
                      />
                    </div>

                  </div>
                ))
              )}

              {/* Soft skills qualitative feedback */}
              <div className="qualitative-box result-box">
                <h4>Soft Skills Summary</h4>

                <div className="qual-text">
                  {softSkillsQualitative
                    ? formatPoints(softSkillsQualitative)
                    : "No soft skills feedback available"}
                </div>
              </div>

            </div>

          </div>

        </div>

      </div>
    </div>
  );
};

export default InterviewReportDashboard;