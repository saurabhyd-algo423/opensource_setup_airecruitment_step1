import React, { useState, useEffect, useRef } from "react";
import Navbar from "../Navbar/Navbar";
import PdfModal from "../Modals/Pdfmodal";
import SplitButton from "../SplitButton/SplitButton";
import {
  downloadResumeFile,
  downloadScreeningReportFile,
  downloadJdFile,
} from "../../utils/download";
import "./Selectedresume.scss";

import { useLocation, useNavigate, useParams } from "react-router-dom";
import { FaSearch } from "react-icons/fa";
import InterviewModal from "../Modals/InterviewModal";
import { toast } from "react-toastify";
import type { Avatar } from "./AvatarModal";
import AvatarModal from "./AvatarModal";
import CandidateCell from "../CandidateCell/CandidateCell";
import CandidateIdCell from "../CandidateIdCell/CandidateIdCell";
import EventDates from "../EventDates/EventDates";
import BulkDownloadMenu from "../BulkDownloadMenu/BulkDownloadMenu";
import type { BulkCandidate } from "../BulkDownloadMenu/BulkDownloadMenu";
import Lisa from "../../assets/Lisa.png";
import Max from "../../assets/max.png";
import Harry from "../../assets/Harry.png"
import Jeff from "../../assets/Jeff.png";
import Lori from "../../assets/Lori.png"
import Meg from "../../assets/Meg.png"
import { isAdmin } from "../../utils/pii";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL;

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ||
  "https://algo-recruitment-backend.niceflower-8d4e931c.eastus.azurecontainerapps.io";


/* TYPES */

interface Resume {
  id: string;
  name: string;
  email: string;
  phone: string;
  location: string;
  file: string;
  matchScore: number;
  experience: number;
  skills: string[];
  interviewLink: string;
  avatar?: Avatar;
  reportLink: string;
  resumeUploadedAt: string | null;

}

interface JD {
  id: number;
  name: string;
  file: string;
}

