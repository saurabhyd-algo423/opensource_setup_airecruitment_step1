import { toast } from "react-toastify";

/* ================= SESSION HANDLER ================= */

export const handleSessionExpired = () => {
  localStorage.removeItem("token");
  toast.error("Session expired. Please login again.");
  window.location.href = "/";
};

/* ================= AUTH FETCH ================= */

export const authFetch = async (
  url: string,
  options: RequestInit = {}
) => {
  const token = localStorage.getItem("token");

  if (!token) {
    handleSessionExpired();
    throw new Error("No token");
  }

  try {
    const response = await fetch(url, {
      ...options,
      headers: {
        ...(options.headers || {}),
        Authorization: `Bearer ${token}`,
      },
    });

    if (response.status === 401) {
      handleSessionExpired();
      throw new Error("Unauthorized");
    }

    return response;

  } catch (error: any) {
    console.error("API Error:", error);
    throw error;
  }
};