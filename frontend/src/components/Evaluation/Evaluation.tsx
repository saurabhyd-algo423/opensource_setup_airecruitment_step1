import React, { useState, useRef, useEffect } from "react";
import { FaSearch } from "react-icons/fa";
import "./Evaluation.scss";
import Navbar from "../Navbar/Navbar";
import PdfModal from "../Modals/Pdfmodal";
import SplitButton from "../SplitButton/SplitButton";
import {
  downloadResumeFile,
  downloadInterviewReportFile,
} from "../../utils/download";
import InterviewReportDashboard from "./InterviewReportDashboard";
import { toast } from "react-toastify";
import { useNavigate } from "react-router-dom";
import { isAdmin } from "../../utils/pii";
import CandidateCell from "../CandidateCell/CandidateCell";
import EventDates from "../EventDates/EventDates";
import JdPill from "../JdPill/JdPill";
import BulkDownloadMenu from "../BulkDownloadMenu/BulkDownloadMenu";
import type { BulkCandidate } from "../BulkDownloadMenu/BulkDownloadMenu";


/* ================= TYPES ================= */

interface Skill {
  name: string;
  score: number;
}

interface ApiCandidate {
  id: string;
  candidate_name: string;
  state: string;
  interview_link: string | null;
  jd_id: string;
  jd_name?: string;
  job_role?: string;
  jd_filename?: string;
  file_url: string;
  resume_uploaded_at?: string | null;
  interview_scheduled_at?: string | null;
  interview_taken_at?: string | null;

  evaluation: {
    candidateData: {
      id: string;
      name: string;
      email: string;
      location: string;
      jobRole: string;
      resumeUrl: string | null;
    };

    pdf_blob_url: string | null;   // ✅ ADD THIS
    pdf_blob_name: string | null;  // optional
    pdf_path: string | null;       // optional

    overallResult: string;
    technicalSkills: Skill[];
    softSkills: Skill[];
    technicalQualitative: string;
    softSkillsQualitative: string;
    technical_average: number;
    soft_skills_average: number;
    overall_score: number;
  } | null;
  metadata?: {
    extracted_data?: {
      contact?: {
        email?: string;
        phone?: string;
        location?: string;
      };
    };
  };
}
interface Candidate {
  id: string;
  name: string;
  email: string;
  mobile: string;
  location: string;
  role: string;
  jdId: string;
  jdName: string;
  jdFilename: string;
  interviewScore: number;
  resumeUrl: string;
  reportUrl: string;
  resumeAvailable: boolean;
  reportAvailable: boolean;
  interviewLink: string;
  resumeUploadedAt: string | null;
  interviewScheduledAt: string | null;
  interviewTakenAt: string | null;
  feedback: {
    overallResult: string;
    technicalSkills: Skill[];
    softSkills: Skill[];
    technicalQualitative: string;
    softSkillsQualitative: string;
  };
}

/* ================= MAPPER ================= */

const mapApiToCandidate = (item: ApiCandidate): Candidate => ({
  id: item.id,
  name: item.candidate_name || "-",
  email: item.evaluation?.candidateData?.email || item.metadata?.extracted_data?.contact?.email || "-",
  mobile: item.metadata?.extracted_data?.contact?.phone || "-",
  location: item.evaluation?.candidateData?.location || item.metadata?.extracted_data?.contact?.location || "-",
  role: item.job_role || item.jd_name || item.evaluation?.candidateData?.jobRole || "",
  jdId: item.jd_id || "",
  jdName: item.jd_name || item.job_role || item.evaluation?.candidateData?.jobRole || "",
  jdFilename: item.jd_filename || item.jd_name || item.job_role || item.evaluation?.candidateData?.jobRole || "",

  interviewScore: item.evaluation?.overall_score || 0,

  resumeUrl: item.file_url || "",
  reportUrl: item.evaluation?.pdf_blob_url || "",
  resumeAvailable: Boolean(item.file_url),
  reportAvailable: Boolean(item.evaluation?.pdf_blob_url || item.evaluation?.pdf_blob_name),
  interviewLink: item.interview_link || "",
  resumeUploadedAt: item.resume_uploaded_at || null,
  interviewScheduledAt: item.interview_scheduled_at || null,
  interviewTakenAt: item.interview_taken_at || null,

  feedback: {
    overallResult: item.evaluation?.overallResult || "Pending",
    technicalSkills: item.evaluation?.technicalSkills || [],
    softSkills: item.evaluation?.softSkills || [],
    technicalQualitative:
      item.evaluation?.technicalQualitative || "",

    softSkillsQualitative:
      item.evaluation?.softSkillsQualitative || "",
  },
});

