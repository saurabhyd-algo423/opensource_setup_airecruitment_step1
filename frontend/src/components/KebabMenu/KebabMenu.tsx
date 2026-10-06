// Reusable three-dot (kebab) menu that renders above any card or row; portal-based to avoid clipping
import React, { useState, useEffect, useRef, useCallback } from "react";
import { createPortal } from "react-dom";
import { useLocation } from "react-router-dom";
import "./KebabMenu.scss";

export interface KebabMenuItem {
  /** Label shown in the dropdown */
  label: string;
  /** Called when the item is clicked */
  onClick: () => void;
  /** Extra CSS class, e.g. "kebab-item--danger" for Delete */
  className?: string;
  /** Hide this item from the menu entirely */
  hidden?: boolean;
}

interface KebabMenuProps {
  /** Accessible name for the dots button, e.g. "Options for <JD name>" */
  ariaLabel: string;
  items: KebabMenuItem[];
}

const MENU_WIDTH = 150;

const KebabMenu: React.FC<KebabMenuProps> = ({ ariaLabel, items }) => {
  const [open, setOpen] = useState(false);
  const [menuStyle, setMenuStyle] = useState<React.CSSProperties>({});
  const btnRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLUListElement>(null);
  const location = useLocation();

  const visibleItems = items.filter((i) => !i.hidden);

  // Close when navigating to a different page
  useEffect(() => {
    setOpen(false);
  }, [location.pathname]);

  // Close on Esc
  useEffect(() => {
    if (!open) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("keydown", handleKey);
    return () => document.removeEventListener("keydown", handleKey);
  }, [open]);

  // Close on outside click
  useEffect(() => {
    if (!open) return;
    const handleClick = (e: MouseEvent) => {
      if (
        menuRef.current &&
        !menuRef.current.contains(e.target as Node) &&
        btnRef.current &&
        !btnRef.current.contains(e.target as Node)
      ) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClick);
    return () => document.removeEventListener("mousedown", handleClick);
  }, [open]);

  // Position menu in a portal so it is never clipped by card overflow
  const positionMenu = useCallback(() => {
    if (!btnRef.current) return;
    const rect = btnRef.current.getBoundingClientRect();
    const approxMenuHeight = visibleItems.length * 40 + 8;
    const spaceBelow = window.innerHeight - rect.bottom;
    const openUpward = spaceBelow < approxMenuHeight && rect.top > approxMenuHeight;

    let left = rect.right - MENU_WIDTH;
    if (left < 4) left = 4;

    const style: React.CSSProperties = {
      position: "fixed",
      width: MENU_WIDTH,
      left,
      zIndex: 99999,
    };

    if (openUpward) {
      style.bottom = window.innerHeight - rect.top;
    } else {
      style.top = rect.bottom + 4;
    }

    setMenuStyle(style);
  }, [visibleItems.length]);

  const handleToggle = (e: React.MouseEvent) => {
    e.stopPropagation();
    if (!open) positionMenu();
    setOpen((prev) => !prev);
  };

  const handleItemClick = (e: React.MouseEvent, item: KebabMenuItem) => {
    e.stopPropagation();
    setOpen(false);
    item.onClick();
  };

  return (
    <>
      <button
        ref={btnRef}
        type="button"
        className={`kebab-btn${open ? " kebab-btn--open" : ""}`}
        aria-label={ariaLabel}
        aria-expanded={open}
        aria-haspopup="menu"
        onClick={handleToggle}
      >
        <span className="kebab-dots">⋮</span>
      </button>

      {open &&
        createPortal(
          <ul
            ref={menuRef}
            className="kebab-menu"
            role="menu"
            style={menuStyle}
          >
            {visibleItems.map((item, idx) => (
              <li key={idx} role="none">
                <button
                  type="button"
                  role="menuitem"
                  className={`kebab-item${item.className ? ` ${item.className}` : ""}`}
                  onClick={(e) => handleItemClick(e, item)}
                >
                  {item.label}
                </button>
              </li>
            ))}
          </ul>,
          document.body
        )}
    </>
  );
};

export default KebabMenu;
