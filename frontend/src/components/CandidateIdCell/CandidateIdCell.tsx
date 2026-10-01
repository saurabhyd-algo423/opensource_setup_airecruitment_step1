import { FaCopy } from "react-icons/fa";
import "./CandidateIdCell.scss";

interface CandidateIdCellProps {
  id: string;
  onCopy: () => void;
}

// Keeps candidate ID content aligned inside a native table cell.
const CandidateIdCell = ({ id, onCopy }: CandidateIdCellProps) => {
  const displayId = id.length > 9 ? `${id.slice(0, 6)}...${id.slice(-3)}` : id;

  return (
    <div className="candidate-id-cell-content">
      <span>{displayId}</span>
      <button
        type="button"
        className="candidate-id-copy-button"
        aria-label={`Copy candidate ID ${id}`}
        title="Copy ID"
        onClick={onCopy}
      >
        <FaCopy aria-hidden="true" />
      </button>
    </div>
  );
};

export default CandidateIdCell;