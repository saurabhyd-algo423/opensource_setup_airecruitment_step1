import { useState } from "react";
import { LuDownload } from "react-icons/lu";
import "./Pdfmodal.scss";

interface PdfModalProps {
  pdfUrl: string | null;
  onClose: () => void;
  onDownload?: () => Promise<unknown> | void;
  downloadFileName?: string;
  title?: string;
  isLoading?: boolean;
  onError?: () => void;
}

const PdfModal = ({
  pdfUrl,
  onClose,
  onDownload,
  title = "Document PDF",
  isLoading = false,
  onError,
}: PdfModalProps) => {
  const [downloading, setDownloading] = useState(false);

  if (!pdfUrl) return null;

  const handleDownload = async () => {
    if (!onDownload || downloading) return;
    try {
      setDownloading(true);
      await onDownload();
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="pdf-modal-overlay" onClick={onClose}>
      <div
        className="pdf-modal"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="pdf-modal-header">
          <h2 className="pdf-modal-title">{title}</h2>
          <div className="pdf-modal-actions">
            {onDownload && (
              <button
                type="button"
                className="modal-download-btn"
                onClick={handleDownload}
                disabled={downloading}
                aria-label="Download document"
                title="Download document"
              >
                <LuDownload size={14} className={downloading ? "downloading" : ""} />
                <span>{downloading ? "Downloading..." : "Download"}</span>
              </button>
            )}

            <button
              type="button"
              className="pdf-modal-close-btn"
              onClick={onClose}
              aria-label="Close"
              title="Close"
            >
              ✖
            </button>
          </div>
        </div>

        {isLoading ? (
          <div className="pdf-loading">
            <div className="spinner" />
            <span>Loading PDF...</span>
          </div>
        ) : (
          <iframe
            src={`${pdfUrl}#toolbar=0&navpanes=0&scrollbar=1`}
            title={title}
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

