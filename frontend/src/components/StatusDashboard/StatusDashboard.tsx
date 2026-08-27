import React, { useEffect, useState } from "react";
import "./StatusDashboard.scss";
import { useParams } from "react-router-dom";
import { useNavigate } from "react-router-dom";


import Navbar from "../Navbar/Navbar";
import {
  FaUsers,
  FaCheckCircle,
  FaClock,
} from "react-icons/fa";
import { toast } from "react-toastify";
import { isAdmin } from "../../utils/pii";

/* ================= TYPES ================= */

interface Candidate {
  id: string;
  name: string;
  email: string;
  phone: string;
  location: string;
  evaluation_score: number;
  hiring_recommendation:string;
}

interface StatusGroup {
  count: number;
  candidates: Candidate[];
}

interface ApiResponse {
  jd_id: string;
  job_title: string;
  screening: StatusGroup;
  scheduled: StatusGroup;
  completed: StatusGroup;
}

/* ================= COMPONENT ================= */

const StatusDashboard: React.FC = () => {
  const [data, setData] = useState<ApiResponse | null>(null);
  const [activeTab, setActiveTab] = useState<
    "screening" | "scheduled" | "completed" | null
  >(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [currentPage, setCurrentPage] = useState(1);
  const [rowsPerPage, setRowsPerPage] = useState(10);
  const [isDownloading, setIsDownloading] = useState(false);

  const { id: jdId } = useParams();  

  /* ================= API CALL ================= */

  const navigate = useNavigate();

const handleSessionExpired = () => {
  localStorage.removeItem("token");
  setError("Session expired. Please login again.");
  setTimeout(() => navigate("/"), 1500);
};

  useEffect(() => {
    console.log(jdId);
  if (!jdId) return;

  const fetchCandidates = async () => {
    try {
      setLoading(true);

      const res = await fetch(
        `https://algo-recruitment-backend.niceflower-8d4e931c.eastus.azurecontainerapps.io/jd/${jdId}/candidates-status`,
        {
          headers: {
            Authorization: `Bearer ${localStorage.getItem("token")}`,
          },
        }
      );

      if (res.status === 401) {
  handleSessionExpired();
  return;
}

      const text = await res.text();

      let result;
      try {
        result = JSON.parse(text);
      } catch {
        console.error("❌ Non JSON:", text);
        throw new Error("Invalid server response");
      }

      if (!res.ok) {
        throw new Error(result.detail || "Failed to fetch candidates");
      }

      setData(result);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  fetchCandidates();
}, [jdId]);


const handleDownload = async () => {
  if (!isAdmin()) {
    toast.error("Only admins can download the JD report.");
    return;
  }
  if (!jdId || !data?.job_title) return;

  try {
    setIsDownloading(true);
    const token = localStorage.getItem("token");

    const res = await fetch(
      `https://algo-recruitment-backend.niceflower-8d4e931c.eastus.azurecontainerapps.io/jd/${jdId}/dashboard-export`,
      {
        method: "GET",
        headers: {
          Authorization: `Bearer ${token}`,
        },
      }
    );

    if (res.status === 401) {
      handleSessionExpired();
      return;
    }

    if (!res.ok) {
      throw new Error("Download failed");
    }

    const blob = await res.blob();
    const url = window.URL.createObjectURL(blob);

    const link = document.createElement("a");
    link.href = url;

    // filename from backend
    const contentDisposition = res.headers.get("Content-Disposition");
    let fileName = `jd_${jdId}_${data.job_title}.xlsx`;

    if (contentDisposition) {
      const match = contentDisposition.match(/filename="(.+)"/);
      if (match) fileName = match[1];
    }

    link.setAttribute("download", fileName);
    document.body.appendChild(link);
    link.click();

    link.remove();
    window.URL.revokeObjectURL(url);
    setIsDownloading(false);
    toast.success("Report Downloaded Successfully...")
  } catch (err) {
    setIsDownloading(false);
    toast.error("Error while Downloading Report.")
    console.error(err);
  }
};

  /* ================= HELPERS ================= */

  const getCount = (key: "screening" | "scheduled" | "completed") =>
    data ? data[key].count : 0;

  const getTitle = () => {
    if (!activeTab) return "";
    return activeTab.charAt(0).toUpperCase() + activeTab.slice(1);
  };

  const totalCount =
    (data?.screening.count || 0) +
    (data?.scheduled.count || 0) +
    (data?.completed.count || 0);


    /* ================= PAGINATION ================= */

  const getCandidates = () => {
    if (!activeTab || !data) return [];
    return data[activeTab].candidates;
  };

  const candidates = getCandidates();
  const safeRowsPerPage = rowsPerPage || 1;
  const totalPages = Math.ceil(candidates.length / safeRowsPerPage);
  const startIndex = (currentPage - 1) * safeRowsPerPage;
  const currentCandidates = candidates.slice(
    startIndex,
    startIndex + safeRowsPerPage,
  );

  const changePage = (page: number) => {
    if (page < 1 || page > totalPages) return;
    setCurrentPage(page);
  };

  const handleRowsChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const value = e.target.value;

    if (value === "") {
      setRowsPerPage(0);
      return;
    }

    const num = Number(value);

    if (!isNaN(num)) {
      setRowsPerPage(num);
      setCurrentPage(1);
    }
  };


  /* ================= UI ================= */

  return (
    <div className="dashboard">
      <Navbar />

      <div className="dashboard-container">
       <div className="header-section">
  <div className="header-top">
    <h1>{data?.job_title || "Recruitment Dashboard"}</h1>

    {isAdmin() && (
      <button className="download-btn" onClick={handleDownload}>
        {isDownloading ? "Downloading..." : "Download Report"}
      </button>
    )}
  </div>

  <p className="subtitle">Track your recruitment pipeline</p>
</div>
        {/* LOADING */}
        {loading && <p className="loading">Loading Data...</p>}

        {/* ERROR */}
        {error && <p className="error">{error}</p>}

        {/* CONTENT */}
        {!loading && data && (
          <>
            {/* METRIC CARDS */}
            <div className="metrics-grid">

              {/* TOTAL */}
              <div className="metric-card blue">
                <div className="metric-header">
                  <FaUsers className="metric-icon" />
                  <h3>Total Resumes</h3>
                </div>
                <div className="metric-value">{totalCount}</div>
              </div>

              {/* SCREENING */}
              <div
                 className={`metric-card green ${activeTab === "screening" ? "active" : ""}`}
                onClick={() => {setActiveTab("screening");
                   setCurrentPage(1);
                }}
              >
                <div className="metric-header">
                  <FaUsers className="metric-icon" />
                  <h3>Screened Resumes</h3>
                </div>
                <div className="metric-value">
                  {getCount("screening")}
                </div>
              </div>

              {/* SCHEDULED */}
              <div
                 className={`metric-card yellow ${activeTab === "scheduled" ? "active" : ""}`}
                onClick={() => {setActiveTab("scheduled");
                   setCurrentPage(1);
                }}
              >
                <div className="metric-header">
                  <FaClock className="metric-icon" />
                  <h3>Scheduled Interviews</h3>
                </div>
                <div className="metric-value">
                  {getCount("scheduled")}
                </div>
              </div>

              {/* COMPLETED */}
              <div
                className={`metric-card purple ${activeTab === "completed" ? "active" : ""}`}
                onClick={() => {
  setActiveTab("completed");
  setCurrentPage(1);
}}
              >
                <div className="metric-header">
                  <FaCheckCircle className="metric-icon" />
                  <h3>Completed Interviews</h3>
                </div>
                <div className="metric-value">
                  {getCount("completed")}
                </div>
              </div>
            </div>

            {/* TABLE */}
            {activeTab && (
              <div className="table-section">
                <h2>{getTitle()} Candidates</h2>

                {data[activeTab].candidates.length === 0 ? (
                  <p>No candidates found</p>
                ) : (
                  <table>
                    <thead>
                      <tr>
                        {/* <th>ID</th> */}
                        <th>Name</th>
                        <th>Email</th>
                        <th>Phone</th>
                        <th>Location</th>
                        {activeTab === "completed" && (
      <>
       <th>Evaluation Score</th>
                        <th>Hiring Recommendation</th>
      </>
    )}
                        
                      </tr>
                    </thead>
                    <tbody>
                      {currentCandidates.map((c) => (
                        <tr key={c.id}>
                          {/* <td>{c.id}</td> */}
                          <td>{c.name}</td>
                          <td>{c.email}</td>
                          <td>{c.phone}</td>
                          <td>{c.location}</td>
                           {activeTab === "completed" && (
        <>
          <td>{c.evaluation_score}</td>
          <td>{c.hiring_recommendation}</td>
        </>
      )}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            )}
          </>
        )}
      </div>

      
            {/* PAGINATION */}
            {activeTab && totalPages > 1 && (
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
    </div>
  );
};

export default StatusDashboard;