import { useRef, useState } from "react";
import { FaEnvelope } from "react-icons/fa";
import ContactPopup from "../ContactPopup/ContactPopup";
import "./CandidateCell.scss";

interface CandidateCellProps {
  name: string;
  email: string;
  mobile: string;
  location: string;
}

// Renders a candidate's name, location, and contact action in a table cell.
const CandidateCell = ({ name, email, mobile, location }: CandidateCellProps) => {
  const [anchorRect, setAnchorRect] = useState<DOMRect | null>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const displayName = name || "—";

  const closePopup = () => setAnchorRect(null);

  return (
    <div className="candidate-cell">
      <div className="candidate-cell-primary">
        <span className="candidate-cell-name">{displayName}</span>
        <button
          ref={triggerRef}
          type="button"
          className="candidate-cell-contact-trigger"
          aria-label={`Contact details for ${displayName}`}
          aria-haspopup="dialog"
          aria-expanded={anchorRect !== null}
          title="Contact details"
          onClick={() => {
            if (anchorRect) {
              closePopup();
            } else {
              setAnchorRect(triggerRef.current?.getBoundingClientRect() || null);
            }
          }}
        >
          <FaEnvelope aria-hidden="true" />
        </button>
      </div>
      <span className="candidate-cell-location">{location || "—"}</span>
      {anchorRect && (
        <ContactPopup
          anchorRect={anchorRect}
          triggerRef={triggerRef}
          name={displayName}
          email={email}
          mobile={mobile}
          location={location}
          onClose={closePopup}
        />
      )}
    </div>
  );
};

export default CandidateCell;