import React, { useState, useEffect } from "react";
import "../Style/jd.scss";
import { FaSearch } from "react-icons/fa";
import KebabMenu from "../KebabMenu/KebabMenu";
import Navbar from "../Navbar/Navbar";
import PdfModal from "../Modals/Pdfmodal";
import { downloadResumeFile } from "../../utils/download";
import { toast } from "react-toastify";
import { useRef } from "react";
import { useNavigate } from "react-router-dom";
import { isAdmin } from "../../utils/pii";
import EventDates from "../EventDates/EventDates";
import FileIcon from "../FileIcon/FileIcon";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ||
  "https://algo-recruitment-backend.niceflower-8d4e931c.eastus.azurecontainerapps.io";

interface Resume {
  id: string;
  name: string;
  file: string;
  jd_id: string;
  originalFile: string;
  resumeUploadedAt: string | null;
}

interface JD {
  id: string;
  filename: string;
}


const Resumes: React.FC = () => {
  const [showFilterDropdown, setShowFilterDropdown] = useState(false);
  const [filterSearch, setFilterSearch] = useState("");
  const [jdSearch, setJdSearch] = useState("");
  const [resumes, setResumes] = useState<Resume[]>([]);
  const [search, setSearch] = useState("");
  const [currentPage, setCurrentPage] = useState(1);
  const [animate, setAnimate] = useState(false);
  const [selectedPdf, setSelectedPdf] = useState<string | null>(null);
  const [selectedPdfTitle, setSelectedPdfTitle] = useState("");
  const [pdfDownloadAction, setPdfDownloadAction] = useState<(() => Promise<unknown> | void) | null>(null);
  const [fetchLoading, setFetchLoading] = useState<boolean>(true);
  const [showProgressModal, setShowProgressModal] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [deleteProgress, setDeleteProgress] = useState(0);
  const [showUploadDropdown, setShowUploadDropdown] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [totalFiles, setTotalFiles] = useState(0);
  const [completedCount, setCompletedCount] = useState(0);

  const [jds, setJds] = useState<JD[]>([]);
  const [filterJd, setFilterJd] = useState<string>("");   // for filtering
  const [uploadJd, setUploadJd] = useState<string>("");
  const navigate = useNavigate();

  const [progressData, setProgressData] = useState<
    Record<string, {
      filename: string;
      progress: number;
      stage: string;
      error: string | null;
    }>
  >({});

  const itemsPerPage = 14;


  const handleSessionExpired = () => {
    localStorage.removeItem("token");

    toast.error("Session expired. Please login again.");

    setTimeout(() => {
      navigate("/");
    }, 1500); // give toast time to show
  };

  useEffect(() => {
    const fetchJDs = async () => {
      const token = localStorage.getItem("token");

      try {
        const res = await fetch(`${API_BASE_URL}/jds`, {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        });

        const data = await res.json();

        if (res.status === 401) {
          handleSessionExpired();
          throw new Error("Unauthorized");
        }

        if (!res.ok) throw new Error(data.detail);

        setJds(data.jds);
        console.log(data.jds);
        // filterJd stays "" (All JDs) — resumes are fetched below

      } catch (err: any) {
        if (err.message !== "Unauthorized") {
          toast.error(err.message);
        }
      }
    };

    fetchJDs();
  }, []);

  useEffect(() => {
    const progressValues = Object.values(progressData);

    const allDone =
      progressValues.length > 0 &&
      progressValues.every(
        (f) => f.stage === "completed" || f.stage === "failed"
      );

    if (allDone) {
      // ⏱ keep progress bar visible for 3 sec
      const timer = setTimeout(() => {
        setShowProgressModal(true);

        // optional: refresh page

      }, 5000);
      setShowProgressModal(false)
      window.location.reload();
      return () => clearTimeout(timer); // cleanup
    }
  }, [progressData]);

  /* ---------------- FETCH RESUMES ---------------- */
  useEffect(() => {
    const fetchResumesByJd = async () => {
      const token = localStorage.getItem("token");
      setFetchLoading(true);

      const mapItem = (item: any): Resume => ({
        id: item.id,
        name:
          item.metadata?.candidate_name ||
          item.metadata?.name ||
          item.filename ||
          "Unknown",
        file: item.file_url,
        jd_id: item.jd_id,
        originalFile: item.metadata?.source_file || "",
        resumeUploadedAt: item.resume_uploaded_at || null,
      });

      try {
        if (!filterJd) {
          // ── All JDs: fetch every JD in parallel ──
          if (jds.length === 0) {
            // JDs haven't loaded yet; wait for the next effect run
            setFetchLoading(false);
            return;
          }
          const results = await Promise.allSettled(
            jds.map((jd) =>
              fetch(`${API_BASE_URL}/resumes/by-jd/${jd.id}`, {
                headers: { Authorization: `Bearer ${token}` },
              }).then(async (res) => {
                if (res.status === 401) {
                  handleSessionExpired();
                  throw new Error("Unauthorized");
                }
                if (!res.ok) return [];
                const d = await res.json();
                return (d.resumes || []).map(mapItem);
              })
            )
          );
          const merged: Resume[] = [];
          const seen = new Set<string>();
          for (const r of results) {
            if (r.status === "fulfilled") {
              for (const resume of r.value) {
                if (!seen.has(resume.id)) {
                  seen.add(resume.id);
                  merged.push(resume);
                }
              }
            }
          }
          setResumes(merged);
        } else {
          // ── Specific JD ──
          const response = await fetch(
            `${API_BASE_URL}/resumes/by-jd/${filterJd}`,
            {
              headers: {
                Authorization: `Bearer ${token}`,
              },
            }
          );

          if (response.status === 401) {
            handleSessionExpired();
            throw new Error("Unauthorized");
          }

          if (!response.ok) {
            const data = await response.json();
            throw new Error(data.detail || "Failed to fetch resumes");
          }

          const data = await response.json();
          setResumes((data.resumes || []).map(mapItem));
        }
      } catch (err: any) {
        if (err.message !== "Unauthorized") {
          toast.error(err.message);
          setResumes([]);
        }
      } finally {
        setFetchLoading(false);
      }
    };

    fetchResumesByJd();
  }, [filterJd, jds]); // re-run when jds list loads or filter changes




  useEffect(() => {
    if (totalFiles > 0 && completedCount === totalFiles) {
      // alert(`All ${totalFiles} Resumes Uploaded Successfully`);
      setShowProgressModal(false);
    }
  }, [completedCount, totalFiles]);


  const filteredFilterJds = jds.filter((jd) =>
    jd.filename.toLowerCase().includes(filterSearch.toLowerCase())
  );

  const filteredJds = jds.filter((jd) =>
    jd.filename.toLowerCase().includes(jdSearch.toLowerCase())
  );
  /* ---------------- FILTER + PAGINATION ---------------- */
  const filteredResumes = resumes.filter((resume) =>
    resume.name.toLowerCase().includes(search.toLowerCase())
  );

  const totalPages = Math.ceil(filteredResumes.length / itemsPerPage);
  const startIndex = (currentPage - 1) * itemsPerPage;
  const currentResumes = filteredResumes.slice(
    startIndex,
    startIndex + itemsPerPage
  );

  const changePage = (page: number) => {
    if (page === currentPage || page < 1 || page > totalPages) return;

    setAnimate(true);
    setTimeout(() => {
      setCurrentPage(page);
      setAnimate(false);
    }, 300);
  };

  /* ---------------- WEBSOCKET ---------------- */
  const connectWebSocket = (taskId: string) => {
    const wsUrl = API_BASE_URL.replace(/^http/, "ws");
    const ws = new WebSocket(`${wsUrl}/ws/task/${taskId}`);

    ws.onmessage = (event) => {
      const data = JSON.parse(event.data);

      setProgressData((prev) => ({
        ...prev,
        [data.file_id]: data,
      }));

      if (data.stage === "completed" || data.stage === "failed") {
        setCompletedCount((prev) => {
          const newCount = prev + 1;
          return newCount;
        });
      }

      if (data.stage === "completed" && (!filterJd || data.jd_id === filterJd)) {
        setResumes((prev) => [
          {
            id: data.resume_id,
            name: data.filename,
            file: "",
            jd_id: data.jd_id,
            originalFile: "",
            resumeUploadedAt: null,
          },
          ...prev,
        ]);
      }
    };

    ws.onerror = () => {
      toast.error("WebSocket error occurred");
      setShowProgressModal(false);
    };
  };


  const deleteResumeAPI = async (resumeId: string, token: string) => {
    const response = await fetch(`${API_BASE_URL}/resume/${resumeId}`, {
      method: 'DELETE',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
    });

    if (response.status === 401) {
      handleSessionExpired();
      throw new Error("Unauthorized");
    }

    if (!response.ok) {
      throw new Error('Failed to delete resume');
    }

    return await response.json();
  };

  const handleDelete = async (id: string) => {
    if (!isAdmin()) {
      toast.error("Only admins can delete resumes.");
      return;
    }

    if (!window.confirm("Are you sure you want to delete this resume?")) {
      return;
    }

    const token = localStorage.getItem("token");

    if (!token) {
      handleSessionExpired();
      throw new Error("No token");
    }

    setDeletingId(id);
    setDeleteProgress(20);

    try {
      setDeleteProgress(50);

      await deleteResumeAPI(id, token);

      setDeleteProgress(100);

      setTimeout(() => {
        setResumes((prev) => prev.filter((resume) => resume.id !== id));
        setDeletingId(null);
        setDeleteProgress(0);
      }, 400);

    } catch (err: any) {
      if (err.message !== "Unauthorized") {
        toast.error(err.message);

        setDeletingId(null);
        setDeleteProgress(0);
      }
    }
  };


  const handleDeleteAll = async () => {
    if (!isAdmin()) {
      toast.error("Only admins can delete resumes.");
      return;
    }
    if (resumes.length === 0) return;

    if (!window.confirm(`Are you sure you want to delete all ${resumes.length} resumes? This action cannot be undone.`)) {
      return;
    }

    const token = localStorage.getItem("token");

    if (!token) {
      handleSessionExpired();
      throw new Error("No token");
    }

    setDeletingId("-2");
    setDeleteProgress(20);


    try {
      setDeleteProgress(50);
      const response = await fetch(`${API_BASE_URL}/resumes`, {
        method: "DELETE",
        headers: {
          "Authorization": `Bearer ${token}`,
          "Content-Type": "application/json",
        },
      });

      const data = await response.json();

      if (response.status === 401) {
        handleSessionExpired();
        throw new Error("Unauthorized");
      }

      if (!response.ok) {
        throw new Error(data.detail || 'Failed to delete resumes');
      }

      setDeleteProgress(100);

      setTimeout(() => {
        setResumes([]);
        setDeletingId(null);
        setDeleteProgress(0);
      }, 400);

      // toast.error(data.message || 'All resumes deleted successfully');
    } catch (err: any) {
      if (err.message !== "Unauthorized") {
        toast.error(err.message);

        setDeletingId(null);
        setDeleteProgress(0);
      }
    }
  };

  useEffect(() => {
    const handleClickOutside = (e: any) => {
      if (
        !e.target.closest(".upload-wrapper") &&
        !e.target.closest(".filter-wrapper")
      ) {
        setShowUploadDropdown(false);
        setShowFilterDropdown(false);
      }
    };

    document.addEventListener("click", handleClickOutside);
    return () => document.removeEventListener("click", handleClickOutside);
  }, []);
  useEffect(() => {
    const handleClickOutside = (e: any) => {
      if (!e.target.closest(".upload-wrapper")) {
        setShowUploadDropdown(false);
      }
    };

    document.addEventListener("click", handleClickOutside);
    return () => document.removeEventListener("click", handleClickOutside);
  }, []);

  /* ---------------- UPLOAD ---------------- */
  const handleUpload = async (
    e: React.ChangeEvent<HTMLInputElement>,
    jdId: string
  ) => {
    if (!isAdmin()) {
      toast.error("Only admins can upload resumes.");
      return;
    }
    // Validate JD
    if (!jdId) {
      toast.error("Please select a JD for upload");
      return;
    }

    // Get selected files
    const files = Array.from(e.target.files || []);
    if (files.length === 0) return;

    const token = localStorage.getItem("token");

    if (!token) {
      handleSessionExpired();
      throw new Error("No token");
    }

    // Check for duplicates by fetching existing resumes for the JD
    let filesToUpload = files;
    try {
      const response = await fetch(
        `${API_BASE_URL}/resumes/by-jd/${jdId}`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      if (response.status === 401) {
        handleSessionExpired();
        throw new Error("Unauthorized");
      }

      if (response.ok) {
        const data = await response.json();
        const existingResumes = data.resumes || [];

        // Helper function to extract candidate name from filename
        const extractCandidateName = (filename: string) => {
          return filename.replace(/\.[^/.]+$/, "").toLowerCase().trim();
        };

        // Build a set of existing candidate names for efficient lookup
        const existingCandidateNames = new Set(
          existingResumes
            .map((resume: any) => {
              // Try to get candidate name from metadata, source_file, or filename
              const candidateName =
                resume.metadata?.candidate_name ||
                resume.metadata?.source_file ||
                resume.filename ||
                "";
              return extractCandidateName(candidateName);
            })
            .filter((name: string) => name.length > 0) // Filter out empty names
        );

        // Check for duplicates by comparing candidate names
        const duplicateFiles = files.filter(file => {
          const uploadedCandidateName = extractCandidateName(file.name);
          return existingCandidateNames.has(uploadedCandidateName);
        });

        if (duplicateFiles.length > 0) {
          // Filter out duplicates and continue with non-duplicate files
          filesToUpload = files.filter(file =>
            !duplicateFiles.some(dup => dup.name === file.name)
          );

          toast.warning(
            `Skipped duplicate resume(s): ${duplicateFiles.map(f => f.name).join(", ")}`
          );

          // If all files are duplicates, show error and return
          if (filesToUpload.length === 0) {
            e.target.value = "";
            return;
          }
        }
      }
    } catch (err: any) {
      if (err.message !== "Unauthorized") {
        console.error("Error checking for duplicates:", err);
        // Continue with upload even if duplicate check fails
      }
    }

    // Validate only PDFs (extra safety)
    // const invalidFiles = files.filter(
    //   (file) => file.type !== "application/pdf"
    // );

    // if (invalidFiles.length > 0) {
    //   toast.error(
    //     `Only PDF files allowed: ${invalidFiles
    //       .map((f) => f.name)
    //       .join(", ")}`
    //   );
    //   e.target.value = ""; // reset input
    //   return;
    // }

    // Prepare form data
    const formData = new FormData();
    filesToUpload.forEach((file) => formData.append("files", file));

    // Reset progress state
    setTotalFiles(filesToUpload.length);
    setCompletedCount(0);
    setProgressData({});
    setShowProgressModal(true);

    try {
      // Correct API (query param jd_id)
      const response = await fetch(
        `${API_BASE_URL}/upload-resumes?jd_id=${jdId}`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
          },
          body: formData,
        }
      );

      const data = await response.json();

      if (response.status === 401) {
        handleSessionExpired();
        throw new Error("Unauthorized");
      }

      if (!response.ok) {
        throw new Error(data.detail || "Upload failed");
      }

      // Start websocket tracking
      if (data.task_id) {
        connectWebSocket(data.task_id);
      }

      // Optional success message
      // toast.success(`Uploading ${filesToUpload.length} resume(s)...`);

    } catch (err: any) {
      if (err.message !== "Unauthorized") {
        toast.error(err.message);

        setShowProgressModal(false);
      }
    } finally {
      // IMPORTANT: reset file input (allows re-upload of same file)
      e.target.value = "";
    }
  };

  /* ---------------- OVERALL PROGRESS ---------------- */
  const progressValues = Object.values(progressData);

  const overallProgress =
    progressValues.length === 0
      ? 0
      : Math.round(
        progressValues.reduce((acc, file) => acc + file.progress, 0) /
        progressValues.length
      );

  return (
    <div className="upload-page">
      <Navbar />


      {/* Search + Upload */}
      <div className="top-actions">
        <div className="left-actions">
          <div className="filter-wrapper">
            <button
              className="filter-btn"
              onClick={() => setShowFilterDropdown((prev) => !prev)}
            >
              {filterJd ? (jds.find((jd) => jd.id === filterJd)?.filename || "Filter JD") : "All JDs"}
            </button>

            {showFilterDropdown && (
              <div className="upload-dropdown">

                {/* 🔍 Search */}
                <div className="dropdown-search">
                  <input
                    type="text"
                    placeholder="Search JD..."
                    value={filterSearch}
                    onChange={(e) => setFilterSearch(e.target.value)}
                    onClick={(e) => e.stopPropagation()}
                  />
                </div>

                {/* 📄 List — "All JDs" always at top, hidden when searching */}
                {!filterSearch && (
                  <div
                    className={`dropdown-item ${filterJd === "" ? "active" : ""}`}
                    onClick={() => {
                      setFilterJd("");
                      setShowFilterDropdown(false);
                      setFilterSearch("");
                      setCurrentPage(1);
                    }}
                  >
                    All JDs
                  </div>
                )}

                {filteredFilterJds.length === 0 && filterSearch ? (
                  <div className="no-jd">No JD found</div>
                ) : (
                  filteredFilterJds.map((jd) => (
                    <div
                      key={jd.id}
                      className={`dropdown-item ${filterJd === jd.id ? "active" : ""
                        }`}
                      onClick={() => {
                        setFilterJd(jd.id);
                        setShowFilterDropdown(false);
                        setFilterSearch("");
                        setCurrentPage(1);
                      }}
                    >
                      {jd.filename}
                    </div>
                  ))
                )}
              </div>
            )}
          </div>
          <div className="search-box">
            <input
              type="text"
              placeholder="Enter name to search resume"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setCurrentPage(1);
              }}
            />
            <FaSearch />
          </div>
        </div>

        <div className="right-actions">
          {isAdmin() && (




            <div className="upload-wrapper">
              <button
                className="upload-btn"
                onClick={() => setShowUploadDropdown((prev) => !prev)}
              >
                Upload Resume
              </button>

              {showUploadDropdown && (
                <div className="upload-dropdown">

                  {/* 🔍 Search input */}
                  <div className="dropdown-search">
                    <input
                      type="text"
                      placeholder="Search JD..."
                      value={jdSearch}
                      onChange={(e) => setJdSearch(e.target.value)}
                      onClick={(e) => e.stopPropagation()} // prevent close
                    />
                  </div>

                  {/* 📄 JD List */}
                  {filteredJds.length === 0 ? (
                    <div className="no-jd">No JD found</div>
                  ) : (
                    filteredJds.map((jd) => (
                      <div
                        key={jd.id}
                        className={`dropdown-item ${uploadJd === jd.id ? "active" : ""
                          }`}
                        onClick={() => {
                          setUploadJd(jd.id);
                          setShowUploadDropdown(false);
                          setJdSearch(""); // reset search

                          setTimeout(() => {
                            fileInputRef.current?.click();
                          }, 100);
                        }}
                      >
                        {jd.filename}
                      </div>
                    ))
                  )}
                </div>
              )}
              <input
                type="file"
                ref={fileInputRef}
                hidden
                multiple
                accept=".pdf,.zip,.docx,.doc"
                onChange={(e) => handleUpload(e, uploadJd)}
              />
            </div>
          )}

          {isAdmin() && <button
            className="delete-all-btn"
            onClick={handleDeleteAll}
            disabled={resumes.length === 0 || fetchLoading}
          >
            Delete All Resumes
          </button>}
        </div>
      </div>
      {/* Resume Grid */}
      {fetchLoading ? (
        <div className="loader-container">
          <div className="loader"></div>
          <p>Loading resumes...</p>
        </div>
      ) : filteredResumes.length === 0 ? (
        <div className="no-resumes">No Resumes Found</div>
      ) : filteredResumes.length === 0 ? (
        <div className="no-resumes">No Resumes Found</div>
      ) : (
        <div className={`resume-grid ${animate ? "fade-out" : "fade-in"}`}>
          {currentResumes.map((resume) => (
            <div
              className="resume-card"
              key={resume.id}
              onClick={() => {
                const viewerUrl = `https://docs.google.com/gview?url=${encodeURIComponent(
                  resume.file
                )}&embedded=true`;

                setSelectedPdf(viewerUrl);
                setSelectedPdfTitle(`Resume: ${resume.name}`);
                setPdfDownloadAction(() => () => downloadResumeFile(resume.id, resume.name, resume.file));
              }}
            >
              <div className="pdf-card">
                <KebabMenu
                  ariaLabel={`Options for ${resume.name}`}
                  items={[
                    {
                      label: "View",
                      onClick: () => {
                        const viewerUrl = `https://docs.google.com/gview?url=${encodeURIComponent(resume.file)}&embedded=true`;
                        setSelectedPdf(viewerUrl);
                        setSelectedPdfTitle(`Resume: ${resume.name}`);
                        setPdfDownloadAction(() => () => downloadResumeFile(resume.id, resume.name, resume.file));
                      },
                    },
                    {
                      label: "Download",
                      onClick: () => downloadResumeFile(resume.id, resume.name, resume.file),
                    },
                    {
                      label: "Delete",
                      onClick: () => handleDelete(resume.id),
                      className: "kebab-item--danger",
                      hidden: !isAdmin(),
                    },
                  ]}
                />
                <FileIcon
                  filename={resume.originalFile || resume.name}
                  displayName={resume.name}
                />
              </div>
              <EventDates
                events={[{ label: "Uploaded", value: resume.resumeUploadedAt }]}
                variant="card"
              />
            </div>
          ))}
        </div>
      )}

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="pagination">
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

      {/* SINGLE PROGRESS BAR */}
      {showProgressModal && (
        <div className="progress-popup">
          <h3>Uploading {totalFiles} Resume(s)</h3>

          <div style={{ marginBottom: "10px" }}>
            {overallProgress}% Completed
          </div>

          <div className="progress-bar">
            <div
              className="progress-fill"
              style={{ width: `${overallProgress}%` }}
            />
          </div>
        </div>
      )}

      {deletingId && (
        <div className="delete-progress-popup">
          <h4>Deleting Resume(s)...</h4>
          <div className="delete-percent">{deleteProgress}%</div>

          <div className="delete-progress-bar">
            <div
              className="delete-progress-fill"
              style={{ width: `${deleteProgress}%` }}
            />
          </div>


        </div>
      )}

      {/* PDF Modal */}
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

export default Resumes;