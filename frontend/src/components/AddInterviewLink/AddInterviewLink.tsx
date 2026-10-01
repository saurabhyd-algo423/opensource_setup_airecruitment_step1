import React, { useState } from "react";
import InterviewLinkPopup from "./InterviewLinkPopup";
import "./AddInterviewLink.scss";
import Navbar from "../Navbar/Navbar";
import PdfModal from "../Modals/Pdfmodal";
import { downloadResumeFile } from "../../utils/download";
import { useLocation } from "react-router-dom";

/**
 * Defines structure of resume object
 */
interface Resume {
    id: number;
    name: string;
    file: string;
}

const AddInterviewLink: React.FC = () => {

  // State to control visibility of interview link popup
  const [showPopup, setShowPopup] = useState(false);

  // Access resume data passed via navigation
  const location = useLocation();
  const resume = location.state as Resume;

  // Extract resumeId from route parameters (can be used for API calls)
  // const { resumeId } = useParams();

  // State to control PDF preview modal
  const [selectedPdf, setSelectedPdf] = useState<string | null>(null);
  const [selectedPdfTitle, setSelectedPdfTitle] = useState("");

  /**
   * Handles submission of interview link
   * Currently logs the link and closes popup
   */
  const handleSubmit = (link: string) => {
    console.log("Teams link:", link);
    setShowPopup(false);
  };

  return (
    <div className="add-interview-page">

      {/* Navigation bar */}
      <Navbar />

      {/* Resume display section */}
      <div className="jd-section">

        {/* Resume card that opens file preview on click */}
        <div
          className="jd-card"
          onClick={() => {
            setSelectedPdf(resume?.file);
            setSelectedPdfTitle(resume?.name || "Resume");
          }}
        >

          {/* File preview container */}
          <div className="jd-card-pdf">

            {/* File icon */}
            <div className="jd-icon">📄</div>

            {/* File type label */}
            <div className="jd-strip">
              PDF
            </div>

          </div>

          {/* Resume name */}
          <div className="jd-name">
            {resume?.name || "JD"}
          </div>

        </div>

      </div>

      {/* Center section for adding interview link */}
      <div className="add-interview-container">

        {/* Button to open interview link popup */}
        <button
          className="add-link-btn"
          onClick={() => setShowPopup(true)}
        >
          Add interview link
        </button>

      </div>

      {/* Popup for entering interview link */}
      {showPopup && (
        <InterviewLinkPopup
          onClose={() => setShowPopup(false)}
          onSubmit={handleSubmit}
        />
      )}

      {/* PDF preview modal */}
      <PdfModal
        pdfUrl={selectedPdf}
        title={selectedPdfTitle}
        onClose={() => {
          setSelectedPdf(null);
          setSelectedPdfTitle("");
        }}
        onDownload={resume ? () => downloadResumeFile(String(resume.id), resume.name, resume.file) : undefined}
      />

    </div>
  );
};

export default AddInterviewLink;