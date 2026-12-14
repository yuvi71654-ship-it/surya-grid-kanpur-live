/**
 * SURYA-GRID Kanpur — Main App Logic
 * EMS-style dashboard with role-based views
 */
import { apiRequest, getStoredAuth, setStoredAuth } from "./api.js";

// ══════════════ CONSTANTS ══════════════
const REFRESH_INTERVAL_MS = 60_000;
const KWH_TO_CO2 = 0.82; // kg CO2 per kWh (India grid)

// ══════════════ STATE ══════════════
let state = {
  role: "",
  username: "",
  displayName: "",
  dashboard: null,
  currentView: "overview",
  myPlantId: null,
  myChartRef: null,
  chartRefs: {},
  mapRef: null,
  pickMapRef: null,
  markers: [],
  refreshTimer: null,
};

// ══════════════ AUTH GUARD ══════════════
(function guardEntry() {
  const { token, role } = getStoredAuth();
  if (!token) {
    window.location.href = "login.html";
    return;
  }
  state.role = role;
  state.username = sessionStorage.getItem("surya_grid_username") || "";
  state.displayName = sessionStorage.getItem("surya_grid_display_name") || state.username;
})();

// ══════════════ DOM READY ══════════════
document.addEventListener("DOMContentLoaded", () => {
  applyRoleVisibility();
  setupNavigation();
  setupLogout();
  setupSidebarToggle();
  updateUserChip();
  loadDashboard();

  // Auto-refresh
  state.refreshTimer = setInterval(loadDashboard, REFRESH_INTERVAL_MS);
  document.getElementById("btnRefresh").addEventListener("click", loadDashboard);
});

// ══════════════ ROLE VISIBILITY ══════════════
function applyRoleVisibility() {
  const { role } = state;
  const navMyPlant = document.getElementById("navMyPlant");
  const navAdmin = document.getElementById("navAdmin");
  const navDev = document.getElementById("navDev");

  if (role === "user") {
    navAdmin.style.display = "none";
    navDev.style.display = "none";
  } else if (role === "admin") {
    navMyPlant.style.display = "none";
    navDev.style.display = "none";
  } else if (role === "developer") {
    navMyPlant.style.display = "none";
    navAdmin.style.display = "none";
  }

  // Show/hide admin & dev guard overlays
  if (role !== "admin") {
    const ag = document.getElementById("adminGuard");
    const ac = document.getElementById("adminContent");
    if (ag) ag.style.display = "flex";
    if (ac) ac.style.display = "none";
  }
  if (role !== "developer") {
    const dg = document.getElementById("devGuard");
    const dc = document.getElementById("devContent");
    if (dg) dg.style.display = "flex";
    if (dc) dc.style.display = "none";
  }
}

function updateUserChip() {
  const chip = document.getElementById("userChip");
  const badge = { user: "🏡", admin: "🛠", developer: "💻" }[state.role] || "👤";
  chip.textContent = `${badge} ${state.displayName || state.username} (${state.role})`;
}

// ══════════════ NAVIGATION ══════════════
function setupNavigation() {
  document.querySelectorAll(".nav-pill[data-view]").forEach(btn => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });
}

function switchView(view) {
  state.currentView = view;
  document.querySelectorAll(".view").forEach(s => s.classList.remove("active"));
  document.querySelectorAll(".nav-pill").forEach(b => b.classList.remove("active"));

  const section = document.getElementById(`view${cap(view)}`);
  if (section) section.classList.add("active");

  const btn = document.querySelector(`.nav-pill[data-view="${view}"]`);
  if (btn) btn.classList.add("active");

  // Lazy-init map when switching to map view
  if (view === "map" && !state.mapRef) {
    initCityMap();
  }
  // Load dev panels on first visit
  if (view === "developer" && state.role === "developer") {
    loadHealthChecks();
    loadTelemetry();
    populateFaultSelect();
  }
}

function cap(s) { return s.charAt(0).toUpperCase() + s.slice(1); }

// ══════════════ SIDEBAR TOGGLE ══════════════
function setupSidebarToggle() {
  document.getElementById("sidebarToggle").addEventListener("click", () => {
    document.getElementById("sidebar").classList.toggle("collapsed");
    document.querySelector(".ems-main").classList.toggle("sidebar-collapsed");
    document.querySelector(".ems-topbar").classList.toggle("sidebar-collapsed");
  });
}

// ══════════════ LOGOUT ══════════════
function setupLogout() {
  document.getElementById("btnLogout").addEventListener("click", () => {
    setStoredAuth(null, null);
    sessionStorage.clear();
    if (state.refreshTimer) clearInterval(state.refreshTimer);
    window.location.href = "login.html";
  });
}

