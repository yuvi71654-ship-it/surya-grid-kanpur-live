/**
 * Client-side Demo / Simulation Store for SURYA-GRID Kanpur.
 * Enables full interactive functionality on static hosts like GitHub Pages
 * when no remote Python backend is configured.
 */

const DEMO_STATE_KEY = "surya_grid_demo_state_v1";

function recentDates(days = 7) {
  const out = [];
  const now = new Date();
  for (let i = days - 1; i >= 0; i--) {
    const d = new Date(now);
    d.setDate(now.getDate() - i);
    out.push(d.toISOString().slice(0, 10));
  }
  return out;
}

function buildInitialState() {
  const dates = recentDates(7);
  const today = dates[dates.length - 1];
  const plants = [
    {
      id: "knp-panki",
      name: "Panki Thermal Solar Park",
      zone: "Panki Industrial",
      latitude: 26.4628,
      longitude: 80.2392,
      capacity_kwp: 450.0,
      source_type: "solax",
      manual_status: "auto",
      owner_type: "system",
      owner_id: "",
      status: "normal",
      status_label: "Normal Mode",
      live_kw: 292.5,
      today_kwh: 1646.4,
      total_kwh: 18420.5,
      notes: "Primary industrial solar park",
      last_updated: new Date().toISOString(),
    },
    {
      id: "knp-iitk",
      name: "IIT Kanpur Microgrid Array",
      zone: "Kalyanpur",
      latitude: 26.5123,
      longitude: 80.2329,
      capacity_kwp: 280.0,
      source_type: "solax",
      manual_status: "auto",
      owner_type: "system",
      owner_id: "",
      status: "normal",
      status_label: "Normal Mode",
      live_kw: 189.0,
      today_kwh: 1310.4,
      total_kwh: 11240.2,
      notes: "Academic research microgrid",
      last_updated: new Date().toISOString(),
    },
    {
      id: "knp-jajmau",
      name: "Jajmau CETP Rooftop",
      zone: "Jajmau",
      latitude: 26.4321,
      longitude: 80.4025,
      capacity_kwp: 190.0,
      source_type: "meter_only",
      manual_status: "auto",
      owner_type: "system",
      owner_id: "",
      status: "normal",
      status_label: "Metered Online",
      live_kw: 121.4,
      today_kwh: 695.8,
      total_kwh: 6890.0,
      notes: "Effluent plant rooftop",
      last_updated: new Date().toISOString(),
    },
    {
      id: "knp-mandhana",
      name: "Mandhana Substation Feed",
      zone: "Mandhana",
      latitude: 26.5488,
      longitude: 80.1945,
      capacity_kwp: 145.0,
      source_type: "meter_only",
      manual_status: "auto",
      owner_type: "system",
      owner_id: "",
      status: "normal",
      status_label: "Metered Online",
      live_kw: 94.2,
      today_kwh: 607.6,
      total_kwh: 5120.4,
      notes: "Northern feeder plant",
      last_updated: new Date().toISOString(),
    },
    {
      id: "knp-kidwai",
      name: "Kidwai Nagar Municipal Complex",
      zone: "Kidwai Nagar",
      latitude: 26.4325,
      longitude: 80.3267,
      capacity_kwp: 95.0,
      source_type: "meter_only",
      manual_status: "auto",
      owner_type: "system",
      owner_id: "",
      status: "normal",
      status_label: "Metered Online",
      live_kw: 61.8,
      today_kwh: 455.7,
      total_kwh: 3140.8,
      notes: "Municipal complex array",
      last_updated: new Date().toISOString(),
    },
    {
      id: "knp-swaroop",
      name: "Swaroop Nagar Smart Feeder",
      zone: "Swaroop Nagar",
      latitude: 26.4808,
      longitude: 80.3125,
      capacity_kwp: 65.0,
      source_type: "meter_only",
      manual_status: "auto",
      owner_type: "system",
      owner_id: "",
      status: "wait",
      status_label: "Wait Mode",
      live_kw: 0.0,
      today_kwh: 352.8,
      total_kwh: 1835.9,
      notes: "Commercial rooftop feeder",
      last_updated: new Date().toISOString(),
    },
    {
      id: "usr-kakadeo-demo",
      name: "Kakadeo Rooftop Solar (Demo)",
      zone: "Kakadeo",
      latitude: 26.4735,
      longitude: 80.2952,
      capacity_kwp: 5.0,
      source_type: "meter_only",
      manual_status: "auto",
      owner_type: "user",
      owner_id: "kanpur_user",
      status: "normal",
      status_label: "Metered Online",
      live_kw: 3.4,
      today_kwh: 21.8,
      total_kwh: 412.5,
      notes: "Demo residential rooftop plant",
      last_reading_date: today,
      last_updated: new Date().toISOString(),
    },
  ];

  const cityTotals = [4237.2, 4478.0, 4718.7, 4959.4, 4237.2, 4478.0, 5068.7];
  const daily_series = dates.map((d, idx) => ({
    date: d,
    reading_date: d,
    total_kwh: cityTotals[idx] ?? 4500,
  }));

  const readings = [
    { id: 101, plant_id: "knp-panki", meter_id: "MTR-PANKI-01", reading_date: today, energy_kwh: 1646.4, peak_kw: 360.5, owner_type: "admin", owner_id: "" },
    { id: 102, plant_id: "knp-iitk", meter_id: "MTR-IITK-01", reading_date: today, energy_kwh: 1310.4, peak_kw: 210.3, owner_type: "admin", owner_id: "" },
    { id: 103, plant_id: "knp-jajmau", meter_id: "MTR-JAJMAU-01", reading_date: today, energy_kwh: 695.8, peak_kw: 152.4, owner_type: "admin", owner_id: "" },
    { id: 104, plant_id: "usr-kakadeo-demo", meter_id: "MTR-KAKADEO-01", reading_date: today, energy_kwh: 21.8, peak_kw: 4.1, owner_type: "user", owner_id: "kanpur_user" },
    { id: 105, plant_id: "usr-kakadeo-demo", meter_id: "MTR-KAKADEO-01", reading_date: dates[dates.length - 2], energy_kwh: 19.4, peak_kw: 3.8, owner_type: "user", owner_id: "kanpur_user" },
  ];

  return {
    users: {
      kanpur_user: { username: "kanpur_user", display_name: "Kanpur Solar Citizen", password: "surya-user-123" },
    },
    plants,
    daily_series,
    readings,
    nextReadingId: 200,
  };
}

