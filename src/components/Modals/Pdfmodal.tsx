import "./Pdfmodal.scss";

interface PdfModalProps {
  pdfUrl: string | null;
  onClose: () => void;
}

const PdfModal = ({ pdfUrl, onClose }: PdfModalProps) => {
  if (!pdfUrl) return null;

  return (
    <div className="pdf-modal-overlay" onClick={onClose}>
      <div
        className="pdf-modal"
        onClick={(e) => e.stopPropagation()}
      >
        <button className="close-btn" onClick={onClose}>
          ✖
        </button>

        <iframe
          src={`${pdfUrl}#toolbar=0&navpanes=0&scrollbar=1`}
          title="Resume PDF"
          className="pdf-frame"
        />
      </div>
    </div>
  );
};

export default PdfModal;
