# SURYA-GRID Kanpur — Interactive Solar Dashboard

A responsive, role-based solar monitoring platform inspired by SURYA-GRID, featuring:
- **Role-Based Views**:
  - **User (Public)**: Live Kanpur City Solar Map, total energy production, daily generation trends, and plant statuses.
  - **Admin (Login-Protected)**: Add & manage smart meter readings (SQLite persistence), override plant statuses, and register new Kanpur sites.
  - **Developer (Login-Protected)**: Live SolaX Cloud telemetry inspector, system health checks, and automated fault classification engine.
- **Zero-dependency Python 3 Backend**: Acts as a secure proxy for your SolaX Cloud `tokenId` and `wifiSn` with 60s caching and rate-limit protection.
- **Static GitHub Pages Frontend (`docs/`)**: Responsive HTML/CSS/ES6 JS with Leaflet.js + Chart.js.

## 1. Run Locally (Windows / macOS / Linux)

1. Copy `backend/.env.example` to `backend/.env`:
   ```powershell
   copy backend\.env.example backend\.env
   ```
2. Edit `backend/.env` and set:
   - `ADMIN_PASSWORD` and `DEV_PASSWORD`
   - `AUTH_SECRET` (any long random string)
   - `SOLAX_TOKEN_ID` and `SOLAX_SN_LIST` (your SolaX Cloud API token and Pocket WiFi/LAN registration number)
3. Start the backend server:
   ```powershell
   python backend/app.py
   ```
4. Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.

## 2. Deploy Frontend to GitHub Pages

1. Push this repository to GitHub (make sure `backend/.env` and `*.db` are **not** committed — `.gitignore` excludes them).
2. Deploy `backend/` to a Python host such as **Render**, **Railway**, or **Fly.io** with start command `python backend/app.py` (set `HOST=0.0.0.0`, `SERVE_FRONTEND=false`, `ALLOWED_ORIGIN=https://<your-username>.github.io`, plus your `SOLAX_*` and password env vars).
3. Update `DEFAULT_PRODUCTION_API_URL` in `docs/js/config.js` to your hosted backend HTTPS URL.
4. In your GitHub repo: **Settings → Pages → Build and deployment**:
   - Source: **Deploy from a branch**
   - Branch: `main` (or `master`), Folder: **`/docs`** → **Save**.
