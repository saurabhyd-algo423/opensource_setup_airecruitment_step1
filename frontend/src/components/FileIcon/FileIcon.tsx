// Shared file icon — 120×140 fixed size, red PDF strip or blue W, no emoji.
// Name slot below: one line, ellipsis, full name shown in a white tooltip on hover.
import React from "react";
import "./FileIcon.scss";

interface FileIconProps {
  /** Raw filename used to detect .doc/.docx vs PDF */
  filename: string;
  /** Display name shown in the name slot (may differ from filename) */
  displayName: string;
}

const isWord = (name: string) =>
  /\.(doc|docx)$/i.test(name);

const FileIcon: React.FC<FileIconProps> = ({ filename, displayName }) => {
  const word = isWord(filename);

  return (
    <div className="fi-root">
      {/* Fixed-size icon body */}
      <div className="fi-body">
        {/* Dog-ear fold */}
        <div className="fi-fold" />

        {/* Type badge */}
        {word ? (
          <div className="fi-badge fi-badge--word">W</div>
        ) : (
          <div className="fi-badge fi-badge--pdf">PDF</div>
        )}
      </div>

      {/* One-line name slot with tooltip */}
      <div className="fi-name-wrap">
        <span className="fi-name" title={displayName}>
          {displayName}
        </span>
        <span className="fi-tooltip" aria-hidden="true">
          {displayName}
        </span>
      </div>
    </div>
  );
};

export default FileIcon;
