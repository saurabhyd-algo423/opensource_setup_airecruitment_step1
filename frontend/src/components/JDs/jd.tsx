import React, { useState, useEffect } from "react";
import "../Style/jd.scss";
import { FaSearch } from "react-icons/fa";
import Navbar from "../Navbar/Navbar";
import { useNavigate } from "react-router-dom";
import { toast } from "react-toastify";
import { isAdmin } from "../../utils/pii";
import EventDates from "../EventDates/EventDates";
import FileIcon from "../FileIcon/FileIcon";
import KebabMenu from "../KebabMenu/KebabMenu";
import PdfModal from "../Modals/Pdfmodal";
import { downloadJdFile } from "../../utils/download";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ||
  "https://algo-recruitment-backend.niceflower-8d4e931c.eastus.azurecontainerapps.io";
const WEBSOCKET_URL = import.meta.env.VITE_WEBSOCKET_URL ||
  `${API_BASE_URL.replace(/^http/, "ws")}/ws`;


interface JD {
  id: string;
  name: string;
  file: string;
  uploadedAt: string | null;
  originalFile: string; // Store original filename with extension for file type detection
}

const Jd: React.FC = () => {
  const navigate = useNavigate();
  const [showUploadModal, setShowUploadModal] = useState(false);
  const [comment, setComment] = useState("");
  const [jds, setJds] = useState<JD[]>([]);
  const [search, setSearch] = useState("");
  const [currentPage, setCurrentPage] = useState(1);
  const [animate, setAnimate] = useState(false);
  const [fetchLoading, setFetchLoading] = useState<boolean>(true);
  const [completedCount, setCompletedCount] = useState(0);
  const [showProgressModal, setShowProgressModal] = useState(false);
  const [totalFiles, setTotalFiles] = useState(0);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [deleteProgress, setDeleteProgress] = useState(0);
  const [viewJd, setViewJd] = useState<{ url: string; name: string; id: string } | null>(null);

  const [progressData, setProgressData] = useState<
    Record<string, {
      filename: string;
      progress: number;
      stage: string;
      error: string | null;
    }>
  >({});

  const itemsPerPage = 14;

  // Helper function to determine file type
  const getJDFileType = (originalFile: string) => {
    if (!originalFile) return "pdf"; // Default to PDF
    const name = originalFile.toLowerCase();
    if (name.endsWith(".doc") || name.endsWith(".docx")) return "doc";
    if (name.endsWith(".pdf")) return "pdf";
    return "pdf"; // Default to PDF for unknown types
  };

  // const getAuthToken = () => {
  //   return localStorage.getItem('token') || '';
  // };



  useEffect(() => {
    if (totalFiles > 0 && completedCount === totalFiles) {
      // alert(`All ${totalFiles} JDs Uploaded Successfully`);
      setShowProgressModal(false);
    }
  }, [completedCount, totalFiles]);

  const handleSessionExpired = () => {
    localStorage.removeItem("token");

    toast.error("Session expired. Please login again.");

    setTimeout(() => {
      navigate("/");
    }, 1500); // give toast time to show
  };


  /* ---------------- FETCH RESUMES ---------------- */
  useEffect(() => {
    const fetchResumes = async () => {
      const token = localStorage.getItem("token");

      if (!token) {
        handleSessionExpired();
        throw new Error("No token");
      }

      setFetchLoading(true);

      try {
        const response = await fetch(`${API_BASE_URL}/jds`, {
          method: "GET",
          headers: {
            Authorization: `Bearer ${token}`,
          },
        });

        const data = await response.json();

        if (response.status === 401) {
          handleSessionExpired();
          throw new Error("Unauthorized");
        }

        if (!response.ok) {
          throw new Error(data.detail || "Failed to fetch Jd's");
        }

        const formattedJds: JD[] = data.jds.map((item: any) => {
          // Store original filename for file type detection
          const originalFilename = item.filename || "";

          // Extract clean job title from metadata or clean the filename
          let displayName = item.metadata?.title || item.metadata?.name || item.filename;

          // If displayName contains UUID, clean it up
          if (displayName && displayName.includes('_')) {
            // Remove UUID suffix (pattern: _xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx)
            displayName = displayName.replace(/_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i, '');
            // Remove file extension
            displayName = displayName.replace(/\.[^/.]+$/, '');
            // Replace underscores with spaces for better readability
            displayName = displayName.replace(/_/g, ' ');
          }

          return {
            id: item.id,
            name: displayName || item.filename, // Fallback to filename if all else fails
            file: item.file_url,
            originalFile: originalFilename, // Store original filename with extension
          };
          uploadedAt: item.jd_uploaded_at || null,
        });

        setJds(formattedJds);
      } catch (err: any) {
        if (err.message !== "Unauthorized") {
          toast.error(err.message);
        }
      } finally {
        setFetchLoading(false);
      }
    };

    fetchResumes();
  }, []);


  /* ---------------- VIEW / DOWNLOAD HANDLERS ---------------- */
  const handleViewJd = async (jd: JD) => {
    const token = localStorage.getItem("token");
    if (!token) { handleSessionExpired(); return; }
    try {
      const res = await fetch(`${API_BASE_URL}/jd/${jd.id}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.status === 401) { handleSessionExpired(); return; }
      if (!res.ok) throw new Error("Failed to load JD");
      const data = await res.json();
      const sasUrl = data.file_url;
      if (!sasUrl) { toast.error("JD file not available."); return; }
      const viewerUrl = `https://docs.google.com/gview?url=${encodeURIComponent(sasUrl)}&embedded=true`;
      setViewJd({ url: viewerUrl, name: jd.name, id: jd.id });
    } catch (err: any) {
      toast.error(err.message || "Could not open JD.");
    }
  };

  const handleDownloadJd = (jd: JD) =>
    downloadJdFile(jd.id, jd.name, undefined);

  const deleteJdAPI = async (jdId: string, token: string) => {

    const response = await fetch(`${API_BASE_URL}/jd/${jdId}`, {
      method: 'DELETE',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
    });

    if (!response.ok) {
      throw new Error('Failed to delete job description');
    }

    return await response.json();
  };

  const handleDelete = async (id: string) => {
    if (!isAdmin()) {
      toast.error("Only admins can delete job descriptions.");
      return;
    }
    console.log("Attempting to delete JD:", id);

    if (!window.confirm("Are you sure you want to delete this JD?")) {
      console.log("Delete cancelled by user");
      return;
    }

    const token = localStorage.getItem("token");
    console.log("Token for delete:", token ? "Found" : "Missing");

    if (!token) {
      handleSessionExpired();
      throw new Error("No token");
    }

    setDeletingId(id);
    setDeleteProgress(20);

    try {
      setDeleteProgress(50);

      console.log("Calling DELETE API for JD:", id);

      await deleteJdAPI(id, token);

      setDeleteProgress(100);

      setJds((prev) => prev.filter((jd) => jd.id !== id));

      console.log("JD deleted successfully");

      // small delay so user sees 100%
      await new Promise((resolve) => setTimeout(resolve, 400));

    } catch (err: any) {
      if (err.message !== "Unauthorized") {
        toast.error(err.message);
      }
    } finally {
      setDeletingId(null);
      setDeleteProgress(0);
    }
  };

  const handleDeleteAll = async () => {
    if (!isAdmin()) {
      toast.error("Only admins can delete job descriptions.");
      return;
    }
    console.log(" Attempting to delete all JDs. Current count:", jds.length);

    if (jds.length === 0) {
      console.log(" No JDs to delete");
      return;
    }

    if (!window.confirm(`Are you sure you want to delete all ${jds.length} job descriptions? This action cannot be undone.`)) {
      console.log(" Delete all cancelled by user");
      return;
    }

    const token = localStorage.getItem("token");
    console.log(" Token for delete all:", token ? "Found" : "Missing");

    if (!token) {
      handleSessionExpired();
      throw new Error("No token");
    }

    // setFetchLoading(true);
    setDeletingId("-2");
    setDeleteProgress(20);

    try {
      setDeleteProgress(50);
      console.log(" Calling DELETE ALL API");
      const response = await fetch(`${API_BASE_URL}/jds`, {
        method: "DELETE",
        headers: {
          "Authorization": `Bearer ${token}`,
          "Content-Type": "application/json",
        },
      });

      console.log(" Delete all response status:", response.status);

      const data = await response.json();
      console.log(" Delete all response data:", data);

      if (response.status === 401) {
        handleSessionExpired();
        throw new Error("Unauthorized");
      }

      if (!response.ok) {
        console.error(" Delete all failed:", data);
        throw new Error(data.detail || 'Failed to delete job descriptions');
      }

      setDeleteProgress(100);

      setTimeout(() => {
        setJds([]);
        setDeletingId(null);
        setDeleteProgress(0);
      }, 400);
      console.log(" All JDs deleted successfully");
      // alert(data.message || 'All job descriptions deleted successfully');
    } catch (err: any) {
      if (err.message !== "Unauthorized") {
        toast.error(err.message);

        setDeletingId(null);
        setDeleteProgress(0);
      }
    }
  };



  /* ---------------- FILTER + PAGINATION ---------------- */
  const filterJds = jds.filter((jd) =>
    jd.name.toLowerCase().includes(search.toLowerCase())
  );

  const totalPages = Math.ceil(filterJds.length / itemsPerPage);
  const startIndex = (currentPage - 1) * itemsPerPage;
  const currentJds = filterJds.slice(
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
    const ws = new WebSocket(`${WEBSOCKET_URL}/task/${taskId}`);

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


      if (data.stage === "completed") {
        setJds((prev) => {
          const exists = prev.find(jd => jd.id === data.resume_id);
          if (exists) return prev;

          // Clean the filename to remove UUID and extension
          let displayName = data.filename;
          if (displayName && displayName.includes('_')) {
            // Remove UUID suffix (pattern: _xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx)
            displayName = displayName.replace(/_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i, '');
            // Remove file extension
            displayName = displayName.replace(/\.[^/.]+$/, '');
            // Replace underscores with spaces for better readability
            displayName = displayName.replace(/_/g, ' ');
          }

          return [
            {
              id: data.resume_id,
              name: displayName || data.filename,
              file: "",
              uploadedAt: data.jd_uploaded_at || null,
              originalFile: data.filename, // Store original filename with extension
            },
            ...prev,
          ];
        });
      }

    };

    ws.onerror = () => {
      toast.error("WebSocket error occurred");
      setShowProgressModal(false);
    };
  };

  /* ---------------- UPLOAD ---------------- */
  const handleUpload = async (
    e: React.ChangeEvent<HTMLInputElement>
  ) => {
    if (!isAdmin()) {
      toast.error("Only admins can upload job descriptions.");
      return;
    }
    if (!e.target.files) return;

    const files = Array.from(e.target.files);
    if (files.length === 0) return;

    const token = localStorage.getItem("token");

    if (!token) {
      handleSessionExpired();
      setShowUploadModal(false);
      throw new Error("No token");
    }

    // Check for duplicates by fetching existing JDs
    let filesToUpload = files;
    try {
      const response = await fetch(
        "https://algo-recruitment-backend.niceflower-8d4e931c.eastus.azurecontainerapps.io/jds",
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
        const existingJDs = data.jds || [];

        console.log("Existing JDs for duplicate check:", existingJDs);

        // Helper function to extract JD title from filename
        const extractJDTitle = (filename: string) => {
          let title = filename.replace(/\.[^/.]+$/, "").toLowerCase().trim();

          // If title contains UUID, remove it for better comparison
          if (title.includes('_')) {
            title = title.replace(/_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i, '');
            title = title.replace(/_/g, ' ').trim();
          }

          return title;
        };

        // Build a set of existing JD titles for efficient lookup
        const existingJDTitles = new Set(
          existingJDs
            .map((jd: any) => {
              // Try to get title from metadata, name, or filename
              const jdTitle =
                jd.metadata?.title ||
                jd.metadata?.name ||
                jd.filename ||
                "";
              const extracted = extractJDTitle(jdTitle);
              console.log(`Processing existing JD: "${jdTitle}" -> "${extracted}"`);
              return extracted;
            })
            .filter((title: string) => title.length > 0) // Filter out empty titles
        );

        console.log("Existing JD titles set:", Array.from(existingJDTitles));

        // Check for duplicates by comparing JD titles
        const duplicateFiles = files.filter(file => {
          const uploadedJDTitle = extractJDTitle(file.name);
          console.log(`Checking uploaded file: "${file.name}" -> "${uploadedJDTitle}"`);
          const isDuplicate = existingJDTitles.has(uploadedJDTitle);
          console.log(`Is duplicate: ${isDuplicate}`);
          return isDuplicate;
        });

        if (duplicateFiles.length > 0) {
          // Filter out duplicates and continue with non-duplicate files
          filesToUpload = files.filter(file =>
            !duplicateFiles.some(dup => dup.name === file.name)
          );

          toast.warning(
            `Skipped duplicate JD(s): ${duplicateFiles.map(f => f.name).join(", ")}`
          );

          // If all files are duplicates, show error and return
          if (filesToUpload.length === 0) {
            e.target.value = "";
            setShowUploadModal(false);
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

    setTotalFiles(filesToUpload.length);
    setCompletedCount(0);
    setProgressData({});
    setShowProgressModal(true);

    try {
      const formData = new FormData();
      filesToUpload.forEach((file) => {
        formData.append("files", file);
      });


      formData.append("recruiter_comments", comment || "");

      const response = await fetch(
        `${API_BASE_URL}/upload-jds`,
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

      connectWebSocket(data.task_id);


    } catch (err: any) {
      if (err.message !== "Unauthorized") {
        toast.error(err.message);

        setShowProgressModal(false);
      }
    } finally {
      // Reset file input
      e.target.value = "";
    }
  };

  /* ---------------- OVERALL PROGRESS ---------------- */
  const overallProgress =
    totalFiles === 0
      ? 0
      : Math.round(
        Object.values(progressData).reduce(
          (acc, file) => acc + file.progress,
          0
        ) / totalFiles
      );

  return (
    <div className="upload-page">

      <Navbar />



      {/* Search */}
      <div className="top-actions">
        <div className="left-actions">

          <div className="search-box">

            <input
              type="text"
              placeholder="Enter title to search JD"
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
          {isAdmin() && <button
            className="upload-btn"
            onClick={() => setShowUploadModal(true)}
          >
            Upload JD
          </button>}

          {isAdmin() && <button
            className="delete-all-btn"
            onClick={handleDeleteAll}
            disabled={jds.length === 0 || fetchLoading}
          >
            Delete All JDs
          </button>}

        </div>
      </div>

      {/* JD GRID */}


      {fetchLoading ? (
        <div className="loader-container">
          <div className="loader"></div>
          <p>Loading JDs...</p>
        </div>
      ) : filterJds.length === 0 ? (
        <div className="no-resumes">
          No Jds Found
        </div>
      ) : (
        <div className={`resume-grid ${animate ? "fade-out" : "fade-in"}`}>

          {currentJds.map((jd) => (

            <div
              key={jd.id}
              className="resume-card"
              onClick={() =>
                navigate(
                  `/selected-resumes/${jd.id}`,
                  {
                    state: jd,
                  }
                )
              }
            >

              {/* Three-dot kebab menu — always visible, top-right of file icon */}
              <div className="pdf-card">
                <KebabMenu
                  ariaLabel={`Options for ${jd.name}`}
                  items={[
                    {
                      label: "View",
                      onClick: () => handleViewJd(jd),
                    },
                    {
                      label: "Download",
                      onClick: () => handleDownloadJd(jd),
                    },
                    {
                      label: "Delete",
                      onClick: () => handleDelete(jd.id),
                      className: "kebab-item--danger",
                      hidden: !isAdmin(),
                    },
                  ]}
                />
                <FileIcon filename={jd.name} displayName={jd.name} />

                {isAdmin() && <FaTrash
                  className={`delete-icon ${isDeleting === jd.id ? 'deleting' : ''}`}
                  onClick={(e) => {
                    e.stopPropagation();
                    handleDelete(jd.id);
                  }}
                  style={{
                    opacity: isDeleting === jd.id ? 0.5 : 1,
                    cursor: isDeleting === jd.id ? 'not-allowed' : 'pointer'
                  }}
                />}
                <div className="pdf-icon">📄</div>

                <div className="file-icon">
                  {getJDFileType(jd.originalFile) === "doc" ? (
                    <div className="doc-icon">W</div>
                  ) : (
                    <div className="pdf-strip">PDF</div>
                  )}
                </div>

              </div>

              <EventDates
                events={[{ label: "Uploaded", value: jd.uploadedAt }]}
                variant="card"
              />

            </div>

          ))}

        </div>)}

      {/* JD viewer modal */}
      {viewJd && (
        <PdfModal
          pdfUrl={viewJd.url}
          title={viewJd.name}
          onClose={() => setViewJd(null)}
          onDownload={() => downloadJdFile(viewJd.id, viewJd.name, undefined)}
        />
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
        <div className="modal-overlay">
          <div className="progress-popup">
            <h3>Uploading {totalFiles} Jd(s)</h3>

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
        </div>
      )}

      {deletingId && (
        <div className="delete-progress-popup">
          <h4>Deleting Jd(s)...</h4>
          <div className="delete-percent">{deleteProgress}%</div>

          <div className="delete-progress-bar">
            <div
              className="delete-progress-fill"
              style={{ width: `${deleteProgress}%` }}
            />
          </div>


        </div>
      )}

      {isAdmin() && showUploadModal && (
        <div className="modal-overlay">
          <div className="upload-modal">

            <h3>Upload Job Description</h3>

            {/* Comment */}
            <label>Recruiter Comment</label>
            <input
              type="text"
              placeholder="Eg. Focus on genAi skills"
              value={comment}
              onChange={(e) => setComment(e.target.value)}
            />

            {/* File Upload */}
            <label htmlFor="">Upload Jds</label>
            <input
              type="file"
              accept=".pdf,.zip,.docx,.doc"
              multiple
              onChange={(e) => {
                handleUpload(e);
                setShowUploadModal(false); // close after select
              }}
            />

            {/* Cancel */}
            <button
              className="cancel-btn"
              onClick={() => setShowUploadModal(false)}
            >
              Cancel
            </button>

          </div>
        </div>
      )}
    </div>
  );
};

export default Jd;
