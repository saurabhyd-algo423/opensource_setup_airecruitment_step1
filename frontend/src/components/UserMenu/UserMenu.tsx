// Navbar user menu: shows initials, first name, chevron (role pill removed from trigger); dropdown has full name, role pill, Log out.
import React, { useState, useEffect, useRef } from "react";
import { useLocation } from "react-router-dom";
import "./UserMenu.scss";

interface UserMenuProps {
  /** Display label for the username (first name or full username). */
  username: string | null;
  /** Role string as returned by the backend (e.g. "admin", "viewer"). */
  role: string | null;
  /** Called when the user clicks Log out. Use exactly the same function as the old LOGOUT button. */
  onLogout: () => void;
  /** Loading state passed from the logout handler. */
  logoutLoading?: boolean;
}

/** Derive up to 2 initials from a username string. */
function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/);
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

/** Return first word of a name. */
function getFirstName(name: string): string {
  return name.trim().split(/\s+/)[0];
}

const UserMenu: React.FC<UserMenuProps> = ({ username, role, onLogout, logoutLoading }) => {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const location = useLocation();

  // Resolve display values — never show "undefined"
  const displayName = username || role || "User";
  const initials = getInitials(displayName);
  const firstName = getFirstName(displayName);
  const displayRole = role || "";

  // Capitalise role for display (e.g. "admin" → "Admin")
  const roleLabel = displayRole
    ? displayRole.charAt(0).toUpperCase() + displayRole.slice(1)
    : "";

  // Close on page navigation
  useEffect(() => {
    setOpen(false);
  }, [location.pathname]);

  // Close on Esc
  useEffect(() => {
    if (!open) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        triggerRef.current?.focus();
      }
    };
    document.addEventListener("keydown", handleKey);
    return () => document.removeEventListener("keydown", handleKey);
  }, [open]);

  // Close on outside mousedown
  useEffect(() => {
    if (!open) return;
    const handleClick = (e: MouseEvent) => {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(e.target as Node) &&
        triggerRef.current &&
        !triggerRef.current.contains(e.target as Node)
      ) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClick);
    return () => document.removeEventListener("mousedown", handleClick);
  }, [open]);

  const handleLogout = () => {
    setOpen(false);
    onLogout();
  };

  return (
    <div className="user-menu-wrapper">
      {/* Trigger button */}
      <button
        ref={triggerRef}
        type="button"
        className={`user-menu-trigger${open ? " user-menu-trigger--open" : ""}`}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`Signed in as ${displayName}${roleLabel ? `, ${roleLabel}` : ""}`}
        onClick={() => setOpen((prev) => !prev)}
      >
        {/* Initials badge */}
        <span className="um-avatar" aria-hidden="true">
          {initials}
        </span>

        {/* First name — hidden below 1250 px via CSS */}
        <span className="um-firstname">{firstName}</span>

        {/* Role pill removed from trigger — kept in dropdown only */}

        {/* Chevron */}
        <svg
          className={`um-chevron${open ? " um-chevron--up" : ""}`}
          width="12"
          height="12"
          viewBox="0 0 12 12"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <polyline points="2 4 6 8 10 4" />
        </svg>
      </button>

      {/* Dropdown */}
      {open && (
        <div
          ref={dropdownRef}
          className="um-dropdown"
          role="menu"
          aria-label="User menu"
        >
          {/* Identity section */}
          <div className="um-identity">
            <span className="um-identity-name">{displayName}</span>
            {roleLabel && (
              <span
                className={`um-role-pill${displayRole.toLowerCase() === "admin" ? " um-role-pill--admin" : ""}`}
              >
                {roleLabel}
              </span>
            )}
          </div>

          <div className="um-divider" />

          {/* Log out item */}
          <button
            type="button"
            className="um-item um-item--logout"
            role="menuitem"
            onClick={handleLogout}
            disabled={logoutLoading}
          >
            {logoutLoading ? "Logging out\u2026" : "Log out"}
          </button>
        </div>
      )}
    </div>
  );
};

export default UserMenu;