// ══════════════ LOAD DASHBOARD DATA ══════════════
async function loadDashboard() {
  showLoading(true);
  const t0 = Date.now();
  try {
    const data = await apiRequest("/api/dashboard");
    state.dashboard = data;
    renderDashboard(data);
    document.getElementById("loadTimeEl").textContent = `${Date.now() - t0}ms`;
  } catch (err) {
    if (err.status === 401) {
      setStoredAuth(null, null);
      window.location.href = "login.html";
      return;
    }
    console.error("Dashboard load error:", err);
  } finally {
    showLoading(false);
  }
}

function showLoading(show) {
  document.getElementById("loadingOverlay").style.display = show ? "flex" : "none";
}

// ══════════════ RENDER DASHBOARD ══════════════
function renderDashboard(data) {
  const summary = data.summary || {};
  const userSummary = data.user_summary || {};
  const cityPlants = data.city_plants || [];
  const myPlants = data.my_plants || [];
  const dailySeries = data.daily_series || [];
  const userDailySeries = data.user_daily_series || [];

  // Determine which plants/summary to show on overview
  const isUser = state.role === "user";
  const displaySummary = isUser ? userSummary : summary;
  const displayPlants = isUser ? [...myPlants, ...cityPlants] : cityPlants;

  renderOverviewStatus(displaySummary, cityPlants);
  renderDailyGenPanel(dailySeries, userDailySeries);
  renderCharts(dailySeries, userDailySeries);
  renderModePill(data.mode || data.solax_mode);

  if (isUser) {
    renderMyPlantSection(myPlants, userSummary, userDailySeries);
  }

  if (state.role === "admin") {
    renderAdminSection(cityPlants, dailySeries);
  }

  // Update map markers if map is open
  if (state.mapRef) {
    updateMapMarkers(displayPlants);
  } else {
    // Store for later
    state._pendingPlants = displayPlants;
  }
}

function renderModePill(mode) {
  const pill = document.getElementById("modePill");
  if (mode === "live") {
    pill.textContent = "LIVE";
    pill.className = "mode-pill live";
  } else {
    pill.textContent = "SIM";
    pill.className = "mode-pill simulation";
  }
}

// ══════════════ OVERVIEW STATUS ══════════════
function renderOverviewStatus(summary, plants) {
  const online = plants.filter(p => p.status === "online" || p.status === "normal" || p.today_kwh > 0).length;
  const totalKw = (summary.total_capacity_kwp || 0);
  const todayKwh = (summary.total_today_kwh || 0);
  const utilPct = totalKw > 0 ? Math.min(100, (todayKwh / (totalKw * 5)) * 100) : 0;

  setText("stateNameEl", online > 0 ? `State 1` : "State 0");
  setText("stateBadge", online > 0 ? "LIVE" : "IDLE");
  setText("utilPct", utilPct.toFixed(1) + "%");
  document.getElementById("utilBar").style.width = utilPct.toFixed(1) + "%";
  setText("connectedCount", plants.length);
  setText("cntInverters", plants.length);
  setText("cntOnline", online);
  setText("cntReadings", summary.readings_today ?? plants.length);

  // Carbon
  const co2 = (todayKwh * KWH_TO_CO2).toFixed(2);
  setText("carbonKwh", fmt(todayKwh));
  setText("carbonCo2", co2);
  document.getElementById("carbonBar").style.width = Math.min(100, utilPct * 1.4) + "%";

  // Yield gauge
  const yieldPct = utilPct;
  setText("gaugePct", yieldPct.toFixed(1) + "%");
  drawGauge(yieldPct);
  setText("gaugeUpdated", "Last updated: " + new Date().toLocaleTimeString());

  // Energy topology
  const totalOutput = plants.reduce((s, p) => s + (p.live_kw || 0), 0);
  setText("topoGridKw", fmt(totalOutput * 0.3) + " kW");
  setText("topoLoad", fmt(totalOutput * 0.6) + " kW");
  setText("topoPvKw", fmt(totalOutput) + " kW");
  setText("topoEvKw", "Offline");
  setText("topoHeatKw", "Offline");

  // Trend numbers
  const months = groupByMonth(state.dashboard?.daily_series || []);
  const thisM = months[0] || 0;
  const lastM = months[1] || 0;
  setText("trendMonth", fmt(thisM) + " kWh");
  setText("trendLastMonth", fmt(lastM) + " kWh");
  const diff = lastM > 0 ? (((thisM - lastM) / lastM) * 100).toFixed(1) : "N/A";
  setText("trendDiff", lastM > 0 ? (thisM >= lastM ? "▲ " : "▼ ") + diff + "%" : "N/A");

  // Fire/Alert
  const faults = plants.filter(p => p.status === "fault");
  if (faults.length > 0) {
    setText("fireStatusText", `⚠ ${faults.length} Plant(s) in Fault`);
    document.getElementById("panelAlerts").className = "ems-panel panel-red fire-panel";
  } else {
    setText("fireStatusText", "All Systems Normal");
    document.getElementById("panelAlerts").className = "ems-panel panel-dark fire-panel";
  }
  setText("fireFooter", "Last checked: " + new Date().toLocaleTimeString());
}

