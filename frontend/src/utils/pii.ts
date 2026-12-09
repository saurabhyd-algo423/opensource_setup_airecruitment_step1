const getTokenPayload = (): Record<string, unknown> | null => {
  const token = localStorage.getItem("token");
  if (!token) return null;

  try {
    const payload = token.split(".")[1];
    if (!payload) return null;
    return JSON.parse(atob(payload.replace(/-/g, "+").replace(/_/g, "/")));
  } catch {
    return null;
  }
};

export const getUserRole = (): string | null => {
  const storedRole = localStorage.getItem("user_role") || localStorage.getItem("role");
  if (storedRole) return storedRole;

  const payload = getTokenPayload();
  const role = payload?.role ?? payload?.user_role;
  return typeof role === "string" ? role : null;
};

export const isAdmin = (): boolean => getUserRole()?.toLowerCase() === "admin";

/** Returns the logged-in username. Reads localStorage first, falls back to JWT sub. */
export const getUsername = (): string | null => {
  const stored = localStorage.getItem("username");
  if (stored) return stored;
  const payload = getTokenPayload();
  const sub = payload?.sub;
  return typeof sub === "string" ? sub : null;
};