function loadDemoState() {
  try {
    const raw = localStorage.getItem(DEMO_STATE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (parsed && Array.isArray(parsed.plants) && Array.isArray(parsed.readings)) {
        return parsed;
      }
    }
  } catch {
    // ignore corrupt localStorage
  }
  const initial = buildInitialState();
  saveDemoState(initial);
  return initial;
}

function saveDemoState(state) {
  try {
    localStorage.setItem(DEMO_STATE_KEY, JSON.stringify(state));
  } catch {
    // ignore quota errors
  }
}

function makeFakeJwt(role, username, displayName) {
  const header = btoa(JSON.stringify({ alg: "HS256", typ: "JWT" }));
  const payload = btoa(JSON.stringify({
    role,
    sub: username,
    name: displayName,
    demo: true,
    exp: Math.floor(Date.now() / 1000) + 86400 * 7,
  }));
  return `${header}.${payload}.demo_signature`;
}

function summarize(plants) {
  const lifetime = Number(plants.reduce((s, p) => s + Number(p.total_kwh || 0), 0).toFixed(2));
  const counts = { normal: 0, wait: 0, fault: 0, offline: 0 };
  plants.forEach((p) => {
    const st = p.status || "normal";
    counts[st] = (counts[st] || 0) + 1;
  });
  return {
    plant_count: plants.length,
    total_capacity_kwp: Number(plants.reduce((s, p) => s + Number(p.capacity_kwp || 0), 0).toFixed(1)),
    total_live_kw: Number(plants.reduce((s, p) => s + Number(p.live_kw || 0), 0).toFixed(2)),
    total_today_kwh: Number(plants.reduce((s, p) => s + Number(p.today_kwh || 0), 0).toFixed(2)),
    total_lifetime_kwh: lifetime,
    co2_saved_kg: Number((lifetime * 0.82).toFixed(1)),
    readings_today: plants.length,
    status_counts: counts,
  };
}