function getSeriesDate(d) {
  return String(d?.date || d?.reading_date || "");
}

function groupByMonth(series) {
  const now = new Date();
  const thisMonth = now.getMonth();
  const thisYear = now.getFullYear();
  let thisM = 0, lastM = 0;
  (series || []).forEach(d => {
    const dt = new Date(getSeriesDate(d));
    if (dt.getFullYear() === thisYear && dt.getMonth() === thisMonth) thisM += d.total_kwh || 0;
    if (dt.getFullYear() === thisYear && dt.getMonth() === thisMonth - 1) lastM += d.total_kwh || 0;
  });
  return [thisM, lastM];
}

// ══════════════ DAILY GEN PANEL ══════════════
function renderDailyGenPanel(series, userSeries) {
  const displaySeries = (state.role === "user" && userSeries?.length) ? userSeries : (series || []);
  const sorted = [...displaySeries].sort((a, b) => getSeriesDate(b).localeCompare(getSeriesDate(a)));
  const today = sorted[0]?.total_kwh || 0;
  const yesterday = sorted[1]?.total_kwh || 0;
  const diff = today - yesterday;
  setText("dgToday", fmt(today) + " kWh");
  setText("dgYesterday", fmt(yesterday) + " kWh");
  const diffEl = document.getElementById("dgDiff");
  diffEl.textContent = (diff >= 0 ? "▲ " : "▼ ") + fmt(Math.abs(diff)) + " kWh";
  diffEl.className = "dg-val " + (diff >= 0 ? "green" : "red");
}

// ══════════════ CHARTS ══════════════
function renderCharts(series, userSeries) {
  const displaySeries = (state.role === "user" && userSeries?.length) ? userSeries : (series || []);
  const sorted = [...displaySeries].sort((a, b) => getSeriesDate(a).localeCompare(getSeriesDate(b))).slice(-14);
  const labels = sorted.map(d => getSeriesDate(d).slice(5));
  const todayVals = sorted.map(d => d.total_kwh || 0);
  const yesterVals = sorted.map((d, i) => (sorted[i - 1]?.total_kwh || 0));

  makeOrUpdateChart("powerCompareChart", {
    type: "bar",
    data: {
      labels,
      datasets: [
        { label: "Yesterday", data: yesterVals, backgroundColor: "rgba(168,85,247,0.6)", borderRadius: 3 },
        { label: "Today", data: todayVals, backgroundColor: "rgba(0,229,255,0.6)", borderRadius: 3 },
      ],
    },
    options: chartOptions(),
  });

  makeOrUpdateChart("energyCompareChart", {
    type: "line",
    data: {
      labels,
      datasets: [
        { label: "Green Exported", data: todayVals.map(v => v * 0.65), borderColor: "#00e676", fill: false, tension: 0.4, pointRadius: 2 },
        { label: "Grid Imported", data: todayVals.map(v => v * 0.1), borderColor: "#ff5252", fill: false, tension: 0.4, pointRadius: 2 },
      ],
    },
    options: chartOptions(),
  });

  makeOrUpdateChart("hourlyChart", {
    type: "line",
    data: {
      labels: ["6am","7","8","9","10","11","12pm","1","2","3","4","5","6"],
      datasets: [
        { label: "Yesterday", data: genHourlyCurve(yesterVals.at(-1) || 0), borderColor: "rgba(168,85,247,0.8)", fill: false, tension: 0.4, pointRadius: 2 },
        { label: "Today", data: genHourlyCurve(todayVals.at(-1) || 0), borderColor: "rgba(0,229,255,0.8)", fill: false, tension: 0.4, pointRadius: 2 },
      ],
    },
    options: chartOptions(),
  });

  makeOrUpdateChart("dailyBarChart", {
    type: "bar",
    data: {
      labels: sorted.slice(-7).map(d => getSeriesDate(d).slice(5)),
      datasets: [{ label: "kWh", data: sorted.slice(-7).map(d => d.total_kwh || 0), backgroundColor: "rgba(0,229,255,0.5)", borderRadius: 3 }],
    },
    options: chartOptions(),
  });

  makeOrUpdateChart("trendLineChart", {
    type: "line",
    data: {
      labels: sorted.slice(-7).map(d => getSeriesDate(d).slice(5)),
      datasets: [{ label: "kWh", data: sorted.slice(-7).map(d => d.total_kwh || 0), borderColor: "#00e5ff", fill: false, tension: 0.4, pointRadius: 2 }],
    },
    options: chartOptions(),
  });
}

