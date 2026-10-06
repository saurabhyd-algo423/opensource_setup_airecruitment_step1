import "./Pdfmodal.scss";

interface PdfModalProps {
  pdfUrl: string | null;
  onClose: () => void;
  isLoading?: boolean;
  onError?: () => void;
}

const PdfModal = ({
  pdfUrl,
  onClose,
  isLoading = false,
  onError,
}: PdfModalProps) => {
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

        {isLoading ? (
          <div className="pdf-loading">
            <div className="spinner" />
            <span>Loading PDF...</span>
          </div>
        ) : (
          <iframe
            src={`${pdfUrl}#toolbar=0&navpanes=0&scrollbar=1`}
            title="Resume PDF"
            className="pdf-frame"
            onError={onError ? () => onError() : undefined}
          />
        )}

        {isLoading && (
          <div className="pdf-fallback">
            <button className="fallback-btn" onClick={onError ? onError : undefined}>
              Download PDF
            </button>
          </div>
        )}
      </div>
    </div>
  );
};

export default PdfModal;