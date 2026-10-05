import React, { useState, useEffect } from "react";
import "../Style/jd.scss";
import Navbar from "../Navbar/Navbar";
import { useNavigate } from "react-router-dom";
import { toast } from "react-toastify";
import { FaSearch } from "react-icons/fa";
import EventDates from "../EventDates/EventDates";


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
        const response = await fetch("https://algo-recruitment-backend.niceflower-8d4e931c.eastus.azurecontainerapps.io/jds", {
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

        
                <div className="pdf-icon">📄</div>

               <div className="file-icon">
  {jd.name.endsWith(".doc") || jd.name.endsWith(".docx") ? (
    <div className="doc-icon">W</div>
  ) : (
    <div className="pdf-strip">PDF</div>
  )}
</div>

              </div>

              <div className="resume-name" title={jd.name}>
                {jd.name}
              </div>
              <EventDates
                events={[{ label: "Uploaded", value: jd.uploadedAt }]}
                variant="card"
              />

            </div>

          ))}

        </div>)}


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