function genHourlyCurve(total) {
  // Simulate a typical solar day curve (bell shaped)
  const shape = [0, 0.02, 0.07, 0.12, 0.14, 0.16, 0.14, 0.12, 0.10, 0.07, 0.04, 0.02, 0];
  return shape.map(f => +(f * total).toFixed(2));
}

function chartOptions() {
  return {
    responsive: true,
    plugins: { legend: { display: false } },
    scales: {
      x: { ticks: { color: "#aaa", font: { size: 10 } }, grid: { color: "rgba(255,255,255,0.05)" } },
      y: { ticks: { color: "#aaa", font: { size: 10 } }, grid: { color: "rgba(255,255,255,0.05)" } },
    },
  };
}

function makeOrUpdateChart(canvasId, config) {
  const canvas = document.getElementById(canvasId);
  if (!canvas) return;
  if (state.chartRefs[canvasId]) {
    state.chartRefs[canvasId].destroy();
  }
  state.chartRefs[canvasId] = new Chart(canvas, config);
}

// ══════════════ GAUGE CANVAS ══════════════
function drawGauge(pct) {
  const canvas = document.getElementById("gaugeCanvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const w = canvas.width, h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  const cx = w / 2, cy = h - 10, r = Math.min(w, h * 1.5) * 0.42;
  const startAngle = Math.PI, endAngle = 2 * Math.PI;
  const angle = startAngle + (pct / 100) * Math.PI;

  // Background arc
  ctx.beginPath();
  ctx.arc(cx, cy, r, startAngle, endAngle);
  ctx.strokeStyle = "rgba(255,255,255,0.1)";
  ctx.lineWidth = 14;
  ctx.stroke();

  // Value arc
  const color = pct > 70 ? "#00e676" : pct > 40 ? "#ffca28" : "#ff5252";
  ctx.beginPath();
  ctx.arc(cx, cy, r, startAngle, angle);
  ctx.strokeStyle = color;
  ctx.lineWidth = 14;
  ctx.lineCap = "round";
  ctx.stroke();
}

// ══════════════ MY PLANT SECTION ══════════════
function renderMyPlantSection(myPlants, userSummary, userDailySeries) {
  const welcomeName = document.getElementById("welcomeName");
  if (welcomeName) welcomeName.textContent = `Welcome, ${state.displayName}! 🌞`;

  // KPIs
  setText("myLiveKw", fmt(userSummary.total_capacity_kwp || 0));
  setText("myTodayKwh", fmt(userSummary.total_today_kwh || 0));
  setText("myLifetimeKwh", fmt(userSummary.total_lifetime_kwh || 0));
  setText("myCo2", fmt((userSummary.total_today_kwh || 0) * KWH_TO_CO2));

  if (myPlants.length > 0) {
    const plant = myPlants[0];
    state.myPlantId = plant.id;
    document.getElementById("noPlantMsg").style.display = "none";
    document.getElementById("myPlantDetail").style.display = "block";
    document.getElementById("btnDeleteMyPlant").style.display = "inline-block";
    document.getElementById("noPlantMsgMeter").style.display = "none";
    document.getElementById("myMeterForm").style.display = "block";

    setText("psrId", plant.id);
    setText("psrName", plant.name);
    setText("psrZone", plant.zone || "—");
    setText("psrCap", (plant.capacity_kwp || 0) + " kWp");
    setText("psrStatus", plant.status || "unknown");
    setText("psrLast", plant.last_reading_date || (plant.last_updated ? plant.last_updated.slice(0, 10) : "—"));

    loadMyReadings(plant.id);
    renderMyChart(userDailySeries);

    document.getElementById("btnDeleteMyPlant").onclick = () => deleteMyPlant(plant.id);
  } else {
    state.myPlantId = null;
    document.getElementById("noPlantMsg").style.display = "flex";
    document.getElementById("myPlantDetail").style.display = "none";
    document.getElementById("btnDeleteMyPlant").style.display = "none";
    document.getElementById("noPlantMsgMeter").style.display = "block";
    document.getElementById("myMeterForm").style.display = "none";
  }

  setupMyPlantForms();
}

async function loadMyReadings(plantId) {
  try {
    const data = await apiRequest("/api/user/meters");
    const readings = data.readings || [];
    const tbody = document.getElementById("myReadingsTbody");
    if (readings.length === 0) {
      tbody.innerHTML = `<tr><td colspan="4" class="empty-row">No readings yet.</td></tr>`;
      return;
    }
    tbody.innerHTML = readings.slice(0, 14).map(r => `
      <tr>
        <td>${r.reading_date}</td>
        <td class="cyan">${fmt(r.energy_kwh)}</td>
        <td>${fmt(r.peak_kw || 0)}</td>
        <td><button class="del-btn" onclick="window._delReading(${r.id})">🗑</button></td>
      </tr>`).join("");
    window._delReading = async (id) => {
      await apiRequest(`/api/user/meters/${id}`, { method: "DELETE" });
      loadMyReadings(plantId);
    };
  } catch (e) { console.error(e); }
}

function renderMyChart(userDailySeries) {
  const sorted = [...(userDailySeries || [])].sort((a, b) => getSeriesDate(a).localeCompare(getSeriesDate(b))).slice(-14);
  makeOrUpdateChart("myEnergyChart", {
    type: "bar",
    data: {
      labels: sorted.map(d => getSeriesDate(d).slice(5)),
      datasets: [{ label: "My kWh", data: sorted.map(d => d.total_kwh || 0), backgroundColor: "rgba(0,230,118,0.6)", borderRadius: 3 }],
    },
    options: chartOptions(),
  });
}

function setupMyPlantForms() {
  // Set today's date default
  const dateInput = document.getElementById("meterDate");
  if (dateInput && !dateInput.value) dateInput.value = new Date().toISOString().slice(0, 10);

  document.getElementById("myMeterForm").onsubmit = async (e) => {
    e.preventDefault();
    const payload = {
      plant_id: state.myPlantId,
      meter_id: `MTR-${String(state.myPlantId || "USER").toUpperCase()}`,
      reading_date: document.getElementById("meterDate").value,
      energy_kwh: parseFloat(document.getElementById("meterKwh").value),
      peak_kw: parseFloat(document.getElementById("meterPeak").value) || null,
    };
    try {
      await apiRequest("/api/user/meters", { method: "POST", body: JSON.stringify(payload) });
      showMsg("meterSuccess", "✅ Reading added!");
      e.target.reset();
      dateInput.value = new Date().toISOString().slice(0, 10);
      if (state.myPlantId) loadMyReadings(state.myPlantId);
    } catch (err) { showMsg("meterSuccess", "❌ " + err.message, true); }
  };

  document.getElementById("registerPlantForm").onsubmit = async (e) => {
    e.preventDefault();
    const latVal = parseFloat(document.getElementById("rpLat").value) || 26.46;
    const lonVal = parseFloat(document.getElementById("rpLon").value) || 80.33;
    const snVal = document.getElementById("rpSolax").value || "";
    const payload = {
      name: document.getElementById("rpName").value,
      zone: document.getElementById("rpZone").value,
      capacity_kwp: parseFloat(document.getElementById("rpCap").value) || 1,
      latitude: latVal,
      longitude: lonVal,
      lat: latVal,
      lon: lonVal,
      inverter_sn: snVal,
      solax_sn: snVal || null,
    };
    try {
      await apiRequest("/api/user/plants", { method: "POST", body: JSON.stringify(payload) });
      showMsg("plantSuccess", "✅ Plant registered!");
      e.target.reset();
      loadDashboard();
    } catch (err) { showMsg("plantSuccess", "❌ " + err.message, true); }
  };

  // Pick on map
  document.getElementById("btnPickMyMap").addEventListener("click", () => {
    const container = document.getElementById("myPickMap");
    container.style.display = container.style.display === "none" ? "block" : "none";
    if (container.style.display === "block" && !state.pickMapRef) {
      const pmap = L.map("myPickMap").setView([26.46, 80.33], 12);
      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "© OpenStreetMap contributors"
      }).addTo(pmap);
      pmap.on("click", e => {
        document.getElementById("rpLat").value = e.latlng.lat.toFixed(5);
        document.getElementById("rpLon").value = e.latlng.lng.toFixed(5);
      });
      state.pickMapRef = pmap;
    }
  });
}

