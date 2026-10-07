import React, { useState, useEffect } from "react";
import "../Style/jd.scss";
import "./JdStatus.scss";
import Navbar from "../Navbar/Navbar";
import { useNavigate } from "react-router-dom";
import { toast } from "react-toastify";
import { FaSearch } from "react-icons/fa";
import EventDates from "../EventDates/EventDates";
import FileIcon from "../FileIcon/FileIcon";
import KebabMenu from "../KebabMenu/KebabMenu";
import PdfModal from "../Modals/Pdfmodal";
import { downloadJdFile } from "../../utils/download";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ||
  "https://algo-recruitment-backend.niceflower-8d4e931c.eastus.azurecontainerapps.io";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL;

interface JD {
  id: string;
  name: string;
  file: string;
  uploadedAt: string | null;
}

const JdStatus: React.FC = () => {
  const navigate = useNavigate();
  const [jds, setJds] = useState<JD[]>([]);
  const [search, setSearch] = useState("");
  const [currentPage, setCurrentPage] = useState(1);
  const [animate, setAnimate] = useState(false);
  const [fetchLoading, setFetchLoading] = useState<boolean>(true);
  const [viewJd, setViewJd] = useState<{ url: string; name: string; id: string } | null>(null);


  const itemsPerPage = 14;
  // const getAuthToken = () => {
  //   return localStorage.getItem('token') || '';
  // };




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

        const formattedJds: JD[] = data.jds.map((item: any) => ({
          id: item.id,
          name: item.metadata?.name || item.filename,
          file: item.file_url,
          uploadedAt: item.jd_uploaded_at || null,
        }));

        setJds(formattedJds);
      } catch (err:any) {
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



  return (
    <div className="upload-page">

      <Navbar />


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
        <h1 className="status-overview-title">Status Dashboard</h1>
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
                  `/status/${jd.id}`,
                  {
                    state: jd,
                  }
                )
              }
            >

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
                  ]}
                />
                <FileIcon filename={jd.name} displayName={jd.name} />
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

    </div>
  );
};

export default JdStatus;
