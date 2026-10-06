// Reusable bulk-download dropdown menu for Screening and Evaluation pages
import React, { useState, useEffect, useRef, useCallback } from "react";
import { createPortal } from "react-dom";
import { useLocation } from "react-router-dom";
import { toast } from "react-toastify";
import "./BulkDownloadMenu.scss";

// -- Types --

export type BulkPageType = "screening" | "evaluation";

/** Minimal candidate shape this component needs. */
export interface BulkCandidate {
  id: string;
  name: string;
  resumeAvailable: boolean;
  reportAvailable: boolean;
}

interface BulkDownloadMenuProps {
  /** IDs of selected rows. */
  selectedIds: string[];
  /** Candidates and their available document types. */
  candidates: BulkCandidate[];
  /** Which page context: determines menu labels and backend endpoint. */
  pageType: BulkPageType;
  /** Job-title fragment used in zip filenames, e.g. "Senior_Engineer". */
  jobTitle?: string;
}

// -- Constants --

const API_BASE =
  import.meta.env.VITE_API_BASE_URL ||
  "https://algo-recruitment-backend.niceflower-8d4e931c.eastus.azurecontainerapps.io";

const MENU_WIDTH = 260;

// -- Helpers --

function todayStr(): string {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function sanitise(s: string): string {
  return (s || "").trim().replace(/[^\w-]+/g, "_").replace(/^_+|_+$/, "") || "Files";
}

// -- Menu item definitions --

interface MenuItem {
  label: string;
  type: "resumes" | "reports" | "both";
  zipSuffix: string;
}

const SCREENING_ITEMS: MenuItem[] = [
  { label: "Resumes",                     type: "resumes", zipSuffix: "Resumes" },
  { label: "Screening reports",           type: "reports", zipSuffix: "Screening_Reports" },
  { label: "Resumes + Screening reports", type: "both",    zipSuffix: "Resumes_and_Screening_Reports" },
];

const EVALUATION_ITEMS: MenuItem[] = [
  { label: "Resumes",                      type: "resumes", zipSuffix: "Resumes" },
  { label: "Interview reports",            type: "reports", zipSuffix: "Interview_Reports" },
  { label: "Resumes + Interview reports",  type: "both",    zipSuffix: "Resumes_and_Interview_Reports" },
];

// -- Component --

const BulkDownloadMenu: React.FC<BulkDownloadMenuProps> = ({
  selectedIds,
  candidates,
  pageType,
  jobTitle,
}) => {
  const [open, setOpen] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [menuStyle, setMenuStyle] = useState<React.CSSProperties>({});

  const btnRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLUListElement>(null);
  const location = useLocation();

  const isDisabled = selectedIds.length === 0 || downloading;
  const menuItems = pageType === "screening" ? SCREENING_ITEMS : EVALUATION_ITEMS;
  const endpoint =
    pageType === "screening"
      ? `${API_BASE}/download-resumes`
      : `${API_BASE}/download-evaluation-reports`;

  const selected = new Set(selectedIds);
  const resumeCount = candidates.filter(
    (candidate) => selected.has(candidate.id) && candidate.resumeAvailable
  ).length;
  const reportCount = candidates.filter(
    (candidate) => selected.has(candidate.id) && candidate.reportAvailable
  ).length;

  // Close on navigation
  useEffect(() => { setOpen(false); }, [location.pathname]);

  // Focus the first option when the menu opens.
  useEffect(() => {
    if (!open) return;
    menuRef.current?.querySelector<HTMLButtonElement>('[role="menuitem"]')?.focus();
  }, [open]);

  // Close on Esc
  useEffect(() => {
    if (!open) return;
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape") { setOpen(false); btnRef.current?.focus(); }
    };
    document.addEventListener("keydown", handler);
    return () => document.removeEventListener("keydown", handler);
  }, [open]);

  // Close on outside click
  useEffect(() => {
    if (!open) return;
    const handler = (e: MouseEvent) => {
      if (
        menuRef.current && !menuRef.current.contains(e.target as Node) &&
        btnRef.current  && !btnRef.current.contains(e.target as Node)
      ) { setOpen(false); }
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, [open]);

  // Position dropdown via portal (same pattern as KebabMenu)
  const positionMenu = useCallback(() => {
    if (!btnRef.current) return;
    const rect = btnRef.current.getBoundingClientRect();
    const approxMenuHeight = menuItems.length * 44 + 12;
    const spaceBelow = window.innerHeight - rect.bottom;
    const openUpward = spaceBelow < approxMenuHeight && rect.top > approxMenuHeight;
    let left = rect.left;
    if (left + MENU_WIDTH > window.innerWidth - 4) left = window.innerWidth - MENU_WIDTH - 4;
    if (left < 4) left = 4;
    const style: React.CSSProperties = { position: "fixed", width: MENU_WIDTH, left, zIndex: 99999 };
    if (openUpward) { style.bottom = window.innerHeight - rect.top; } else { style.top = rect.bottom + 4; }
    setMenuStyle(style);
  }, [menuItems.length]);

  const handleToggle = () => {
    if (isDisabled) return;
    if (!open) positionMenu();
    setOpen((prev) => !prev);
  };

  const handleMenuKeyDown = (e: React.KeyboardEvent<HTMLUListElement>) => {
    const items = Array.from(
      menuRef.current?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]') ?? []
    );
    const currentIndex = items.indexOf(document.activeElement as HTMLButtonElement);
    let nextIndex: number | undefined;

    if (e.key === "ArrowDown") nextIndex = (currentIndex + 1) % items.length;
    else if (e.key === "ArrowUp") nextIndex = (currentIndex - 1 + items.length) % items.length;
    else if (e.key === "Home") nextIndex = 0;
    else if (e.key === "End") nextIndex = items.length - 1;

    if (nextIndex !== undefined && items.length > 0) {
      e.preventDefault();
      items[nextIndex].focus();
    }
  };

  // -- Download logic --

  const handleDownload = async (item: MenuItem) => {
    setOpen(false);
    setDownloading(true);

    const token = localStorage.getItem("token");
    if (!token) {
      toast.error("Session expired. Please log in again.");
      window.location.href = "/";
      setDownloading(false);
      return;
    }

    // Build a descriptive zip name
    const titlePart = sanitise(jobTitle || "All_JDs");
    const datePart = todayStr();
    const zipName = titlePart
      ? `${item.zipSuffix}_${titlePart}_${datePart}.zip`
      : `${item.zipSuffix}_${datePart}.zip`;

    try {
      const res = await fetch(`${endpoint}?type=${item.type}`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify(selectedIds),
      });

      if (res.status === 401) {
        localStorage.removeItem("token");
        toast.error("Session expired. Please log in again.");
        window.location.href = "/";
        return;
      }

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Download failed" }));
        toast.error(err.detail || "Download failed");
        return;
      }

      // Read partial-success headers BEFORE consuming the body
      const skippedHeader = res.headers.get("X-Skipped-Count");
      const totalHeader   = res.headers.get("X-Total-Requested");

      const blob = await res.blob();

      // Prefer filename from Content-Disposition header
      let filename = zipName;
      const disposition = res.headers.get("Content-Disposition");
      if (disposition && !res.headers.get("Content-Type")?.includes("zip")) {
        const m = disposition.match(/filename=["']?([^"';]+)["']?/i);
        if (m?.[1]) filename = m[1].trim();
      }

      // Trigger browser download
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.setAttribute("download", filename);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);

      // Partial-success toast
      if (skippedHeader && totalHeader) {
        const skipped = parseInt(skippedHeader, 10);
        const total   = parseInt(totalHeader, 10);
        if (skipped > 0) {
          const fileType = item.type === "both"
            ? "files"
            : item.type === "reports"
              ? "reports"
              : "resumes";
          toast.warning(
            `${total - skipped} of ${total} ${fileType} downloaded, ${skipped} not available.`
          );
        } else {
          toast.success("Files downloaded successfully.");
        }
      } else {
        toast.success("Files downloaded successfully.");
      }
    } catch (err) {
      console.error("Bulk download error:", err);
      toast.error("Error during download. Please try again.");
    } finally {
      setDownloading(false);
    }
  };

  // -- Render --

  const btnLabel = downloading
    ? "Downloading\u2026"
    : `Download Selected (${selectedIds.length}) \u25be`;

  return (
    <>
      <button
        ref={btnRef}
        type="button"
        id="bulk-download-trigger"
        className={[
          "bulk-dl-trigger",
          open ? "bulk-dl-trigger--open" : "",
          isDisabled ? "bulk-dl-trigger--disabled" : "",
        ]
          .filter(Boolean)
          .join(" ")}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`Download ${selectedIds.length} selected items`}
        disabled={isDisabled}
        onClick={handleToggle}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown" && !isDisabled) {
            event.preventDefault();
            if (!open) {
              positionMenu();
              setOpen(true);
            }
          }
        }}
      >
        {btnLabel}
      </button>

      {open &&
        createPortal(
          <ul
            ref={menuRef}
            className="bulk-dl-menu"
            role="menu"
            aria-label="Choose download type"
            style={menuStyle}
            onKeyDown={handleMenuKeyDown}
          >
            {menuItems.map((item) => (
              <li key={item.type} role="none">
                <button
                  type="button"
                  role="menuitem"
                  className="bulk-dl-item"
                  onClick={() => {
                    btnRef.current?.focus();
                    void handleDownload(item);
                  }}
                >
                  <span className="bulk-dl-item-label">{item.label}</span>
                  {(() => {
                    const count = item.type === "resumes"
                      ? resumeCount
                      : item.type === "reports"
                        ? reportCount
                        : resumeCount + reportCount;
                    return (
                  <span className="bulk-dl-item-count">
                    {count} {count === 1 ? "file" : "files"}
                  </span>
                    );
                  })()}
                </button>
              </li>
            ))}
          </ul>,
          document.body
        )}
    </>
  );
};

export default BulkDownloadMenu;
