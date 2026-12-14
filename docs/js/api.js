import { getApiBaseUrl, isDemoMode } from "./config.js";
import { handleDemoApi } from "./demo_store.js";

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
  if (isDemoMode()) {
    return handleDemoApi(path, options);
  }

  const baseUrl = getApiBaseUrl();
  const { token } = getStoredAuth();

  const headers = { ...(options.headers || {}) };
  if (options.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  try {
    const response = await fetch(`${baseUrl}${path}`, { ...options, headers });
    const payload  = await response.json().catch(() => ({}));

    if (!response.ok) {
      const err  = new Error(payload.error || `HTTP ${response.status}`);
      err.status = response.status;
      throw err;
    }
    return payload;
  } catch (err) {
    // On static hosts without a reachable API, gracefully fall back to client-side demo store
    if (!err.status && window.location.hostname !== "127.0.0.1" && window.location.hostname !== "localhost") {
      return handleDemoApi(path, options);
    }
    throw err;
  }
}
