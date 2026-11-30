/**
 * Frontend configuration for SURYA-GRID Kanpur.
 *
 * When deploying to GitHub Pages:
 * Set PRODUCTION_API_URL to your hosted Python backend (e.g. https://surya-grid-api.onrender.com).
 */
export const DEFAULT_PRODUCTION_API_URL = "https://your-surya-api.onrender.com";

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

export function setApiBaseUrlOverride(url) {
  if (!url) {
    localStorage.removeItem(STORAGE_API_KEY);
    return;
  }
  localStorage.setItem(STORAGE_API_KEY, url.trim().replace(/\/+$/, ""));
}