async function deleteMyPlant(plantId) {
  if (!confirm("Remove your personal plant? All its readings will be deleted.")) return;
  try {
    await apiRequest(`/api/user/plants/${plantId}`, { method: "DELETE" });
    state.myPlantId = null;
    loadDashboard();
  } catch (err) { alert("Error: " + err.message); }
}

// ══════════════ ADMIN SECTION ══════════════
function renderAdminSection(plants, dailySeries) {
  // KPIs
  const totalKw = plants.reduce((s, p) => s + (p.capacity_kwp || 0), 0);
  const todayKwh = plants.reduce((s, p) => s + (p.today_kwh || 0), 0);
  const online = plants.filter(p => (p.today_kwh || 0) > 0).length;
  const co2 = (todayKwh * KWH_TO_CO2).toFixed(1);
  setText("adTotalKw", fmt(totalKw) + " kWp");
  setText("adTodayKwh", fmt(todayKwh));
  setText("adPlants", online + "/" + plants.length);
  setText("adCo2", co2);

  // Fleet table
  const tbody = document.getElementById("fleetTbody");
  tbody.innerHTML = plants.map(p => `
    <tr>
      <td>${p.name}</td>
      <td>${p.zone || "—"}</td>
      <td>${(p.capacity_kwp || 0).toFixed(1)}</td>
      <td class="cyan">${fmt(p.today_kwh || 0)}</td>
      <td><span class="status-badge ${p.status === "online" || p.status === "normal" || p.today_kwh > 0 ? "green" : "red"}">${p.status || "unknown"}</span></td>
    </tr>`).join("");

  // Plant select dropdowns
  const sel = document.getElementById("adminPlantSelect");
  sel.innerHTML = plants.map(p => `<option value="${p.id}">${p.name}</option>`).join("");

  // Load recent fleet readings
  loadAdminReadings();
  setupAdminForms(plants);
}

