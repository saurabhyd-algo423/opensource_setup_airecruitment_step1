import { useEffect, useRef, useState, type RefObject } from "react";
import { createPortal } from "react-dom";
import { FaCheck, FaCopy, FaTimes } from "react-icons/fa";
import "./ContactPopup.scss";

interface ContactPopupProps {
  anchorRect: DOMRect;
  triggerRef: RefObject<HTMLButtonElement | null>;
  name: string;
  email: string;
  mobile: string;
  location: string;
  onClose: () => void;
}

type CopyField = "email" | "mobile";

// Displays candidate contact details with copy and contact links.
const ContactPopup = ({
  anchorRect,
  triggerRef,
  name,
  email,
  mobile,
  location,
  onClose,
}: ContactPopupProps) => {
  const popupRef = useRef<HTMLDivElement>(null);
  const [copiedField, setCopiedField] = useState<CopyField | null>(null);
  const hasEmail = Boolean(email && email !== "N/A" && email !== "-");
  const hasMobile = Boolean(mobile && mobile !== "N/A" && mobile !== "-");
  const left = Math.max(12, Math.min(anchorRect.left, window.innerWidth - 332));
  const top = Math.max(12, Math.min(anchorRect.bottom + 8, window.innerHeight - 220));

  useEffect(() => {
    const handlePointerDown = (event: PointerEvent) => {
      const target = event.target as Node;
      if (!popupRef.current?.contains(target) && !triggerRef.current?.contains(target)) {
        onClose();
      }
    };

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };

    const handleScroll = (event: Event) => {
      if (!popupRef.current?.contains(event.target as Node)) onClose();
    };

    document.addEventListener("pointerdown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    document.addEventListener("scroll", handleScroll, true);
    window.addEventListener("resize", onClose);

    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
      document.removeEventListener("scroll", handleScroll, true);
      window.removeEventListener("resize", onClose);
    };
  }, [onClose, triggerRef]);

  const copyValue = async (field: CopyField, value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedField(field);
    } catch {
      setCopiedField(null);
    }
  };

  const popup = (
    <div
      ref={popupRef}
      className="candidate-contact-popup"
      role="dialog"
      aria-label={`${name} contact details`}
      style={{ top, left }}
    >
      <div className="candidate-contact-popup-header">
        <h3>Contact details</h3>
        <button
          type="button"
          className="candidate-contact-close"
          aria-label="Close contact details"
          onClick={onClose}
        >
          <FaTimes aria-hidden="true" />
        </button>
      </div>
      <dl className="candidate-contact-list">
        <div className="candidate-contact-row">
          <dt>Email</dt>
          <dd>
            {hasEmail ? <a href={`mailto:${email}`}>{email}</a> : "—"}
          </dd>
          {hasEmail && (
            <button
              type="button"
              className="candidate-contact-copy"
              aria-label={copiedField === "email" ? "Email copied" : "Copy email"}
              title={copiedField === "email" ? "Copied" : "Copy email"}
              onClick={() => copyValue("email", email)}
            >
              {copiedField === "email" ? <FaCheck aria-hidden="true" /> : <FaCopy aria-hidden="true" />}
            </button>
          )}
        </div>
        <div className="candidate-contact-row">
          <dt>Mobile</dt>
          <dd>
            {hasMobile ? (
              <a href={`tel:${mobile.replace(/[^\d+]/g, "")}`}>{mobile}</a>
            ) : "—"}
          </dd>
          {hasMobile && (
            <button
              type="button"
              className="candidate-contact-copy"
              aria-label={copiedField === "mobile" ? "Mobile copied" : "Copy mobile"}
              title={copiedField === "mobile" ? "Copied" : "Copy mobile"}
              onClick={() => copyValue("mobile", mobile)}
            >
              {copiedField === "mobile" ? <FaCheck aria-hidden="true" /> : <FaCopy aria-hidden="true" />}
            </button>
          )}
        </div>
        <div className="candidate-contact-row candidate-contact-location-row">
          <dt>Location</dt>
          <dd>{location || "—"}</dd>
        </div>
      </dl>
    </div>
  );

  return createPortal(popup, document.body);
};

export default ContactPopup;