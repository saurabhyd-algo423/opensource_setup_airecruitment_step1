// Reusable SplitButton component with View and direct Download actions, a thin divider, and soft shadow
import { useState, type FC, type MouseEvent } from "react";
import { LuDownload } from "react-icons/lu";
import "./SplitButton.scss";

export interface SplitButtonProps {
  onView: () => void;
  onDownload: () => Promise<unknown> | void;
  viewLabel?: string;
  downloadAriaLabel?: string;
  className?: string;
  disabled?: boolean;
}

const SplitButton: FC<SplitButtonProps> = ({
  onView,
  onDownload,
  viewLabel = "View",
  downloadAriaLabel = "Download document",
  className = "",
  disabled = false,
}) => {
  const [downloading, setDownloading] = useState(false);

  const handleDownloadClick = async (e: MouseEvent<HTMLButtonElement>) => {
    e.stopPropagation();
    if (downloading || disabled) return;
    try {
      setDownloading(true);
      await onDownload();
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className={`split-button-container ${className}`.trim()}>
      <button
        type="button"
        className="split-btn-view"
        onClick={onView}
        disabled={disabled}
      >
        {viewLabel}
      </button>
      <span className="split-btn-divider" aria-hidden="true" />
      <button
        type="button"
        className="split-btn-download"
        onClick={handleDownloadClick}
        aria-label={downloadAriaLabel}
        title={downloadAriaLabel}
        disabled={disabled || downloading}
      >
        <LuDownload
          className={`download-icon ${downloading ? "downloading" : ""}`}
          size={14}
        />
      </button>
    </div>
  );
};

export default SplitButton;