async function loadAdminReadings() {
  try {
    const data = await apiRequest("/api/admin/meters");
    const readings = data.readings || [];
    const tbody = document.getElementById("adminReadingsTbody");
    tbody.innerHTML = readings.slice(0, 20).map(r => `
      <tr>
        <td>${r.plant_id}</td>
        <td>${r.reading_date}</td>
        <td class="cyan">${fmt(r.energy_kwh)}</td>
        <td>${fmt(r.peak_kw || 0)}</td>
        <td><button class="del-btn" onclick="window._delAdminReading(${r.id})">🗑</button></td>
      </tr>`).join("");
    window._delAdminReading = async (id) => {
      await apiRequest(`/api/admin/meters/${id}`, { method: "DELETE" });
      loadAdminReadings();
    };
  } catch (e) { console.error("Admin readings:", e); }
}

function setupAdminForms(plants) {
  document.getElementById("adminMeterForm").onsubmit = async (e) => {
    e.preventDefault();
    const pid = document.getElementById("adminPlantSelect").value;
    const payload = {
      plant_id: pid,
      meter_id: `MTR-${String(pid || "SYS").toUpperCase()}`,
      reading_date: document.getElementById("adminMeterDate").value,
      energy_kwh: parseFloat(document.getElementById("adminMeterKwh").value),
      peak_kw: parseFloat(document.getElementById("adminMeterPeak").value) || null,
    };
    try {
      await apiRequest("/api/admin/meters", { method: "POST", body: JSON.stringify(payload) });
      showMsg("adminMeterSuccess", "✅ Reading added!");
      e.target.reset();
      loadAdminReadings();
    } catch (err) { showMsg("adminMeterSuccess", "❌ " + err.message, true); }
  };

  const dateI = document.getElementById("adminMeterDate");
  if (dateI && !dateI.value) dateI.value = new Date().toISOString().slice(0, 10);

  document.getElementById("adminAddPlantForm").onsubmit = async (e) => {
    e.preventDefault();
    const latVal = parseFloat(document.getElementById("apLat").value) || 26.46;
    const lonVal = parseFloat(document.getElementById("apLon").value) || 80.33;
    const snVal = document.getElementById("apSolax").value || "";
    const payload = {
      id: document.getElementById("apId").value,
      name: document.getElementById("apName").value,
      zone: document.getElementById("apZone").value,
      capacity_kwp: parseFloat(document.getElementById("apCap").value) || 1,
      latitude: latVal,
      longitude: lonVal,
      lat: latVal,
      lon: lonVal,
      inverter_sn: snVal,
      solax_sn: snVal || null,
    };
    try {
      await apiRequest("/api/admin/plants", { method: "POST", body: JSON.stringify(payload) });
      showMsg("adminPlantSuccess", "✅ Plant added!");
      e.target.reset();
      loadDashboard();
    } catch (err) { showMsg("adminPlantSuccess", "❌ " + err.message, true); }
  };
}

