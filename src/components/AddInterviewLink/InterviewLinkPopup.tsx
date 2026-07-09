import React, { useState } from "react";
import "./InterviewLinkPopup.scss";

/**
 * Props definition for InterviewLinkPopup component
 */
interface Props {
  onClose: () => void; // Function to close popup
  onSubmit: (link: string) => void; // Function to submit interview link
}

const InterviewLinkPopup: React.FC<Props> = ({ onClose, onSubmit }) => {

  // State to store input value (Teams link)
  const [teamsLink, setTeamsLink] = useState("");

  /**
   * Handles submit button click
   * Sends link to parent and clears input field
   */
  const handleSubmit = () => {
    onSubmit(teamsLink);
    setTeamsLink("");
  };

  return (
    <div className="popup-overlay">

      {/* Popup container */}
      <div className="popup-box">

        {/* Close button */}
        <button className="close-btn" onClick={onClose}>
          ✕
        </button>

        {/* Input field for interview link */}
        <input
          type="text"
          placeholder="Add Microsoft Teams Link"
          value={teamsLink}
          onChange={(e) => setTeamsLink(e.target.value)}
          className="teams-input"
        />

        {/* Submit button */}
        <button className="submit-btn" onClick={handleSubmit}>
          Submit
        </button>

      </div>

    </div>
  );
};

export default InterviewLinkPopup;