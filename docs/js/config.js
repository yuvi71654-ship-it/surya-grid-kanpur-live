/**
 * Frontend configuration for SURYA-GRID Kanpur.
 *
 * When deploying to GitHub Pages:
 * Set DEFAULT_PRODUCTION_API_URL to your hosted Python backend (e.g. https://surya-grid-api.onrender.com).
 * When left unset or placeholder, the app automatically runs in interactive Demo/Simulation Mode
 * backed by localStorage so GitHub Pages visitors can explore every role without a backend server.
 */
export const DEFAULT_PRODUCTION_API_URL = "";

const STORAGE_API_KEY = "surya_grid_api_base_url";

export function getApiBaseUrl() {
  const override = localStorage.getItem(STORAGE_API_KEY);
  if (override) {
    return override.replace(/\/+$/, "");
  }
  const { hostname, protocol, port } = window.location;
  if (hostname === "127.0.0.1" || hostname === "localhost") {
    // If served directly from Python backend (port 8000), same-origin works cleanly.
    if (port === "8000") {
      return "";
    }
    return `${protocol}//${hostname}:8000`;
  }
  return DEFAULT_PRODUCTION_API_URL.replace(/\/+$/, "");
}

export function isDemoMode() {
  const override = localStorage.getItem(STORAGE_API_KEY);
  if (override) {
    return false;
  }
  const { hostname } = window.location;
  if (hostname === "127.0.0.1" || hostname === "localhost") {
    return false;
  }
  return !DEFAULT_PRODUCTION_API_URL || DEFAULT_PRODUCTION_API_URL.includes("your-surya-api");
}

export function setApiBaseUrlOverride(url) {
  if (!url) {
    localStorage.removeItem(STORAGE_API_KEY);
    return;
  }
  localStorage.setItem(STORAGE_API_KEY, url.trim().replace(/\/+$/, ""));
}