// ══════════════ DEVELOPER SECTION ══════════════
async function loadHealthChecks() {
  try {
    const data = await apiRequest("/api/developer/health");
    const container = document.getElementById("healthChecks");
    const checks = data.checks || {};
    container.innerHTML = Object.entries(checks).map(([k, v]) => `
      <div class="health-row">
        <span class="hc-icon">${v.ok ? "✅" : "❌"}</span>
        <span class="hc-label">${k}</span>
        <span class="hc-detail">${v.detail || ""}</span>
        <span class="hc-time">${v.latency_ms ? v.latency_ms.toFixed(1)+"ms" : ""}</span>
      </div>`).join("") || "No health data.";

    document.getElementById("btnHealthRefresh").onclick = loadHealthChecks;
  } catch (e) { document.getElementById("healthChecks").textContent = "Error: " + e.message; }
}

async function loadTelemetry() {
  const plants = state.dashboard?.city_plants || state.dashboard?.plants || [];
  const selEl = document.getElementById("telemetryPlantSelect");
  selEl.innerHTML = plants.map(p => `<option value="${p.id}">${p.name}</option>`).join("");
  if (plants.length > 0) fetchTelemetry(plants[0].id);
  selEl.onchange = () => fetchTelemetry(selEl.value);

  const faultSel = document.getElementById("faultPlantSelect");
  faultSel.innerHTML = plants.map(p => `<option value="${p.id}">${p.name}</option>`).join("");
  faultSel.onchange = () => loadFaults(faultSel.value);
  if (plants.length > 0) loadFaults(plants[0].id);
}

function populateFaultSelect() {
  if (state.dashboard) loadTelemetry();
}

async function fetchTelemetry(plantId) {
  try {
    const data = await apiRequest(`/api/developer/telemetry?plant_id=${plantId}`);
    const telemetry = data.telemetry || {};
    const power_series = data.power_series || [];

    makeOrUpdateChart("telemetryChart", {
      type: "bar",
      data: {
        labels: power_series.map((_, i) => `T-${power_series.length - i}`),
        datasets: [{ label: "Power kW", data: power_series.map(p => p.kw || 0), backgroundColor: "rgba(0,229,255,0.5)", borderRadius: 3 }],
      },
      options: chartOptions(),
    });

    document.getElementById("btnFetchRaw").onclick = () => {
      document.getElementById("rawJsonViewer").textContent = JSON.stringify(data, null, 2);
    };
  } catch (e) { console.error("Telemetry error:", e); }
}

async function loadFaults(plantId) {
  try {
    const data = await apiRequest(`/api/developer/faults?plant_id=${plantId}`);
    const faults = data.faults || [];
    document.getElementById("faultList").innerHTML = faults.length === 0
      ? `<div class="fault-ok">✅ No faults detected</div>`
      : faults.map(f => `
          <div class="fault-row severity-${f.severity || "low"}">
            <span class="fault-sev">${f.severity?.toUpperCase() || "INFO"}</span>
            <span class="fault-desc">${f.description || f.code}</span>
          </div>`).join("");

    document.getElementById("btnSimFault").onclick = async () => {
      try {
        const r = await apiRequest(`/api/developer/faults?plant_id=${plantId}&simulate=true`);
        document.getElementById("faultList").innerHTML = (r.faults || []).map(f => `
          <div class="fault-row severity-${f.severity || "medium"}">
            <span class="fault-sev">${f.severity?.toUpperCase()}</span>
            <span class="fault-desc">${f.description}</span>
          </div>`).join("") || `<div class="fault-ok">Simulation: No additional faults</div>`;
      } catch (e) { console.error(e); }
    };
  } catch (e) {
    document.getElementById("faultList").textContent = "Error: " + e.message;
  }
}

