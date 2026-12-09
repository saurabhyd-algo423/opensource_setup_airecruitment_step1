import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { FaUser, FaLock } from "react-icons/fa";
import logo from "../assets/algologo.png";
import "./Login.scss";
import { toast } from "react-toastify";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

const Login = () => {
  const navigate = useNavigate();

  const [email, setEmail] = useState<string>("");
  const [password, setPassword] = useState<string>("");
  const [error, setError] = useState<string>("");
  const [loading, setLoading] =useState<boolean>(false);

  const handleLogin = async(e: React.FormEvent) => {
    e.preventDefault();
    const username = email.trim();

    // validation
    if (!username || !password) {
      setError("Please fill all fields");
      return;
    }

    setError("");
    setLoading(true);

    try {
      const response = await fetch(`${API_BASE_URL}/login`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          username, // API expects username
          password: password,
        }),
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => null);
        const message = typeof errorData?.detail === "string"
          ? errorData.detail
          : `Login failed (${response.status})`;
        throw new Error(message);
      }

      const data = await response.json();

      // Save JWT token
      localStorage.setItem("token", data.access_token);
      localStorage.setItem("token_type", data.token_type);
      if (typeof data.role === "string") {
        localStorage.setItem("user_role", data.role);
      } else {
        localStorage.removeItem("user_role");
      }
      if (typeof data.username === "string") {
        localStorage.setItem("username", data.username);
      } else {
        localStorage.removeItem("username");
      }

      toast.success("Login successful");

      // redirect
      navigate("/dashboard");

    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  };

  return (
  <div className="login-container">
    <div className="login-card">
        <img
    src={logo}
    alt="Company Logo"
    className="logo"
  />
      <h2>AI-Based Recruiting</h2>

      {error && <p className="error">{error}</p>}

      <form onSubmit={handleLogin} >
        {/* Email */}
        <div className="input-group">
          <FaUser className="icon" />
          <input
            type="text"
            placeholder="Enter Username"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </div>

        {/* Password */}
        <div className="input-group">
          <FaLock className="icon" />
          <input
            type="password"
            placeholder="Enter Password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>

        <button type="submit" disabled={loading}>{loading ? "Logging in..." : "Login"}</button>
      </form>
    </div>
  </div>
);

};

export default Login;
