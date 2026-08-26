import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "react-toastify";
import Navbar from "../components/Navbar/Navbar";
import { isAdmin } from "../utils/pii";
import "./UserManagement.scss";

interface User {
  id: string;
  username: string;
  role: string;
  is_active: boolean;
  last_active: string | null;
}

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ||
  "https://algo-recruitment-backend.niceflower-8d4e931c.eastus.azurecontainerapps.io";

const UserManagement = () => {
  const navigate = useNavigate();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("viewer");
  const [submitting, setSubmitting] = useState(false);
  const [users, setUsers] = useState<User[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [showCreateModal, setShowCreateModal] = useState(false);

  const fetchUsers = useCallback(async () => {
    const token = localStorage.getItem("token");
    if (!token) {
      toast.error("Session expired. Please login again.");
      navigate("/");
      return;
    }

    try {
      setLoading(true);
      const response = await fetch(`${API_BASE_URL}/users`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      const data = await response.json();
      if (response.status === 401) {
        localStorage.removeItem("token");
        navigate("/");
        return;
      }
      if (!response.ok) throw new Error(data.detail || "Failed to fetch users");
      setUsers(data.users || []);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Failed to fetch users");
    } finally {
      setLoading(false);
    }
  }, [navigate]);

  useEffect(() => {
    if (!isAdmin()) {
      navigate("/dashboard", { replace: true });
      return;
    }
    void fetchUsers();
  }, [fetchUsers, navigate]);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    const token = localStorage.getItem("token");
    if (!username.trim() || !password.trim()) {
      toast.error("Username and password are required");
      return;
    }
    if (!token) {
      navigate("/");
      return;
    }

    setSubmitting(true);
    try {
      const response = await fetch(`${API_BASE_URL}/register`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ username: username.trim(), password, role }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Failed to create user");
      toast.success(`User '${username}' created with role '${role}'`);
      setUsername("");
      setPassword("");
      setRole("viewer");
      setShowCreateModal(false);
      void fetchUsers();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Failed to create user");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteUser = async (usernameToDelete: string) => {
    if (!window.confirm(`Are you sure you want to delete user '${usernameToDelete}'?`)) return;
    const token = localStorage.getItem("token");
    if (!token) {
      navigate("/");
      return;
    }

    try {
      const response = await fetch(`${API_BASE_URL}/users/${encodeURIComponent(usernameToDelete)}`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}` },
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Failed to delete user");
      toast.success(data.message || "User deleted");
      void fetchUsers();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Failed to delete user");
    }
  };

  const filteredUsers = users.filter((user) =>
    user.username.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="dashboard">
      <Navbar />
      <main className="user-management-container">
        <section className="user-management-card">
          <div className="user-management-header">
            <div>
              <p className="eyebrow">ACCESS CONTROL</p>
              <h2>Manage Users</h2>
              <p className="section-description">Control who can use the recruitment workspace.</p>
            </div>
            <button className="submit-btn" onClick={() => setShowCreateModal(true)}>
              + Create User
            </button>
          </div>
          <div className="list-toolbar">
            <div className="user-count"><strong>{users.length}</strong> {users.length === 1 ? "account" : "accounts"}</div>
            <input className="search-box" type="search" placeholder="Search by username..." value={search} onChange={(event) => setSearch(event.target.value)} />
          </div>
          {loading ? <p className="empty-state">Loading users...</p> : filteredUsers.length === 0 ? <p className="empty-state">No users found</p> : (
            <div className="table-wrapper">
              <table className="user-table">
                <thead><tr><th>Username</th><th>Access level</th><th>Status</th><th>Actions</th></tr></thead>
                <tbody>{filteredUsers.map((user) => <tr key={user.id}>
                  <td><span className="user-avatar">{user.username.charAt(0).toUpperCase()}</span><strong>{user.username}</strong></td>
                  <td><span className={`role-badge ${user.role.toLowerCase()}`}>{user.role === "admin" ? "Administrator" : "Viewer"}</span></td>
                  <td><span className={`status-badge ${user.is_active ? "active" : "inactive"}`}><span />{user.is_active ? "Active" : "Inactive"}</span></td>
                  <td>{user.username === "admin" ? <span className="protected-label">Protected</span> : <button className="delete-btn" onClick={() => void handleDeleteUser(user.username)}>Delete</button>}</td>
                </tr>)}</tbody>
              </table>
            </div>
          )}
        </section>
      </main>
      {showCreateModal && <div className="modal-overlay" onClick={() => setShowCreateModal(false)}>
        <section className="user-management-card modal-card" onClick={(event) => event.stopPropagation()}>
          <div className="modal-heading">
            <p className="eyebrow">NEW ACCOUNT</p>
            <h2>Create New User</h2>
            <p className="section-description">Set credentials and choose the level of workspace access.</p>
          </div>
          <form onSubmit={handleSubmit}>
            <label>Username<input value={username} onChange={(event) => setUsername(event.target.value)} required /></label>
            <label>Password<input type="password" value={password} onChange={(event) => setPassword(event.target.value)} required /></label>
            <fieldset className="role-options">
              <legend>Access level</legend>
              <label className={role === "viewer" ? "selected" : ""}><input type="radio" name="role" value="viewer" checked={role === "viewer"} onChange={(event) => setRole(event.target.value)} /><span><strong>Viewer</strong><small>View recruitment data only</small></span></label>
              <label className={role === "admin" ? "selected" : ""}><input type="radio" name="role" value="admin" checked={role === "admin"} onChange={(event) => setRole(event.target.value)} /><span><strong>Administrator</strong><small>Full workspace and user access</small></span></label>
            </fieldset>
            <div className="modal-actions"><button type="submit" className="submit-btn" disabled={submitting}>{submitting ? "Creating..." : "Create User"}</button><button type="button" className="cancel-btn" onClick={() => setShowCreateModal(false)}>Cancel</button></div>
          </form>
        </section>
      </div>}
    </div>
  );
};

export default UserManagement;
