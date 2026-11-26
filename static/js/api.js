const TOKEN_KEY = "ns_token";
const USER_KEY = "ns_user";

export function saveSession(token, user) {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function getUser() {
  try {
    return JSON.parse(localStorage.getItem(USER_KEY) || "null");
  } catch {
    return null;
  }
}

export function clearSession() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

export function roleHome(role) {
  const map = {
    citizen: "/citizen",
    university: "/university",
    funder: "/funder",
    government: "/government",
  };
  return map[role] || "/login";
}

export async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (!(options.body instanceof FormData) && options.body && typeof options.body === "object") {
    headers["Content-Type"] = "application/json";
    options = { ...options, body: JSON.stringify(options.body) };
  }
  const res = await fetch(path, { ...options, headers, credentials: "same-origin" });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401) {
    clearSession();
    if (!location.pathname.startsWith("/login")) location.href = "/login";
  }
  if (!res.ok) {
    const err = new Error(data.error || "Something went wrong.");
    err.data = data;
    err.status = res.status;
    throw err;
  }
  return data;
}

export function requireRole(...roles) {
  const user = getUser();
  const token = getToken();
  if (!user || !token) {
    location.href = "/login";
    return null;
  }
  if (roles.length && !roles.includes(user.role)) {
    location.href = roleHome(user.role);
    return null;
  }
  return user;
}

export function logout() {
  fetch("/api/auth/logout", { method: "POST", credentials: "same-origin" }).finally(() => {
    clearSession();
    location.href = "/login";
  });
}