const SelectedResumes: React.FC = () => {

  /* NAVIGATION */

  const navigate = useNavigate();
  const location = useLocation();
  const jd = location.state as JD;
  const { jdId } = useParams();

  /* STATES */

  const [jdName, setJdName] = useState<string>(jd?.name || "");
  const [jdFile, setJdFile] = useState<string>(jd?.file || "");

  const [selectedPdf, setSelectedPdf] = useState<string | null>(null);
  const [selectedPdfTitle, setSelectedPdfTitle] = useState("");
  const [pdfDownloadAction, setPdfDownloadAction] = useState<(() => Promise<unknown> | void) | null>(null);
  const [resumes, setResumes] = useState<Resume[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [currentPage, setCurrentPage] = useState(1);
  const [rowsPerPage, setRowsPerPage] = useState(10); // default rows per page
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [showFilter, setShowFilter] = useState(false);
  const [showModal, setShowModal] = useState(false);
  const [selectedResume] = useState<Resume | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [avatarModalOpen, setAvatarModalOpen] = useState(false);
  const [activeResume, setActiveResume] = useState<Resume | null>(null);
  const [topN, setTopN] = useState<number | "">("");
  const [topPercent, setTopPercent] = useState<number | "">("");
  const [minScore, setMinScore] = useState<number | "">("");
  const [isDownloading, setIsDownloading] = useState(false);
  const [pdfLoading, setPdfLoading] = useState(false);
  const filterRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!jdId) return;
    if (jd?.name && jd?.file) {
      setJdName(jd.name);
      setJdFile(jd.file);
      return;
    }
    const fetchJd = async () => {
      const token = localStorage.getItem("token");
      if (!token) return;
      try {
        const res = await fetch(`${API_BASE_URL}/jd/${jdId}`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (res.ok) {
          const data = await res.json();
          const name = data.metadata?.title || data.metadata?.name || data.filename || jd?.name || "Job Description";
          setJdName(name);
          if (data.file_url) setJdFile(data.file_url);
        }
      } catch (err) {
        console.error("Failed to load JD details", err);
      }
    };
    fetchJd();
  }, [jdId, jd]);

  useEffect(() => {
    if (!jdId) return;
    if (jd?.name && jd?.file) {
      setJdName(jd.name);
      setJdFile(jd.file);
      return;
    }
    const fetchJd = async () => {
      const token = localStorage.getItem("token");
      if (!token) return;
      try {
        const res = await fetch(`${API_BASE_URL}/jd/${jdId}`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (res.ok) {
          const data = await res.json();
          const name = data.metadata?.title || data.metadata?.name || data.filename || jd?.name || "Job Description";
          setJdName(name);
          if (data.file_url) setJdFile(data.file_url);
        }
      } catch (err) {
        console.error("Failed to load JD details", err);
      }
    };
    fetchJd();
  }, [jdId, jd]);




  const handleSessionExpired = () => {
    localStorage.removeItem("token");

    toast.error("Session expired. Please login again.");

    setTimeout(() => {
      navigate("/");
    }, 1500); // give toast time to show
  };

  const isValidTeamsLink = (url: string) => {
    const regex = /^http:\/\/(teams\.microsoft\.com|teams\.live\.com)\/.+/;
    return regex.test(url);
  };


  const handleAvatarSubmit = async (avatar: Avatar) => {
    if (!isAdmin()) {
      toast.error("Only admins can select an avatar.");
      return;
    }
    if (!activeResume) return;

    const token = localStorage.getItem("token");

    if (!token) {
      handleSessionExpired();
      throw new Error("No token");
    }

    try {
      const response = await fetch(
        `${API_BASE_URL}/set-avatar/${activeResume.id}`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            avatar_character: avatar.name, // ✅ IMPORTANT
          }),
        }
      );

      const data = await response.json();

      if (response.status === 401) {
        handleSessionExpired();
        throw new Error("Unauthorized");
      }

      if (!response.ok) {
        throw new Error(data.detail || "Failed to set avatar");
      }

      // ✅ Update UI
      setResumes((prev) =>
        prev.map((r) =>
          r.id === activeResume.id
            ? { ...r, avatar } // store full avatar object
            : r
        )
      );

      toast.success("Avatar set successfully 🎭");

      // ✅ Close modal
      setAvatarModalOpen(false);
      setActiveResume(null);

    } catch (error: any) {
      if (error.message !== "Unauthorized") {
        toast.error(error.message);
      }
    }
  };

  const handleInterviewSubmit = async ({ link }: { link: string }) => {
    if (!selectedResume) return;

    const token = localStorage.getItem("token");

    if (!token) {
      handleSessionExpired();
      throw new Error("No token");
    }

    if (!link || !isValidTeamsLink(link)) {
      alert("Please enter a valid Microsoft Teams meeting link.");
      return;
    }

    try {
      setIsSubmitting(true); // START LOADING

      const response = await fetch(
        `${API_BASE_URL}/schedule-interview/${selectedResume.id}`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            interview_link: link || "",
          }),
        }
      );

      const data = await response.json();

      if (response.status === 401) {
        handleSessionExpired();
        throw new Error("Unauthorized");
      }

      if (!response.ok) {
        throw new Error(data.detail || "Failed to schedule interview");
      }

      // Update UI

      setResumes((prev) =>
        prev.filter((r) => r.id !== selectedResume.id)
      );


      // Close modal AFTER success 
      toast.success("Interview Link Added Successfully...");
      setShowModal(false);

    } catch (err: any) {
      if (err.message !== "Unauthorized") {
        toast.error(err.message);
      }

    } finally {
      setIsSubmitting(false); // STOP LOADING
    }
  };


  const handleRejectAll = async () => {
    if (!isAdmin()) {
      toast.error("Only admins can reject candidates.");
      return;
    }
    // ✅ No selection check
    if (selectedIds.length === 0) {
      toast.error("No candidates selected");
      return;
    }

    // ✅ Auth check
    const token = localStorage.getItem("token");

    if (!token) {
      handleSessionExpired();
      throw new Error("No token");
    }

    // ✅ Confirmation
    const confirmReject = window.confirm(
      `Reject ${selectedIds.length} selected candidate(s)?`
    );

    if (!confirmReject) return;

    try {
      const response = await fetch(
        `${API_BASE_URL}/reject-candidates`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            resume_ids: selectedIds, // ✅ correct body format
          }),
        }
      );

      const data = await response.json();

      if (response.status === 401) {
        handleSessionExpired();
        throw new Error("Unauthorized");
      }
      // ✅ Handle API error
      if (!response.ok) {
        throw new Error(data.detail || "Reject failed");
      }

      // ✅ Extract failed IDs (if any)
      const failedIds =
        data.failed_ids?.map((item: any) => item.id) || [];

      // ✅ Update UI (remove ONLY successful ones)
      setResumes((prev) =>
        prev.filter(
          (resume) =>
            !selectedIds.includes(resume.id) || failedIds.includes(resume.id)
        )
      );

      // ✅ Clear selection
      setSelectedIds([]);

      // ✅ Success message
      toast.success(data.message || "Candidates rejected");

      // ⚠️ Partial failure handling
      if (data.failed_count > 0) {
        toast.warning(
          `${data.failed_count} failed out of ${data.total_processed}`
        );
        console.warn("Failed IDs:", data.failed_ids);
      }

    } catch (err: any) {
      if (err.message !== "Unauthorized") {
        toast.error(err.message);
      }
    }
  };

  /* FETCH MATCHED RESUMES */

  const handleDownloadAll = async (resumeIds: string[]) => {
    try {
      setIsDownloading(true);
      const token = localStorage.getItem("token");

      const res = await fetch(`${API_BASE_URL}/download-resumes`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify(resumeIds),
      });

      // 🚨 handle session expiry
      if (res.status === 401) {
        localStorage.removeItem("token");
        window.location.href = "/";
        return;
      }

      if (!res.ok) {
        throw new Error("Download failed");
      }

      // 📦 get file
      const blob = await res.blob();

      // 🔍 detect file type
      const contentType = res.headers.get("Content-Type");

      let fileName = "resumes";
      console.log(contentType);
      if (resumeIds.length === 1) {
        // single file
        if (contentType?.includes("pdf")) fileName += ".pdf";
        else if (contentType?.includes("word")) fileName += ".docx";
        else fileName += ".pdf";
      } else {
        // multiple → zip
        fileName += ".zip";
      }

      // 📄 download
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement("a");

      link.href = url;
      link.setAttribute("download", fileName);

      document.body.appendChild(link);
      link.click();

      link.remove();
      window.URL.revokeObjectURL(url);
      setIsDownloading(false);
      toast.success("Resume Downloaded Successfully.");

    } catch (err) {
      setIsDownloading(false);
      toast.error("Error while downloading...");
      console.error("Download error:", err);
    }
  };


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

  const handleSelectAll = () => {
    const currentIds = currentResumes.map((r) => r.id);

    const allSelected = currentIds.every((id) =>
      selectedIds.includes(id)
    );

    if (allSelected) {
      // ❌ Unselect all
      setSelectedIds((prev) =>
        prev.filter((id) => !currentIds.includes(id))
      );
    } else {
      // Select all
      setSelectedIds((prev) => [
        ...new Set([...prev, ...currentIds]),
      ]);
    }
  };

  const handleScheduleInterview = async (
    resumeId: string,
    candidateName: string
  ) => {
    if (!isAdmin()) {
      toast.error("Only admins can schedule interviews.");
      return;
    }
    if (!resumeId) return;

    const token = localStorage.getItem("token");

    if (!token) {
      handleSessionExpired();
      throw new Error("No token");
    }

    try {
      const response = await fetch(
        `${API_BASE_URL}/schedule-interview/${resumeId}`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      const data = await response.json();

      if (response.status === 401) {
        handleSessionExpired();
        throw new Error("Unauthorized");
      }

      if (!response.ok) {
        throw new Error(
          data.detail || "Failed to schedule interview"
        );
      }

      // ✅ Success message
      toast.success(
        `${candidateName} interview scheduled successfully`
      );

      // ✅ Remove candidate after 200ms
      setTimeout(() => {
        setResumes((prev) =>
          prev.filter((r) => r.id !== resumeId)
        );
      }, 200);

    } catch (err: any) {
      if (err.message !== "Unauthorized") {
        toast.error(err.message);
      }
    }
  };
  const handleCopy = (id: string) => {
    navigator.clipboard.writeText(id);
    toast.success("Candidate ID copied!");
  };

  useEffect(() => {
    const fetchMatchedResumes = async () => {
      if (!jdId) return;

      const token = localStorage.getItem("token");

      if (!token) {
        handleSessionExpired();
        throw new Error("No token");
      }

      try {
        setLoading(true);

        const response = await fetch(
          `${API_BASE_URL}/select-resumes/${jdId}`,
          {
            method: "POST",
            headers: {
              Authorization: `Bearer ${token}`,
            },
          }
        );

        const data = await response.json();

        if (response.status === 401) {
          handleSessionExpired();
          throw new Error("Unauthorized");
        }

        if (!response.ok) {
          throw new Error(data.detail || "Failed to fetch resumes");
        }

        const formattedResumes: Resume[] = data.matches.map((match: any) => {
          const avatarCharacter = match.avatar?.avatar_character?.trim();

          // 🔥 Direct mapping using value
          let avatarImg = Lisa; // default fallback

          if (avatarCharacter === "Max") avatarImg = Max;
          else if (avatarCharacter === "Lisa") avatarImg = Lisa;
          else if (avatarCharacter === "Harry") avatarImg = Harry;
          else if (avatarCharacter === "Jeff") avatarImg = Jeff;
          else if (avatarCharacter === "Lori") avatarImg = Lori;
          else if (avatarCharacter === "Meg") avatarImg = Meg;


          return {
            id: match.resume_id,

            name: match.candidate_info?.name || "N/A",
            email: match.candidate_info?.email || "N/A",
            phone: match.candidate_info?.phone || "N/A",
            location: match.candidate_info?.location || "N/A",
            resumeUploadedAt: match.resume_uploaded_at || null,

            file: match.pdf_url,
            reportLink: match.screening_report_url,

            matchScore:
              match.match_details.overall_score / 100,

            experience:
              match.candidate_info?.total_experience_years ?? 0,

            skills: match.candidate_info?.skills ?? [],

            interviewLink: match.interview_link ?? "",

            avatar: avatarCharacter
              ? {
                id: avatarCharacter,
                name: avatarCharacter,
                img: avatarImg,
              }
              : undefined,
          };
        });

        if (data.job_description) {
          const extractedTitle = data.job_description.title || data.job_description.name;
          if (extractedTitle) {
            setJdName((prev) => prev || extractedTitle);
          }
        }

        setResumes(formattedResumes);

      } catch (err: any) {
        if (err.message !== "Unauthorized") {
          toast.error(err.message);
        }
      } finally {
        setLoading(false);
      }
    };

    fetchMatchedResumes();
  }, [jdId, navigate]);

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

  /* SEARCH */

  let filteredResumes = resumes.filter((resume) =>
    (resume.name || "").toLowerCase().includes(search.toLowerCase()) ||
    (resume.location || "").toLowerCase().includes(search.toLowerCase())
  );

  // Min Score
  if (minScore !== "") {
    filteredResumes = filteredResumes.filter(
      (r) => r.matchScore * 100 >= Number(minScore)
    );
  }

  // Sort by score
  filteredResumes = [...filteredResumes].sort(
    (a, b) => b.matchScore - a.matchScore
  );

  // Top N
  if (topN !== "") {
    filteredResumes = filteredResumes.slice(0, Number(topN));
  }

  // Top %
  if (topPercent !== "") {
    const count = Math.ceil(
      (Number(topPercent) / 100) * filteredResumes.length
    );
    filteredResumes = filteredResumes.slice(0, count);
  }


  /* PAGINATION */

  const safeRowsPerPage = rowsPerPage || 1;

  const totalPages = Math.ceil(filteredResumes.length / safeRowsPerPage);

  const startIndex = (currentPage - 1) * safeRowsPerPage;

  const currentResumes = filteredResumes.slice(
    startIndex,
    startIndex + safeRowsPerPage
  );
  const changePage = (page: number) => {

    if (page < 1 || page > totalPages) return;

    setCurrentPage(page);

  };

  const handleViewJd = async () => {
    let fileUrl = jdFile;
    let name = jdName || "Job Description";

    if (!fileUrl && jdId) {
      const token = localStorage.getItem("token");
      if (token) {
        try {
          const res = await fetch(`${API_BASE_URL}/jd/${jdId}`, {
            headers: { Authorization: `Bearer ${token}` },
          });
          if (res.ok) {
            const data = await res.json();
            if (data.file_url) {
              fileUrl = data.file_url;
              setJdFile(fileUrl);
            }
            if (data.metadata?.title || data.metadata?.name) {
              name = data.metadata.title || data.metadata.name;
              setJdName(name);
            }
          }
        } catch (err) {
          console.error("Error fetching JD file", err);
        }
      }
    }

    if (!fileUrl) {
      toast.error("JD file not available");
      return;
    }

    const viewerUrl = `https://docs.google.com/gview?url=${encodeURIComponent(
      fileUrl
    )}&embedded=true`;

    setSelectedPdf(viewerUrl);
    setSelectedPdfTitle(`Job Description: ${name}`);
    setPdfDownloadAction(() => () => downloadJdFile(jdId || String(jd?.id || ""), name, fileUrl));
  };

  return (

    <div className="selected-resumes-page">

      <Navbar />

      {/* HEADER */}

      <div className="selected-header">

        {/* LEFT */}
        <div className="title">
          {isAdmin() && (
            <BulkDownloadMenu
              selectedIds={selectedIds}
              candidates={resumes.map((r): BulkCandidate => ({
                id: r.id,
                name: r.name,
                resumeAvailable: Boolean(r.file),
                reportAvailable: Boolean(r.reportLink),
              }))}
              pageType="screening"
              jobTitle={jdName}
            />
          )}

          {isAdmin() && <button
            className={`bulk-reject-btn ${selectedIds.length === 0 ? "disabled" : "active"
              }`}
            onClick={handleRejectAll}
            disabled={selectedIds.length === 0}
          >
            Reject Selected ({selectedIds.length})
          </button>}

          {/* INLINE JD BOX */}
          <div className="screening-jd-inline-box">
            <span className="sijb-label">Job Description</span>
            <span
              className="sijb-role"
              title={jdName || "Job Description"}
            >
              {jdName || "Job Description"}
            </span>
            <button
              type="button"
              className="sijb-view-btn"
              onClick={handleViewJd}
            >
              View JD
            </button>
          </div>

          <span className="title-text">
            All resumes after screening are displayed below
          </span>
        </div>

        {/* RIGHT */}
        <div className="right-section">

          <div className="search-box">
            <input
              type="text"
              placeholder="Search resume by name or Location"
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

      {/* TABLE */}

      {loading ? (
        <div className="loader-container">
          <div className="loader"></div>

          <p>Analyzing resumes...</p>
        </div>


      ) : (

        <div className="table-grid-1">

          <table className="resume-table">

            <thead>

              <tr>
                {isAdmin() && <th>
                  <input
                    type="checkbox"
                    checked={
                      currentResumes.length > 0 &&
                      currentResumes.every((r) =>
                        selectedIds.includes(r.id)
                      )
                    }
                    onChange={handleSelectAll}
                  />
                </th>}
                <th>Candidate Id</th>
                <th>Candidate</th>
                <th>Uploaded On</th>
                <th>Resume Score</th>
                <th>Resume</th>
                {isAdmin() && <th>Select Avatar</th>}
                {isAdmin() && <th>Schedule Interview</th>}
                <th>Screening Report</th>
              </tr>
            </thead>

            <tbody>

              {currentResumes.length > 0 ? currentResumes.map((resume, index) => (

                <tr key={index}>
                  {isAdmin() && <td>
                    <input
                      type="checkbox"
                      checked={selectedIds.includes(resume.id)}
                      onChange={() => {
                        setSelectedIds((prev) =>
                          prev.includes(resume.id)
                            ? prev.filter((id) => id !== resume.id)
                            : [...prev, resume.id]
                        );
                      }}
                    />
                  </td>}

                  <td>
                    <CandidateIdCell
                      id={resume.id}
                      onCopy={() => handleCopy(resume.id)}
                    />
                  </td>
                  <td>
                    <CandidateCell
                      name={resume.name}
                      email={resume.email}
                      mobile={resume.phone}
                      location={resume.location}
                    />
                  </td>
                  <td>
                    <EventDates events={[{ value: resume.resumeUploadedAt }]} variant="cell" />
                  </td>

                  <td
                    style={{
                      fontWeight: "bold",
                    }}
                  >
                    {(resume.matchScore * 100).toFixed(1)}%
                  </td>

                  <td>
                    <SplitButton
                      onView={() => {
                        const viewerUrl = `https://docs.google.com/gview?url=${encodeURIComponent(
                          resume.file
                        )}&embedded=true`;
                        setSelectedPdf(viewerUrl);
                        setSelectedPdfTitle(`Resume: ${resume.name}`);
                        setPdfDownloadAction(
                          () => () => downloadResumeFile(resume.id, resume.name, resume.file)
                        );
                      }}
                      onDownload={() => downloadResumeFile(resume.id, resume.name, resume.file)}
                      downloadAriaLabel={`Download resume for ${resume.name}`}
                    />
                  </td>

                  {isAdmin() && <td>
                    <img
                      src={resume.avatar?.img}
                      alt="avatar"
                      className="avatar-passport"
                      onClick={() => {
                        setActiveResume(resume);
                        setAvatarModalOpen(true);
                      }}
                    />
                  </td>}
                  {isAdmin() && <td>

                    <button
                      className="done-btn"
                      onClick={() => handleScheduleInterview(resume.id, resume.name)}
                    >
                      Schedule

                    </button>

                  </td>}
                  <td>
                    <SplitButton
                      onView={() => {
                        const viewerUrl = `https://docs.google.com/gview?url=${encodeURIComponent(
                          resume.reportLink
                        )}&embedded=true`;
                        setSelectedPdf(viewerUrl);
                        setSelectedPdfTitle(`Screening Report: ${resume.name}`);
                        setPdfDownloadAction(
                          () => () => downloadScreeningReportFile(resume.id, resume.name, resume.reportLink)
                        );
                      }}
                      onDownload={() => downloadScreeningReportFile(resume.id, resume.name, resume.reportLink)}
                      downloadAriaLabel={`Download screening report for ${resume.name}`}
                    />
                  </td>

                </tr>

              )) : (
                <tr>
                  <td colSpan={isAdmin() ? 9 : 6} style={{ textAlign: "center" }}>
                    No candidates found
                  </td>
                </tr>
              )}

            </tbody>

          </table>

        </div>

      )}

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

      {/* PDF MODAL */}

      <PdfModal
        pdfUrl={selectedPdf}
        onClose={() => setSelectedPdf(null)}
        isLoading={pdfLoading}
        onError={() => {
          setPdfLoading(false);
        }}
      />

      <PdfModal
        pdfUrl={selectedPdf}
        onClose={() => setSelectedPdf(null)}
        isLoading={pdfLoading}
        onError={() => {
          setPdfLoading(false);
        }}
        title={selectedPdfTitle}
        onClose={() => {
          setSelectedPdf(null);
          setSelectedPdfTitle("");
          setPdfDownloadAction(null);
          setPdfLoading(false);
        }}
        onDownload={pdfDownloadAction || undefined}
        isLoading={pdfLoading}
        onError={() => {
          setPdfLoading(false);
        }}
      />
      <InterviewModal
        isOpen={showModal}
        onClose={() => setShowModal(false)}
        onSubmit={handleInterviewSubmit}
        isSubmitting={isSubmitting}   // 👈 ADD THIS
        initialData={
          selectedResume?.interviewLink
            ? { link: selectedResume.interviewLink }
            : undefined
        }
      />

      <AvatarModal
        isOpen={avatarModalOpen}
        onClose={() => {
          setAvatarModalOpen(false);
          setActiveResume(null);
        }}
        onSubmit={handleAvatarSubmit}
      />
    </div>

  );

};

export default SelectedResumes;