// ══════════════ CITY MAP ══════════════
function initCityMap() {
  const mapEl = document.getElementById("cityMap");
  if (!mapEl) return;

  const map = L.map("cityMap").setView([26.46, 80.33], 12);
  const osmLayer = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "© OpenStreetMap contributors"
  });
  osmLayer.addTo(map);
  state.mapRef = map;
  state._tileLayer = osmLayer;

  // Tile switchers
  document.getElementById("btnTileStreet").addEventListener("click", () => {
    map.removeLayer(state._tileLayer);
    state._tileLayer = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "© OpenStreetMap"
    }).addTo(map);
  });
  document.getElementById("btnTileDark").addEventListener("click", () => {
    map.removeLayer(state._tileLayer);
    state._tileLayer = L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png", {
      attribution: "© Carto"
    }).addTo(map);
  });

  // Zone filter
  const plants = state._pendingPlants || [];
  populateZoneFilter(plants);
  updateMapMarkers(plants);

  document.getElementById("zoneFilter").addEventListener("change", () => {
    const zone = document.getElementById("zoneFilter").value;
    const filtered = zone ? plants.filter(p => p.zone === zone) : plants;
    updateMapMarkers(filtered);
    renderZoneCards(plants, zone);
  });

  document.getElementById("btnZoneAll").addEventListener("click", () => {
    document.getElementById("zoneFilter").value = "";
    updateMapMarkers(plants);
    renderZoneCards(plants, "");
  });

  renderZoneCards(plants, "");
}

function populateZoneFilter(plants) {
  const zones = [...new Set(plants.map(p => p.zone).filter(Boolean))].sort();
  const sel = document.getElementById("zoneFilter");
  sel.innerHTML = `<option value="">— All Zones —</option>` +
    zones.map(z => `<option value="${z}">${z}</option>`).join("");
}

function updateMapMarkers(plants) {
  const map = state.mapRef;
  if (!map) return;
  state.markers.forEach(m => map.removeLayer(m));
  state.markers = [];

  plants.forEach(p => {
    const lat = p.lat ?? p.latitude;
    const lon = p.lon ?? p.longitude;
    if (!lat || !lon) return;
    const isMine = p.is_mine;
    const online = (p.status === "online" || p.status === "normal") || (p.today_kwh > 0);
    const color = isMine ? "#00e676" : online ? "#00e5ff" : "#ff5252";

    const icon = L.divIcon({
      className: "",
      html: `<div style="background:${color};width:14px;height:14px;border-radius:50%;border:2px solid white;box-shadow:0 0 8px ${color}"></div>`,
      iconSize: [14, 14],
      iconAnchor: [7, 7],
    });

    const marker = L.marker([lat, lon], { icon })
      .addTo(map)
      .bindPopup(`
        <div style="font-family:sans-serif;min-width:160px">
          <b>${isMine ? "🏡 " : ""}${p.name}</b><br/>
          Zone: ${p.zone || "—"}<br/>
          Capacity: ${(p.capacity_kwp || 0).toFixed(1)} kWp<br/>
          Today: <b>${fmt(p.today_kwh || 0)} kWh</b><br/>
          Status: <span style="color:${color}">${p.status || "unknown"}</span>
        </div>`);
    state.markers.push(marker);
  });
}

function renderZoneCards(plants, filterZone) {
  const zones = [...new Set(plants.map(p => p.zone).filter(Boolean))].sort();
  const displayZones = filterZone ? [filterZone] : zones;
  const container = document.getElementById("zoneCards");
  container.innerHTML = displayZones.map(zone => {
    const zPlants = plants.filter(p => p.zone === zone);
    const totalKwh = zPlants.reduce((s, p) => s + (p.today_kwh || 0), 0);
    const totalCap = zPlants.reduce((s, p) => s + (p.capacity_kwp || 0), 0);
    const online = zPlants.filter(p => p.status === "online" || p.status === "normal" || (p.today_kwh || 0) > 0).length;
    return `
      <div class="zone-card">
        <div class="zone-header">
          <span class="zone-name">📍 ${zone}</span>
          <span class="zone-stats">${online}/${zPlants.length} online · ${fmt(totalKwh)} kWh · ${totalCap.toFixed(1)} kWp</span>
        </div>
        <div class="zone-plants">
          ${zPlants.map(p => `
            <span class="zone-plant-pill ${(p.status === "online" || p.status === "normal" || (p.today_kwh || 0) > 0) ? "online" : "offline"}">
              ${p.name}
            </span>`).join("")}
        </div>
      </div>`;
  }).join("");
}

// ══════════════ UTILITIES ══════════════
function setText(id, val) {
  const el = document.getElementById(id);
  if (el) el.textContent = String(val);
}

function fmt(num) {
  const n = Number(num) || 0;
  if (n >= 1_000_000) return (n / 1_000_000).toFixed(2) + "M";
  if (n >= 1_000) return (n / 1_000).toFixed(2) + "k";
  return n.toFixed(2);
}

function showMsg(id, msg, isError = false) {
  const el = document.getElementById(id);
  if (!el) return;
  el.textContent = msg;
  el.style.color = isError ? "#ff5252" : "#00e676";
  setTimeout(() => { el.textContent = ""; }, 4000);
}
