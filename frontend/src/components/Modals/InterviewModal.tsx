import React, { useState, useEffect } from "react";
import "./InterviewModal.scss";

interface Props {
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (data: any) => void;
  initialData?: {
    link?: string;
  };
  isSubmitting?: boolean;
}

const InterviewModal: React.FC<Props> = ({
  isOpen,
  onClose,
  onSubmit,
  initialData,
  isSubmitting
}) => {
  const [link, setLink] = useState("");


  useEffect(() => {
    if (initialData) {
      setLink(initialData.link || "");
      
    }
  }, [initialData]);

  if (!isOpen) return null;

  return (
    <div className="modal-overlay">
      <div className="modal-box">
        <h3>{initialData ? "Update Interview Link" : "Add Interview Link"}</h3>

       <input
  type="text"
  value={link}
  disabled={isSubmitting}
  onChange={(e) => setLink(e.target.value)}
  placeholder="Enter meeting link"
  required
/>

    

        <div className="modal-actions">
          <button onClick={onClose} className="cancel-btn">
            Cancel
          </button>

          <button
  className="submit-btn"
  disabled={isSubmitting}
  onClick={() => onSubmit({ link })}
>
  {isSubmitting
    ? initialData
      ? "Updating..."
      : "Adding..."
    : initialData
    ? "Update"
    : "Add"}
</button>
        </div>
      </div>
    </div>
  );
};

export default InterviewModal;