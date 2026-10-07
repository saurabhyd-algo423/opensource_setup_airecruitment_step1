import "./Navbar.scss";
import logo from "../../assets/algologo.png";
import { useNavigate, useLocation } from "react-router-dom";
import { useState, useEffect, useRef } from "react";
import { toast } from "react-toastify";
import { isAdmin, getUsername, getUserRole } from "../../utils/pii";
import UserMenu from "../UserMenu/UserMenu";

// ─── Interview backend URL (where notifications are served from) ───────────────
const INTERVIEW_API = import.meta.env.VITE_INTERVIEW_API;
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL;

interface Notification {
  id: string;
  candidate: string;
  role: string;
  score: number;
  rating: string;
  pdf_url: string;
  read: boolean;
  created_at: string;
}

// ─── Nav tab definitions ───────────────────────────────────────────────────────
// Add a new tab here with one object. "adminOnly: true" hides the tab from non-admins.
// A "Cost Dashboard" tab (or any future tab) is a single-line addition to this array.
interface NavTab {
  label: string;
  path: string;
  /** Extra paths that also make this tab "active" */
  activePaths?: string[];
  adminOnly?: boolean;
}

const NAV_TABS: NavTab[] = [
  { label: "JOB DESCRIPTIONS", path: "/jds", activePaths: ["/selected-resumes"] },
  { label: "RESUMES", path: "/resumes" },
  { label: "SCHEDULED INTERVIEWS", path: "/scheduled-interviews" },
  { label: "EVALUATION", path: "/evaluation" },
  { label: "USER MANAGEMENT", path: "/users", adminOnly: true },
];

