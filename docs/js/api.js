import { getApiBaseUrl } from "./config.js";

const TOKEN_STORAGE_KEY = "surya_grid_auth_token";
const ROLE_STORAGE_KEY  = "surya_grid_auth_role";

export function getStoredAuth() {
  return {
    token: sessionStorage.getItem(TOKEN_STORAGE_KEY) || "",
    role:  sessionStorage.getItem(ROLE_STORAGE_KEY)  || "user",
  };
}

export function setStoredAuth(token, role) {
  if (!token) {
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    sessionStorage.removeItem(ROLE_STORAGE_KEY);
    return;
  }
  sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
  sessionStorage.setItem(ROLE_STORAGE_KEY, role);
}

export async function apiRequest(path, options = {}) {
  const baseUrl = getApiBaseUrl();
  const { token } = getStoredAuth();

  const headers = { ...(options.headers || {}) };
  if (options.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${baseUrl}${path}`, { ...options, headers });
  const payload  = await response.json().catch(() => ({}));

  if (!response.ok) {
    const err  = new Error(payload.error || `HTTP ${response.status}`);
    err.status = response.status;
    throw err;
  }
  return payload;
}
