// Shared file icon — 120×140 fixed size, lavender page SVG with folded corner,
// grey text lines, and bold PDF strip or Word box.
// Name slot below: one line, ellipsis, structured hover box opening downward.
import React, { useRef, useState } from "react";
import "./FileIcon.scss";

interface FileIconProps {
  /** Raw filename used to detect .doc/.docx vs PDF */
  filename: string;
  /** Display name shown in the name slot (may differ from filename) */
  displayName: string;
}

const isWord = (name: string) => /\.(doc|docx)$/i.test(name);

/**
 * Formats a raw file or entity name into a clean, human-readable display title:
 * - Removes file extension (.pdf, .docx, etc.)
 * - Removes long trailing ID code (hex-and-dash UUID or trailing hex string)
 * - Replaces underscores with spaces
 */
export const formatReadableTitle = (name: string): string => {
  if (!name) return "";

  // 1. Remove file extension
  let clean = name.replace(/\.[a-zA-Z0-9]+$/, "");

  // 2. Remove long trailing ID code if not the entire name
  const isEntirelyId =
    /^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/i.test(clean) ||
    /^[0-9a-fA-F-]{16,}$/i.test(clean);

  if (!isEntirelyId) {
    clean = clean.replace(/[-_][0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/i, "");
    clean = clean.replace(/[-_][0-9a-fA-F-]{16,}$/i, "");
    clean = clean.replace(/[-_][0-9a-fA-F]{12,}$/i, "");
  }

  // 3. Replace underscores with spaces
  clean = clean.replace(/_/g, " ");

  // 4. Collapse extra whitespace and trim
  return clean.replace(/\s+/g, " ").trim();
};

const FileIcon: React.FC<FileIconProps> = ({ filename, displayName }) => {
  const word = isWord(filename || displayName);
  const readableTitle = formatReadableTitle(displayName || filename);
  const wrapRef = useRef<HTMLDivElement>(null);
  const [placement, setPlacement] = useState<"center" | "left" | "right">("center");

  const handleMouseEnter = () => {
    if (wrapRef.current) {
      const rect = wrapRef.current.getBoundingClientRect();
      const viewportWidth = window.innerWidth;
      const centerX = rect.left + rect.width / 2;

      // Tooltip max-width is 260px (half is 130px). Keep inside screen margins.
      if (centerX + 135 > viewportWidth - 16) {
        setPlacement("right");
      } else if (centerX - 135 < 16) {
        setPlacement("left");
      } else {
        setPlacement("center");
      }
    }
  };

  return (
    <div className="fi-root">
      {/* Fixed 120×140 icon body with lavender page SVG */}
      <div className="fi-body">
        {word ? (
          <svg viewBox="0 0 120 140" className="fi-svg" aria-hidden="true">
            <path
              d="M18 4h58l30 30v98a4 4 0 0 1-4 4H18a4 4 0 0 1-4-4V8a4 4 0 0 1 4-4z"
              fill="#ece6f6"
              stroke="#d6cce6"
              strokeWidth="2"
            />
            <path d="M76 4v26a4 4 0 0 0 4 4h26z" fill="#d3c8e2" />
            <rect x="20" y="46" width="44" height="44" rx="4" fill="#1e40af" />
            <text
              x="42"
              y="78"
              fontSize="32"
              fontWeight="700"
              fill="#fff"
              textAnchor="middle"
              fontFamily="Arial, sans-serif"
            >
              W
            </text>
            <rect x="72" y="52" width="26" height="5" rx="2.5" fill="#9b93a8" />
            <rect x="72" y="64" width="26" height="5" rx="2.5" fill="#9b93a8" />
            <rect x="72" y="76" width="18" height="5" rx="2.5" fill="#9b93a8" />
            <rect x="30" y="104" width="60" height="5" rx="2.5" fill="#9b93a8" />
            <rect x="30" y="116" width="38" height="5" rx="2.5" fill="#9b93a8" />
          </svg>
        ) : (
          <svg viewBox="0 0 120 140" className="fi-svg" aria-hidden="true">
            <path
              d="M18 4h58l30 30v98a4 4 0 0 1-4 4H18a4 4 0 0 1-4-4V8a4 4 0 0 1 4-4z"
              fill="#ece6f6"
              stroke="#d6cce6"
              strokeWidth="2"
            />
            <path d="M76 4v26a4 4 0 0 0 4 4h26z" fill="#d3c8e2" />
            <rect x="0" y="48" width="120" height="40" rx="4" fill="#ff0000"/>
            <text
              x="60"
              y="78"
              fontSize="28"
              fontWeight="700"
              fill="#fff"
              textAnchor="middle"
              fontFamily="Arial, sans-serif"
            >
              PDF
            </text>
            <rect x="30" y="104" width="60" height="5" rx="2.5" fill="#9b93a8" />
            <rect x="30" y="116" width="38" height="5" rx="2.5" fill="#9b93a8" />
          </svg>
        )}
      </div>

      {/* One-line name slot with downward-opening structured hover box */}
      <div
        className="fi-name-wrap"
        ref={wrapRef}
        onMouseEnter={handleMouseEnter}
      >
        <span className="fi-name">{readableTitle}</span>
        <span
          className={`fi-tooltip fi-tooltip--${placement}`}
          aria-hidden="true"
        >
          {readableTitle}
        </span>
      </div>
    </div>
  );
};

export default FileIcon;