const Navbar = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const [loading, setLoading] = useState(false);

  // ── Notification state ──────────────────────────────────────────────────────
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [bellOpen, setBellOpen] = useState(false);
  const bellRef = useRef<HTMLDivElement>(null);
  const lastAlertedNotificationId = useRef<string | null>(null);
  const hasFetchedOnce = useRef(false);

  const unreadCount = notifications.filter((n) => !n.read).length;
  const hasUnread = notifications.some((n) => !n.read);

  // Poll every 30 seconds for new notifications
  useEffect(() => {
    const fetchNotifications = async () => {
      try {
        const res = await fetch(`${INTERVIEW_API}/api/notifications`, {
          headers: { Accept: "application/json" },
        });
        if (!res.ok) {
          console.warn("Notification fetch failed", res.status);
          return;
        }

        const data = await res.json();
        if (!Array.isArray(data.notifications)) {
          setNotifications([]);
          return;
        }

        const notificationsFromServer = data.notifications as Notification[];

        if (hasFetchedOnce.current) {
          const unreadNotifications = notificationsFromServer.filter((n) => !n.read);
          if (unreadNotifications.length > 0) {
            const latestUnread = unreadNotifications[0];
            if (latestUnread.id !== lastAlertedNotificationId.current) {
              toast.info(
                `${latestUnread.candidate} completed the interview for ${latestUnread.role}`,
                { position: "bottom-right", autoClose: 5000, pauseOnHover: true }
              );
              lastAlertedNotificationId.current = latestUnread.id;
            }
          }
        }

        setNotifications(notificationsFromServer);
        hasFetchedOnce.current = true;
      } catch (error) {
        console.warn("Notification fetch error", error);
      }
    };

    fetchNotifications();
    const iv = setInterval(fetchNotifications, 30_000);
    return () => clearInterval(iv);
  }, []);

  // Close bell dropdown when clicking outside
  useEffect(() => {
    const handleClick = (e: MouseEvent) => {
      if (bellRef.current && !bellRef.current.contains(e.target as Node)) {
        setBellOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClick);
    return () => document.removeEventListener("mousedown", handleClick);
  }, []);

  const toggleBell = async () => {
    const opening = !bellOpen;
    setBellOpen(opening);

    // Mark all unread as read when dropdown is opened
    if (opening && unreadCount > 0) {
      const unreadIds = notifications.filter((n) => !n.read).map((n) => n.id);
      try {
        await fetch(`${INTERVIEW_API}/api/notifications/mark-read`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ids: unreadIds }),
        });
        setNotifications((prev) => prev.map((n) => ({ ...n, read: true })));
      } catch (_) { }
    }
  };

  const formatTime = (isoStr: string) => {
    const diff = Math.floor((Date.now() - new Date(isoStr).getTime()) / 1000);
    if (diff < 60) return `${diff}s ago`;
    if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
    if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
    return `${Math.floor(diff / 86400)}d ago`;
  };

  // ── Logout ──────────────────────────────────────────────────────────────────
  const goToStatusDashboard = () => navigate("/status-dashboard");

  const handleLogout = async () => {
    setLoading(true);
    const token = localStorage.getItem("token");
    try {
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 3000);
      const res = await fetch(
        `${API_BASE_URL}/logout`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          signal: controller.signal,
        }
      );
      clearTimeout(timeout);
      if (res.status === 401) console.warn("Token already expired (401)");
    } catch (error: any) {
      if (error.name === "AbortError") console.log("Logout request timeout");
      else console.log("Logout API error:", error);
    } finally {
      localStorage.removeItem("token");
      localStorage.removeItem("user_role");
      localStorage.removeItem("role");
      localStorage.removeItem("username");
      setLoading(false);
      navigate("/");
    }
  };

  // ── Helpers ──────────────────────────────────────────────────────────────────
  const isTabActive = (tab: NavTab) => {
    if (location.pathname === tab.path) return true;
    if (tab.activePaths) {
      return tab.activePaths.some((p) => location.pathname.startsWith(p));
    }
    return false;
  };
  const isStatusDashboardActive = location.pathname === "/status-dashboard" || location.pathname.startsWith("/status/");

  // ── Render ──────────────────────────────────────────────────────────────────
  return (
    <>
      <div className="navbar">
        {/* Logo */}
        <div className="logo-section" onClick={() => navigate("/dashboard")}>
          <img src={logo} alt="Logo" />
        </div>

        {/* Nav links — driven by NAV_TABS array */}
        <div className="nav-links">
          {NAV_TABS.filter((tab) => !tab.adminOnly || isAdmin()).map((tab) => (
            <button
              key={tab.path}
              className={isTabActive(tab) ? "active" : ""}
              onClick={() => navigate(tab.path)}
            >
              {tab.label}
            </button>
          ))}
        </div>
        {/* Nav links */}
        <div className="nav-links">
          <button
            className={
              location.pathname === "/jds" ||
                location.pathname === "/selected-resumes"
                ? "active"
                : ""
            }
            onClick={() => navigate("/jds")}
          >
            JOB DESCRIPTIONS
          </button>

          <button
            className={location.pathname === "/resumes" ? "active" : ""}
            onClick={() => navigate("/resumes")}
          >
            RESUMES
          </button>

          <button
            className={
              location.pathname === "/scheduled-interviews" ? "active" : ""
            }
            onClick={() => navigate("/scheduled-interviews")}
          >
            SCHEDULED INTERVIEWS
          </button>

          <button
            className={location.pathname === "/evaluation" ? "active" : ""}
            onClick={() => navigate("/evaluation")}
          >
            EVALUATION
          </button>

          {isAdmin() && (
            <button
              className={location.pathname === "/users" ? "active" : ""}
              onClick={() => navigate("/users")}
            >
              USER MANAGEMENT
            </button>
          )}

          {isAdmin() && (
            <button
              className={location.pathname === "/cost-dashboard" ? "active" : ""}
              onClick={() => navigate("/cost-dashboard")}
            >
              COST DASHBOARD
            </button>
          )}
        </div>

        {/* Right actions */}
        <div className="right-actions">

          {/* Bell Notification */}
          <div className="bell-wrapper" ref={bellRef}>
            <button
              className={`bell-btn ${hasUnread ? "shake" : ""}`}
              onClick={toggleBell}
              title="Notifications"
            >
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none"
                stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
                <path d="M13.73 21a2 2 0 0 1-3.46 0" />
              </svg>
              {unreadCount > 0 && (
                <span className="bell-badge">{unreadCount > 9 ? "9+" : unreadCount}</span>
              )}
            </button>

            {bellOpen && (
              <div className="notification-dropdown">
                <div className="notif-header">
                  <span>Notifications</span>
                  <span className="notif-count">{notifications.length} total</span>
                </div>

                {notifications.length === 0 ? (
                  <div className="notif-empty">No notifications yet</div>
                ) : (
                  <ul className="notif-list">
                    {notifications.map((n) => (
                      <li key={n.id} className={`notif-item ${n.read ? "read" : "unread"}`}>
                        <div className="notif-dot" />
                        <div className="notif-body">
                          <p className="notif-title">
                            <strong>{n.candidate}</strong> completed the interview
                          </p>
                          <p className="notif-sub">
                            {n.role} &nbsp;·&nbsp; Score: {n.score}/100 &nbsp;·&nbsp;
                            <span className="notif-rating">{n.rating}</span>
                          </p>
                          <div className="notif-footer">
                            <span className="notif-time">{formatTime(n.created_at)}</span>

                          </div>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </div>

          <button
            className={`status-btn${isStatusDashboardActive ? " status-btn--active" : ""}`}
            onClick={goToStatusDashboard}
            aria-current={isStatusDashboardActive ? "page" : undefined}
          >
            Status Dashboard
          </button>

          {/* User menu — replaces standalone LOGOUT button */}
          <UserMenu
            username={getUsername()}
            role={getUserRole()}
            onLogout={handleLogout}
            logoutLoading={loading}
          />
        </div>
      </div>
      <div className="navbar-spacer" aria-hidden="true" />
    </>
  );
};

export default Navbar;