/* ================= INTERVIEW COST (admin only) ================= */

interface InterviewCostCell {
  total: number | null;
  sessions: number;
}

const inrFormat = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

// Step 2 returns an object keyed by resume id:
// { [resume_id]: { interview_cost_inr, sessions, data_size_mb, status: "final" | "not_tracked" } }
// or { enabled: false, message } when cost tracking is off (no entry is an object, so nothing is parsed).
const parseInterviewCosts = (data: any): Record<string, InterviewCostCell> => {
  const out: Record<string, InterviewCostCell> = {};
  if (!data || typeof data !== "object" || data.enabled === false) return out;
  Object.entries(data).forEach(([id, r]: [string, any]) => {
    if (!id || !r || typeof r !== "object") return;
    const total =
      r.status === "not_tracked" || typeof r.interview_cost_inr !== "number" ? null : r.interview_cost_inr;
    out[id] = { total, sessions: Number(r.sessions) || 0 };
  });
  return out;
};

/* ================= COMPONENT ================= */

const Evaluation: React.FC = () => {
  const [search, setSearch] = useState("");
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectedPdf, setSelectedPdf] = useState<string | null>(null);
  const [selectedPdfTitle, setSelectedPdfTitle] = useState("");
  const [pdfDownloadAction, setPdfDownloadAction] = useState<(() => Promise<unknown> | void) | null>(null);
  const [selectedCandidate, setSelectedCandidate] =
    useState<Candidate | null>(null);

  const [selectedIds, setSelectedIds] = useState<string[]>([]);

  const [topN, setTopN] = useState<number | "">("");
  const [topPercent, setTopPercent] = useState<number | "">("");
  const [minScore, setMinScore] = useState<number | "">("");

  const [showFilter, setShowFilter] = useState(false);
  const filterRef = useRef<HTMLDivElement>(null);

  const navigate = useNavigate();

  const [selectedJd, setSelectedJd] = useState("");
  const [jdOptions, setJdOptions] = useState<{ id: string; name: string }[]>([]);

  const [currentPage, setCurrentPage] = useState(1);
  const [rowsPerPage, setRowsPerPage] = useState(10);

  const API_BASE_URL = import.meta.env.VITE_API_BASE_URL;

  /* ================= FETCH JDS & CANDIDATES ================= */
  useEffect(() => {
    const fetchJds = async () => {
      const token = localStorage.getItem("token");
      if (!token) return;
      try {
        const response = await fetch(`${API_BASE_URL}/jds`, {
          method: "GET",
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!response.ok) return;
        const data = await response.json();
        if (data.jds && Array.isArray(data.jds)) {
          const list = data.jds.map((j: any) => ({
            id: j.id,
            name: j.metadata?.title || j.metadata?.name || j.filename || j.id,
          }));
          setJdOptions((prev) => {
            const map = new Map<string, string>();
            list.forEach((item: any) => { if (item.id) map.set(item.id, item.name); });
            prev.forEach((item: any) => { if (item.id && !map.has(item.id)) map.set(item.id, item.name); });
            return Array.from(map.entries()).map(([id, name]) => ({ id, name }));
          });
        }
      } catch (err) {
        console.error("Failed to fetch JDs for dropdown", err);
      }
    };
    fetchJds();
  }, [API_BASE_URL]);

  useEffect(() => {
    if (candidates.length > 0) {
      setJdOptions((prev) => {
        const map = new Map<string, string>();
        prev.forEach((j) => map.set(j.id, j.name));
        candidates.forEach((c) => {
          if (c.jdId && !map.has(c.jdId)) {
            map.set(c.jdId, c.jdName || c.role || c.jdId);
          }
        });
        return Array.from(map.entries()).map(([id, name]) => ({ id, name }));
      });
    }
  }, [candidates]);

  /* ================= FETCH API ================= */


  const handleSessionExpired = () => {
    localStorage.removeItem("token");

    toast.error("Session expired. Please login again.");

    setTimeout(() => {
      navigate("/");
    }, 1500); // give toast time to show
  };
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (
        filterRef.current &&
        !filterRef.current.contains(event.target as Node)
      ) {
        setShowFilter(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);

    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, []);

  useEffect(() => {
    const fetchCompletedCandidates = async () => {
      const token = localStorage.getItem("token");

      if (!token) {
        handleSessionExpired();
        throw new Error("No token");
      }

      try {
        setLoading(true);

        const res = await fetch(
          `${API_BASE_URL}/resumes/completed`,
          {
            headers: {
              Authorization: `Bearer ${token}`,
            },
          }
        );

        if (res.status === 401) {
          handleSessionExpired();
          throw new Error("Unauthorized");
        }

        if (!res.ok) {
          throw new Error("Failed to fetch completed candidates");
        }

        const raw = await res.json();

        const mapped = (raw.resumes || [])
          .filter((item: ApiCandidate) => item.evaluation !== null)
          .map(mapApiToCandidate);

        setCandidates(mapped);

      } catch (err: any) {
        if (err.message !== "Unauthorized") {
          toast.error(err.message);
        }
      } finally {
        setLoading(false);
      }
    };

    fetchCompletedCandidates();
  }, [navigate]);

  // Admin only: fetch interview cost after the table has loaded (never blocks it; failures show "—").
  const [interviewCosts, setInterviewCosts] = useState<Record<string, InterviewCostCell>>({});
  useEffect(() => {
    if (!isAdmin() || candidates.length === 0) return;
    const token = localStorage.getItem("token");
    if (!token) return;
    let cancelled = false;
    const ids = candidates.map((c) => c.id);
    const chunks: string[][] = [];
    for (let i = 0; i < ids.length; i += 100) chunks.push(ids.slice(i, i + 100));

    chunks.forEach(async (chunk) => {
      try {
        const res = await fetch(`${API_BASE_URL}/api/interview-cost/by-resumes`, {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ resume_ids: chunk }),
        });
        if (!res.ok) return;
        const parsed = parseInterviewCosts(await res.json());
        if (!cancelled) setInterviewCosts((prev) => ({ ...prev, ...parsed }));
      } catch {
        /* silent: cells stay "—" */
      }
    });
    return () => {
      cancelled = true;
    };
  }, [candidates, API_BASE_URL]);


  const handleRowsChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const value = e.target.value;

    if (value === "") {
      setRowsPerPage(0); // allow empty while typing
      return;
    }

    const num = Number(value);

    if (!isNaN(num)) {
      setRowsPerPage(num);
      setCurrentPage(1);
    }
  };
  /* ================= FILTER ================= */

  let filtered = candidates.filter((c) => {
    if (selectedJd && c.jdId !== selectedJd) {
      return false;
    }
    return (
      (c.name || "").toLowerCase().includes(search.toLowerCase()) ||
      (c.location || "").toLowerCase().includes(search.toLowerCase())
    );
  });

  if (minScore !== "") {
    filtered = filtered.filter(
      (c) => c.interviewScore >= minScore
    );
  }

  filtered = filtered.sort(
    (a, b) => b.interviewScore - a.interviewScore
  );

  if (topN !== "") filtered = filtered.slice(0, topN);

  if (topPercent !== "") {
    const count = Math.ceil(
      (topPercent / 100) * filtered.length
    );
    filtered = filtered.slice(0, count);
  }

  /* ================= PAGINATION ================= */

  const safeRowsPerPage = rowsPerPage || 1;
  const totalPages = Math.ceil(filtered.length / safeRowsPerPage);
  const startIndex = (currentPage - 1) * safeRowsPerPage;

  const currentResumes = filtered.slice(
    startIndex,
    startIndex + safeRowsPerPage
  );

  const changePage = (page: number) => {
    if (page < 1 || page > totalPages) return;
    setCurrentPage(page);
  };

  /* ================= SELECT ================= */

  const handleSelectAll = () => {
    const allIds = filtered.map((c) => c.id);

    const allSelected = allIds.every((id) =>
      selectedIds.includes(id)
    );

    if (allSelected) {
      setSelectedIds([]);
    } else {
      setSelectedIds(allIds);
    }
  };

  /* ================= UI ================= */

  return (
    <div className="schedule-page">
      <Navbar />

      <div className="schedule-header">
        <div className="left-actions">
          <div className="title">
            {isAdmin() && (
              <BulkDownloadMenu
                selectedIds={selectedIds}
                candidates={candidates.map((c): BulkCandidate => ({
                  id: c.id,
                  name: c.name,
                  resumeAvailable: c.resumeAvailable,
                  reportAvailable: c.reportAvailable,
                }))}
                pageType="evaluation"
                jobTitle={selectedJd ? (jdOptions.find((j) => j.id === selectedJd)?.name ?? "") : ""}
              />
            )}
            Evaluation
          </div>
        </div>

        <div className="right-actions">
          <select
            className="jd-filter-select"
            value={selectedJd}
            onChange={(e) => {
              setSelectedJd(e.target.value);
              setCurrentPage(1);
            }}
            aria-label="Filter by Job Description"
          >
            <option value="">All JDs</option>
            {jdOptions.map((jd) => (
              <option key={jd.id} value={jd.id}>
                {jd.name}
              </option>
            ))}
          </select>

          <div className="search-box">
            <input
              type="text"
              placeholder="Search by name or location"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setCurrentPage(1);
              }}
            />
            <FaSearch />
          </div>
          <div className="filter-wrapper" ref={filterRef}>
            <button
              className="filter-btn"
              onClick={(e) => {
                e.stopPropagation();
                setShowFilter(!showFilter);
              }}
            >
              Filter ⚙️
            </button>

            {showFilter && (
              <div className="filter-dropdown">
                <label>Top N</label>
                <input
                  type="number"
                  value={topN}
                  onChange={(e) => {
                    setTopN(e.target.value === "" ? "" : Number(e.target.value));
                    setTopPercent("");
                  }}
                />

                <label>Top N%</label>
                <input
                  type="number"
                  value={topPercent}
                  onChange={(e) => {
                    setTopPercent(e.target.value === "" ? "" : Number(e.target.value));
                    setTopN("");
                  }}
                />

                <label>Min Score %</label>
                <input
                  type="number"
                  value={minScore}
                  onChange={(e) =>
                    setMinScore(e.target.value === "" ? "" : Number(e.target.value))
                  }
                />

                <button
                  className="clear-btn"
                  onClick={() => {
                    setTopN("");
                    setTopPercent("");
                    setMinScore("");
                  }}
                >
                  Clear Filters
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="table-container">
        <table className="schedule-table">
          <thead>
            <tr>
              {isAdmin() && <th>
                <input
                  type="checkbox"
                  checked={
                    filtered.length > 0 &&
                    filtered.every((c) =>
                      selectedIds.includes(c.id)
                    )
                  }
                  onChange={handleSelectAll}
                />
              </th>}
              <th>Candidate</th>
              <th>Job Description</th>
              <th>Dates</th>
              <th>Interview Score</th>
              <th>Resume</th>
              {/* <th>Interview</th> */}
              <th>Interview Report</th>
              {isAdmin() && <th>Interview cost</th>}
            </tr>
          </thead>

          <tbody>
            {loading ? (
              <tr>
                <td colSpan={isAdmin() ? 8 : 6} style={{ textAlign: "center" }}>
                  Loading...
                </td>
              </tr>
            ) : currentResumes.length === 0 ? (
              <tr>
                <td colSpan={isAdmin() ? 8 : 6} style={{ textAlign: "center" }}>
                  No completed candidates found
                </td>
              </tr>
            ) : (
              currentResumes.map((c) => (
                <tr key={c.id}>
                  {isAdmin() && <td>
                    <input
                      type="checkbox"
                      checked={selectedIds.includes(c.id)}
                      onChange={() =>
                        setSelectedIds((prev) =>
                          prev.includes(c.id)
                            ? prev.filter((id) => id !== c.id)
                            : [...prev, c.id]
                        )
                      }
                    />
                  </td>}

                  <td>
                    <CandidateCell
                      name={c.name}
                      email={c.email}
                      mobile={c.mobile}
                      location={c.location}
                    />
                  </td>
                  <td>
                    <JdPill
                      role={c.role || c.jdName || "—"}
                      fullName={c.jdFilename || c.jdName || c.role}
                    />
                  </td>
                  <td>
                    <EventDates
                      events={[
                        { label: "Resume uploaded", value: c.resumeUploadedAt },
                        { label: "Interview scheduled", value: c.interviewScheduledAt },
                        { label: "Interviewed", value: c.interviewTakenAt, showTime: true },
                      ]}
                      variant="list"
                    />
                  </td>
                  <td style={{ color: "#2563eb", fontWeight: 600 }}>
                    {c.interviewScore}%
                  </td>

                  <td>
                    <SplitButton
                      onView={() => {
                        const viewerUrl = `https://docs.google.com/gview?url=${encodeURIComponent(
                          c.resumeUrl
                        )}&embedded=true`;
                        setSelectedPdf(viewerUrl);
                        setSelectedPdfTitle(`Resume: ${c.name}`);
                        setPdfDownloadAction(() => () => downloadResumeFile(c.id, c.name, c.resumeUrl));
                      }}
                      onDownload={() => downloadResumeFile(c.id, c.name, c.resumeUrl)}
                      downloadAriaLabel={`Download resume for ${c.name}`}
                    />
                  </td>

                  {/* <td>
                    <a
                      href={c.interviewLink}
                      target="_blank"
                      rel="noreferrer"
                    >
                      Join
                    </a>
                  </td> */}

                  <td>
                    <SplitButton
                      onView={() => {
                        const viewerUrl = `https://docs.google.com/gview?url=${encodeURIComponent(
                          c.reportUrl
                        )}&embedded=true`;
                        setSelectedPdf(viewerUrl);
                        setSelectedPdfTitle(`Interview Report: ${c.name}`);
                        setPdfDownloadAction(() => () => downloadInterviewReportFile(c.id, c.name, c.reportUrl));
                      }}
                      onDownload={() => downloadInterviewReportFile(c.id, c.name, c.reportUrl)}
                      downloadAriaLabel={`Download interview report for ${c.name}`}
                    />
                  </td>

                  {isAdmin() && (
                    <td style={{ whiteSpace: "nowrap" }}>
                      {interviewCosts[c.id]?.total != null
                        ? inrFormat.format(interviewCosts[c.id].total as number)
                        : "—"}
                      {(interviewCosts[c.id]?.sessions ?? 0) > 1 && (
                        <span style={{ marginLeft: 4, fontSize: 11, color: "#64748b" }}>
                          ({interviewCosts[c.id].sessions} sessions)
                        </span>
                      )}
                    </td>
                  )}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {selectedCandidate && (
        <InterviewReportDashboard
          data={{
            candidateData: selectedCandidate,
            overallResult:
              selectedCandidate.feedback.overallResult,
            technicalSkills:
              selectedCandidate.feedback.technicalSkills,
            softSkills:
              selectedCandidate.feedback.softSkills,
            interviewScore:
              selectedCandidate.interviewScore,
            technicalQualitative:
              selectedCandidate.feedback.technicalQualitative,

            softSkillsQualitative:
              selectedCandidate.feedback.softSkillsQualitative,
          }}
          onClose={() => setSelectedCandidate(null)}
        />
      )}

      {totalPages > 1 && (

        <div className="pagination">

          <div className="rows-input">
            Rows per page:
            <input
              type="number"
              value={rowsPerPage || ""}
              onChange={handleRowsChange}
              min="1"
            />
          </div>

          <button
            disabled={currentPage === 1}
            onClick={() => changePage(currentPage - 1)}
          >
            {"<"}
          </button>

          {Array.from({ length: totalPages }, (_, index) => (

            <button
              key={index}
              className={currentPage === index + 1 ? "active" : ""}
              onClick={() => changePage(index + 1)}
            >
              {index + 1}
            </button>

          ))}

          <button
            disabled={currentPage === totalPages}
            onClick={() => changePage(currentPage + 1)}
          >
            {">"}
          </button>

        </div>

      )}

      <PdfModal
        pdfUrl={selectedPdf}
        title={selectedPdfTitle}
        onClose={() => {
          setSelectedPdf(null);
          setSelectedPdfTitle("");
          setPdfDownloadAction(null);
        }}
        onDownload={pdfDownloadAction || undefined}
      />
    </div>
  );
};

export default Evaluation;