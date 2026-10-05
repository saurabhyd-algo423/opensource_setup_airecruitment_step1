import React, { useState, useEffect } from "react";
import { FaSearch } from "react-icons/fa";
import "./ScheduledInterviews.scss";
import Navbar from "../Navbar/Navbar";
import { useNavigate } from "react-router-dom";
import PdfModal from "../Modals/Pdfmodal";
import SplitButton from "../SplitButton/SplitButton";
import { downloadResumeFile } from "../../utils/download";
import InterviewModal from "../Modals/InterviewModal";
import InterviewEmailModal from "../InterviewEmailModal/InterviewEmailModal";
import { toast } from "react-toastify";
import { isAdmin } from "../../utils/pii";
import CandidateCell from "../CandidateCell/CandidateCell";
import CandidateIdCell from "../CandidateIdCell/CandidateIdCell";
import EventDates from "../EventDates/EventDates";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ||
  "https://algo-recruitment-backend.niceflower-8d4e931c.eastus.azurecontainerapps.io";

interface Candidate {
  id: string;
  name: string;
  email: string;
  phone: string;
  location: string;
  file: string;
  interviewLink: string;
  role: string;   // job role/title from the JD this resume was matched against
  resumeUploadedAt: string | null;
  interviewScheduledAt: string | null;
}

