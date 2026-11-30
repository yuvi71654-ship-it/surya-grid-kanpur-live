const KANPUR_CENTER = [26.465, 80.310];
const KANPUR_ZOOM = 12;

export function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export class KanpurSolarMap {
  constructor(containerId) {
    this.containerId = containerId;
    this.map = null;
    this.markerLayer = null;
    this.tileLayer = null;
    this.pickerMarker = null;
    this.pickCallback = null;
    this.currentFilter = "all";
    this.tileMode = "dark";
    this.lastPlants = [];
  }

  init() {
    if (this.map || typeof window.L === "undefined") {
      return;
    }
    const L = window.L;
    this.map = L.map(this.containerId, {
      center: KANPUR_CENTER,
      zoom: KANPUR_ZOOM,
      zoomControl: true,
    });

    this.markerLayer = L.layerGroup().addTo(this.map);
    this.setTileMode(this.tileMode);

    this.map.on("click", (e) => {
      if (!this.pickCallback) return;
      const lat = Number(e.latlng.lat.toFixed(5));
      const lng = Number(e.latlng.lng.toFixed(5));
      this._showPickerPin(lat, lng);
      this.pickCallback(lat, lng);
      this.setPickMode(false);
    });
  }

  setTileMode(mode) {
    this.tileMode = mode;
    const container = document.getElementById(this.containerId);
    if (container) {
      container.classList.toggle("dark-tiles", mode === "dark");
    }
    if (!this.map || typeof window.L === "undefined") {
      return;
    }
    const L = window.L;
    if (this.tileLayer) {
      this.map.removeLayer(this.tileLayer);
    }

    if (mode === "satellite") {
      this.tileLayer = L.tileLayer(
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        {
          attribution: "Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics",
          maxZoom: 19,
        }
      ).addTo(this.map);
    } else {
      // Standard OpenStreetMap tiles (free, no API key required)
      this.tileLayer = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "&copy; OpenStreetMap contributors",
        maxZoom: 19,
      }).addTo(this.map);
    }
  }

  setPickMode(enabled, onPicked = null) {
    this.pickCallback = enabled ? onPicked : null;
    const container = document.getElementById(this.containerId);
    if (container) {
      container.style.cursor = enabled ? "crosshair" : "";
    }
  }

  _showPickerPin(lat, lng) {
    if (!this.map || typeof window.L === "undefined") return;
    const L = window.L;
    if (this.pickerMarker) {
      this.map.removeLayer(this.pickerMarker);
    }
    this.pickerMarker = L.circleMarker([lat, lng], {
      radius: 8,
      color: "#06b6d4",
      weight: 3,
      fillColor: "#f59e0b",
      fillOpacity: 0.9,
    })
      .addTo(this.map)
      .bindPopup(`Selected Location<br>${lat}, ${lng}`)
      .openPopup();
  }

  recenter() {
    if (this.map) {
      this.map.setView(KANPUR_CENTER, KANPUR_ZOOM, { animate: true });
    }
  }

  setFilter(statusFilter) {
    this.currentFilter = statusFilter;
    this.renderPlants(this.lastPlants);
  }

  renderPlants(plants) {
    this.lastPlants = plants || [];
    this.init();
    if (!this.map || !this.markerLayer) {
      return;
    }

    const L = window.L;
    this.markerLayer.clearLayers();

    const filtered = this.lastPlants.filter(
      (p) => this.currentFilter === "all" || p.status === this.currentFilter
    );

    for (const plant of filtered) {
      const statusClass = ["normal", "wait", "fault", "offline"].includes(plant.status)
        ? plant.status
        : "offline";
      const mineClass = plant.is_mine ? "mine" : "";

      const icon = L.divIcon({
        className: "surya-marker-wrapper",
        html: `<div class="surya-marker ${statusClass} ${mineClass}" title="${escapeHtml(plant.name)}"></div>`,
        iconSize: [18, 18],
        iconAnchor: [9, 9],
      });

      const personalBadge = plant.is_mine
        ? `<span style="display:inline-block;background:#06b6d4;color:#082f49;padding:1px 6px;border-radius:999px;font-size:10px;font-weight:700;margin-bottom:4px;">★ MY PERSONAL PLANT</span><br/>`
        : "";

      const popupHtml = `
        <div style="min-width: 195px; font-family: Inter, sans-serif; color: #0f172a;">
          ${personalBadge}
          <strong style="font-size: 13px;">${escapeHtml(plant.name)}</strong><br/>
          <span style="font-size: 11px; color: #475569;">${escapeHtml(plant.zone)}</span>
          <hr style="margin: 6px 0; border: none; border-top: 1px solid #cbd5e1;"/>
          <div style="font-size: 12px; line-height: 1.5;">
            Status: <strong>${escapeHtml(plant.status_label)}</strong><br/>
            Live Output: <strong>${plant.live_kw} kW</strong> / ${plant.capacity_kwp} kWp<br/>
            Today: <strong>${plant.today_kwh} kWh</strong><br/>
            Lifetime: <strong>${plant.total_kwh} kWh</strong>
          </div>
        </div>
      `;

      const marker = L.marker([plant.latitude, plant.longitude], { icon });
      marker.bindPopup(popupHtml);
      marker.addTo(this.markerLayer);
    }
  }
}