function getCurrentDemoUser() {
  return {
    role: sessionStorage.getItem("surya_grid_auth_role") || "user",
    username: sessionStorage.getItem("surya_grid_username") || "kanpur_user",
    display_name: sessionStorage.getItem("surya_grid_display_name") || "Kanpur User",
  };
}

export async function handleDemoApi(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const body = options.body ? JSON.parse(options.body) : {};
  const [pathname, queryStr] = path.split("?");
  const params = new URLSearchParams(queryStr || "");
  const db = loadDemoState();

  if (pathname === "/api/auth/login" && method === "POST") {
    const role = String(body.role || "user").trim().toLowerCase();
    const password = String(body.password || "");

    if (role === "user") {
      const username = String(body.username || "").trim().toLowerCase();
      const user = db.users[username];
      if (!user || user.password !== password) {
        const err = new Error("Invalid username or password. (Demo: kanpur_user / surya-user-123)");
        err.status = 401;
        throw err;
      }
      return {
        token: makeFakeJwt("user", user.username, user.display_name),
        role: "user",
        username: user.username,
        display_name: user.display_name,
      };
    }

    if (role === "admin" && password === "surya-admin-change-me") {
      return {
        token: makeFakeJwt("admin", "admin", "Admin"),
        role: "admin",
        username: "admin",
        display_name: "Admin",
      };
    }
    if (role === "developer" && password === "surya-dev-change-me") {
      return {
        token: makeFakeJwt("developer", "developer", "Developer"),
        role: "developer",
        username: "developer",
        display_name: "Developer",
      };
    }
    const err = new Error("Invalid credentials.");
    err.status = 401;
    throw err;
  }

  if (pathname === "/api/auth/register" && method === "POST") {
    const username = String(body.username || "").trim().toLowerCase();
    const displayName = String(body.display_name || "").trim() || username;
    const password = String(body.password || "");
    if (!/^[a-z0-9_.\-]{3,30}$/.test(username)) {
      const err = new Error("Username must be 3-30 characters (lowercase letters, numbers, ., _, -).");
      err.status = 400;
      throw err;
    }
    if (password.length < 4) {
      const err = new Error("Password must be at least 4 characters.");
      err.status = 400;
      throw err;
    }
    if (db.users[username]) {
      const err = new Error("Username already exists. Please sign in instead.");
      err.status = 409;
      throw err;
    }
    db.users[username] = { username, display_name: displayName, password };
    saveDemoState(db);
    return {
      token: makeFakeJwt("user", username, displayName),
      role: "user",
      username,
      display_name: displayName,
    };
  }

  const session = getCurrentDemoUser();

  if (pathname === "/api/dashboard" && method === "GET") {
    const cityPlants = db.plants.filter((p) => p.owner_type !== "user");
    const myPlants = db.plants
      .filter((p) => p.owner_type === "user" && p.owner_id === session.username)
      .map((p) => ({ ...p, is_mine: true }));

    const userDates = recentDates(7);
    const userDailySeries = userDates.map((d) => {
      const sum = db.readings
        .filter((r) => r.owner_type === "user" && r.owner_id === session.username && r.reading_date === d)
        .reduce((acc, r) => acc + Number(r.energy_kwh || 0), 0);
      return { date: d, reading_date: d, total_kwh: sum };
    });

    return {
      role: session.role,
      username: session.username,
      display_name: session.display_name,
      city: "Kanpur, Uttar Pradesh",
      mode: "simulation",
      solax_mode: "simulation",
      summary: summarize(cityPlants),
      user_summary: summarize(myPlants),
      daily_series: db.daily_series,
      user_daily_series: userDailySeries,
      my_plants: myPlants,
      city_plants: cityPlants,
      plants: [...cityPlants, ...myPlants],
    };
  }

  if (pathname === "/api/user/meters" && method === "GET") {
    const readings = db.readings.filter((r) => r.owner_type === "user" && r.owner_id === session.username);
    return { readings };
  }

  if (pathname === "/api/user/meters" && method === "POST") {
    const reading = {
      id: db.nextReadingId++,
      plant_id: body.plant_id,
      meter_id: body.meter_id || `MTR-${String(body.plant_id || "USER").toUpperCase()}`,
      reading_date: body.reading_date || new Date().toISOString().slice(0, 10),
      energy_kwh: Number(body.energy_kwh || 0),
      peak_kw: Number(body.peak_kw || 0),
      owner_type: "user",
      owner_id: session.username,
    };
    db.readings.unshift(reading);
    const target = db.plants.find((p) => p.id === body.plant_id);
    if (target) {
      target.today_kwh = Number((Number(target.today_kwh || 0) + reading.energy_kwh).toFixed(2));
      target.total_kwh = Number((Number(target.total_kwh || 0) + reading.energy_kwh).toFixed(2));
      target.last_reading_date = reading.reading_date;
    }
    saveDemoState(db);
    return { reading };
  }

  const userDelMatch = pathname.match(/^\/api\/user\/meters\/(\d+)$/);
  if (userDelMatch && method === "DELETE") {
    const id = Number(userDelMatch[1]);
    db.readings = db.readings.filter((r) => r.id !== id);
    saveDemoState(db);
    return { deleted: true, id };
  }

  if (pathname === "/api/user/plants" && method === "POST") {
    const id = `usr-${Math.random().toString(16).slice(2, 10)}`;
    const plant = {
      id,
      name: body.name || "My Rooftop Solar",
      zone: body.zone || "Kanpur",
      latitude: Number(body.latitude ?? body.lat ?? 26.46),
      longitude: Number(body.longitude ?? body.lon ?? 80.33),
      capacity_kwp: Number(body.capacity_kwp || 5.0),
      source_type: "meter_only",
      manual_status: "auto",
      owner_type: "user",
      owner_id: session.username,
      status: "normal",
      status_label: "Metered Online",
      live_kw: Number(((body.capacity_kwp || 5) * 0.65).toFixed(2)),
      today_kwh: 0,
      total_kwh: 0,
      last_updated: new Date().toISOString(),
    };
    db.plants.push(plant);
    saveDemoState(db);
    return { plant };
  }

  const userPlantDel = pathname.match(/^\/api\/user\/plants\/([a-z0-9\-]+)$/);
  if (userPlantDel && method === "DELETE") {
    const pid = userPlantDel[1];
    db.plants = db.plants.filter((p) => p.id !== pid);
    db.readings = db.readings.filter((r) => r.plant_id !== pid);
    saveDemoState(db);
    return { deleted: true, plant_id: pid };
  }

  if ((pathname === "/api/admin/meters" || pathname === "/api/meters") && method === "GET") {
    return { readings: db.readings };
  }

  if ((pathname === "/api/admin/meters" || pathname === "/api/meters") && method === "POST") {
    const reading = {
      id: db.nextReadingId++,
      plant_id: body.plant_id,
      meter_id: body.meter_id || `MTR-${String(body.plant_id || "SYS").toUpperCase()}`,
      reading_date: body.reading_date || new Date().toISOString().slice(0, 10),
      energy_kwh: Number(body.energy_kwh || 0),
      peak_kw: Number(body.peak_kw || 0),
      owner_type: "admin",
      owner_id: "",
    };
    db.readings.unshift(reading);
    const target = db.plants.find((p) => p.id === body.plant_id);
    if (target) {
      target.today_kwh = Number((Number(target.today_kwh || 0) + reading.energy_kwh).toFixed(2));
      target.total_kwh = Number((Number(target.total_kwh || 0) + reading.energy_kwh).toFixed(2));
    }
    saveDemoState(db);
    return { reading };
  }

  const adminDelMatch = pathname.match(/^\/api\/(?:admin\/)?meters\/(\d+)$/);
  if (adminDelMatch && method === "DELETE") {
    const id = Number(adminDelMatch[1]);
    db.readings = db.readings.filter((r) => r.id !== id);
    saveDemoState(db);
    return { deleted: true, id };
  }

  if ((pathname === "/api/admin/plants" || pathname === "/api/plants") && method === "POST") {
    const plant = {
      id: String(body.id || `knp-${Date.now()}`).toLowerCase(),
      name: body.name || "Kanpur Solar Plant",
      zone: body.zone || "Kanpur",
      latitude: Number(body.latitude ?? body.lat ?? 26.46),
      longitude: Number(body.longitude ?? body.lon ?? 80.33),
      capacity_kwp: Number(body.capacity_kwp || 50),
      source_type: body.inverter_sn || body.solax_sn ? "solax" : "meter_only",
      manual_status: "auto",
      owner_type: "system",
      owner_id: "",
      status: "normal",
      status_label: "Normal Mode",
      live_kw: Number(((body.capacity_kwp || 50) * 0.62).toFixed(2)),
      today_kwh: 0,
      total_kwh: 0,
      last_updated: new Date().toISOString(),
    };
    db.plants.push(plant);
    saveDemoState(db);
    return { plant };
  }

  if (pathname === "/api/developer/health" || pathname === "/api/dev/health") {
    return {
      checks: {
        database: { ok: true, detail: "Browser Demo Store (localStorage)", latency_ms: 0.4 },
        solax_api: { ok: true, detail: "Simulation telemetry engine active" },
        plant_count: { ok: db.plants.length > 0, detail: `${db.plants.length} plants active` },
        auth_service: { ok: true, detail: "Demo RBAC session active" },
        frontend_serve: { ok: true, detail: "Static GitHub Pages mode" },
      },
    };
  }

  if (pathname === "/api/developer/telemetry" || pathname === "/api/dev/telemetry") {
    const plantId = params.get("plant_id") || "knp-panki";
    const plant = db.plants.find((p) => p.id === plantId) || db.plants[0];
    const baseKw = Number(plant?.live_kw || 120);
    const power_series = [0.62, 0.74, 0.85, 0.96, 1.0, 0.94, 0.88, 0.92].map((f) => ({
      kw: Number((baseKw * f).toFixed(2)),
    }));
    return {
      telemetry: {
        plant_id: plantId,
        sn: "SOLAX-KNP-SIM01",
        acpower: Math.round(baseKw * 1000),
        yieldtoday: plant?.today_kwh || 0,
        yieldtotal: plant?.total_kwh || 0,
        inverterStatus: "102",
        vac1: 231.4,
        fac1: 50.02,
        uploadTime: new Date().toISOString(),
        source: "github_pages_simulation",
      },
      power_series,
    };
  }

  if (pathname === "/api/developer/faults" || pathname === "/api/dev/faults") {
    const simulate = params.get("simulate") === "true";
    const faults = simulate
      ? [
          {
            code: "SOLAX_103",
            severity: "critical",
            description: "Simulated Fault Mode (103): Grid Overvoltage (262.4V) & DC Bus Ripple detected.",
          },
          {
            code: "STALE_TELEMETRY",
            severity: "medium",
            description: "Simulated Telemetry Delay: Last inverter packet age 28 minutes.",
          },
        ]
      : [];
    return { plant_id: params.get("plant_id"), faults, simulated: simulate };
  }

  return {};
}