const ScheduledInterviews: React.FC = () => {
  const [search, setSearch] = useState("");
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectedPdf, setSelectedPdf] = useState<string | null>(null);
  const [selectedPdfTitle, setSelectedPdfTitle] = useState("");
  const [pdfDownloadAction, setPdfDownloadAction] = useState<(() => Promise<unknown> | void) | null>(null);
  const [showModal, setShowModal] = useState(false);
  const [selectedCandidate] = useState<Candidate | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [currentPage, setCurrentPage] = useState(1);
  const [rowsPerPage, setRowsPerPage] = useState(10);

  // ── email modal — pass the full candidate object, not just the ID ──
  const [emailModalOpen, setEmailModalOpen] = useState(false);
  const [emailCandidate, setEmailCandidate] = useState<Candidate | null>(null);

  const navigate = useNavigate();

  /* ================= SESSION ================= */
  const handleSessionExpired = () => {
    localStorage.removeItem("token");
    toast.error("Session expired. Please login again.");
    setTimeout(() => navigate("/"), 1500);
  };

  /* ================= UPDATE INTERVIEW LINK ================= */
  const handleUpdateSubmit = async ({ link }: { link: string }) => {
    if (!isAdmin()) {
      toast.error("Only admins can update interview links.");
      return;
    }
    if (!selectedCandidate) return;
    const token = localStorage.getItem("token");
    if (!token) { handleSessionExpired(); throw new Error("No token"); }
    try {
      setIsSubmitting(true);
      const response = await fetch(
        `https://algo-recruitment-backend.niceflower-8d4e931c.eastus.azurecontainerapps.io/schedule-interview/${selectedCandidate.id}`,
        {
          method: "POST",
          headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
          body: JSON.stringify({ interview_link: link || "" }),
        }
      );
      const data = await response.json();
      if (response.status === 401) { handleSessionExpired(); throw new Error("Unauthorized"); }
      if (!response.ok) throw new Error(data.detail || "Failed to update interview link");
      setCandidates((prev) =>
        prev.map((c) => c.id === selectedCandidate.id ? { ...c, interviewLink: link } : c)
      );
      toast.success("Interview Link Updated Successfully...");
      setShowModal(false);
    } catch (err: any) {
      if (err.message !== "Unauthorized") toast.error(err.message);
    } finally {
      setIsSubmitting(false);
    }
  };

  /* ================= FETCH SCHEDULED RESUMES ================= */
  useEffect(() => {
    const fetchResumes = async () => {
      const token = localStorage.getItem("token");
      if (!token) { handleSessionExpired(); return; }
      try {
        setLoading(true);
        const response = await fetch(
          `${API_BASE_URL}/resumes/scheduled`,
          { method: "GET", headers: { Authorization: `Bearer ${token}` } }
        );
        const data = await response.json();
        if (response.status === 401) { handleSessionExpired(); return; }
        if (!response.ok) throw new Error(data.detail || "Failed to fetch resumes");
        const formattedCandidates: Candidate[] = data.resumes.map((resume: any) => ({
          id: resume.id,
          name: resume.candidate_name || "N/A",
          email: resume.metadata?.extracted_data?.contact?.email || "",
          phone: resume.metadata?.extracted_data?.contact?.phone || "N/A",
          location: resume.metadata?.extracted_data?.contact?.location || "N/A",
          file: resume.file_url,
          interviewLink: resume.interview_link || "",
          role: resume.job_role || "",
          resumeUploadedAt: resume.resume_uploaded_at || null,
          interviewScheduledAt: resume.interview_scheduled_at || null,
        }));
        setCandidates(formattedCandidates);
      } catch (err: any) {
        if (err.message !== "Unauthorized") toast.error(err.message);
      } finally {
        setLoading(false);
      }
    };
    fetchResumes();
  }, [navigate]);

  /* ================= SEARCH ================= */
  const filtered = candidates.filter(
    (c) =>
      c.name.toLowerCase().includes(search.toLowerCase()) ||
      c.location.toLowerCase().includes(search.toLowerCase())
  );

  /* ================= CANCEL ================= */
  const handleCancel = async (id: string) => {
    if (!isAdmin()) {
      toast.error("Only admins can cancel interviews.");
      return;
    }
    if (!window.confirm("Cancel interview?")) return;
    const token = localStorage.getItem("token");
    if (!token) { handleSessionExpired(); return; }
    try {
      setLoading(true);
      const response = await fetch(
        `https://algo-recruitment-backend.niceflower-8d4e931c.eastus.azurecontainerapps.io/cancel-interview/${id}`,
        { method: "POST", headers: { Authorization: `Bearer ${token}` } }
      );
      const data = await response.json();
      if (response.status === 401) { handleSessionExpired(); return; }
      if (!response.ok) throw new Error(data.detail || "Failed to cancel interview");
      setCandidates((prev) => prev.filter((c) => c.id !== id));
      toast.success(data.message || "Interview cancelled successfully.");
    } catch (err: any) {
      if (err.message !== "Unauthorized") toast.error(err.message);
    } finally {
      setLoading(false);
    }
  };

  /* ================= HELPERS ================= */
  const handleCopy = (id: string, msg: string) => {
    navigator.clipboard.writeText(id);
    toast.success(msg);
  };

  const handleRowsChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const value = e.target.value;
    if (value === "") { setRowsPerPage(0); return; }
    const num = Number(value);
    if (!isNaN(num)) { setRowsPerPage(num); setCurrentPage(1); }
  };

  /* ================= PAGINATION ================= */
  const safeRowsPerPage = rowsPerPage || 1;
  const totalPages = Math.ceil(filtered.length / safeRowsPerPage);
  const startIndex = (currentPage - 1) * safeRowsPerPage;
  const currentResumes = filtered.slice(startIndex, startIndex + safeRowsPerPage);
  const changePage = (page: number) => {
    if (page < 1 || page > totalPages) return;
    setCurrentPage(page);
  };

  /* ================= OPEN EMAIL MODAL ================= */
  const handleNotifyCandidate = (candidate: Candidate) => {
    setEmailCandidate(candidate);
    setEmailModalOpen(true);
  };

  /* ================= UI ================= */
  return (
    <div className="schedule-page">
      <Navbar />

      <div className="schedule-header">
        <div className="title">Scheduled Interviews</div>
        <div className="search-box">
          <input
            type="text"
            placeholder="Search by name or location"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <FaSearch />
        </div>
      </div>

      <div className="table-container">
        <table className="schedule-table">
          <thead>
            <tr>
              <th>Candidate Id</th>
              <th>Candidate</th>
              <th>Dates</th>
              <th>Resume</th>
              {isAdmin() && <th>Notify Candidate</th>}
              {isAdmin() && <th>Cancel Interview</th>}
            </tr>
          </thead>

          <tbody>
            {loading ? (
              <tr>
                <td colSpan={isAdmin() ? 6 : 4} style={{ textAlign: "center" }}>Loading...</td>
              </tr>
            ) : currentResumes.length > 0 ? (
              currentResumes.map((c) => (
                <tr key={c.id}>
                  <td>
                    <CandidateIdCell
                      id={c.id}
                      onCopy={() => handleCopy(c.id, "Candidate Id Copied")}
                    />
                  </td>
                  <td>
                    <CandidateCell
                      name={c.name}
                      email={c.email}
                      mobile={c.phone}
                      location={c.location}
                    />
                  </td>
                  <td>
                    <EventDates
                      events={[
                        { label: "Resume uploaded", value: c.resumeUploadedAt },
                        { label: "Interview scheduled", value: c.interviewScheduledAt },
                      ]}
                      variant="list"
                    />
                  </td>
                  <td>
                    <SplitButton
                      onView={() => {
                        const viewerUrl = `https://docs.google.com/gview?url=${encodeURIComponent(c.file)}&embedded=true`;
                        setSelectedPdf(viewerUrl);
                        setSelectedPdfTitle(`Resume: ${c.name}`);
                        setPdfDownloadAction(() => () => downloadResumeFile(c.id, c.name, c.file));
                      }}
                      onDownload={() => downloadResumeFile(c.id, c.name, c.file)}
                      downloadAriaLabel={`Download resume for ${c.name}`}
                    />
                  </td>
                  {isAdmin() && (
                    <td>
                      <button
                        className="notify-btn"
                        onClick={() => handleNotifyCandidate(c)}
                      >
                        Notify
                      </button>
                    </td>
                  )}
                  {isAdmin() && (
                    <td>
                      <button
                        className="cancel-btn"
                        onClick={() => handleCancel(c.id)}
                      >
                        Cancel
                      </button>
                    </td>
                  )}
                </tr>
              ))
            ) : (
              <tr>
                <td colSpan={isAdmin() ? 6 : 4} style={{ textAlign: "center" }}>No interviews found</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <InterviewModal
        isOpen={showModal}
        onClose={() => setShowModal(false)}
        onSubmit={handleUpdateSubmit}
        isSubmitting={isSubmitting}
        initialData={
          selectedCandidate?.interviewLink
            ? { link: selectedCandidate.interviewLink }
            : undefined
        }
      />

      {/* ── Interview Notification Email Modal ── */}
      <InterviewEmailModal
        isOpen={emailModalOpen}
        candidate={emailCandidate}
        onClose={() => { setEmailModalOpen(false); setEmailCandidate(null); }}
        onSent={() => toast.success("Interview notification sent to candidate!")}
      />

      {/* PAGINATION */}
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
          <button disabled={currentPage === 1} onClick={() => changePage(currentPage - 1)}>{"<"}</button>
          {Array.from({ length: totalPages }, (_, index) => (
            <button
              key={index}
              className={currentPage === index + 1 ? "active" : ""}
              onClick={() => changePage(index + 1)}
            >
              {index + 1}
            </button>
          ))}
          <button disabled={currentPage === totalPages} onClick={() => changePage(currentPage + 1)}>{">"}</button>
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

export default ScheduledInterviews;