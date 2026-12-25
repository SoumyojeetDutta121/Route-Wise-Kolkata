# RouteWise Kolkata 🧭🛠️

A full-stack Flask web application for **A\*-powered smart route planning**, **live fuel cost estimation**, **nearby place exploration**, and a **three-role roadside assistance dispatch platform (Customer → Admin → Technician)** built on the real OpenStreetMap road network of Kolkata.

---

## ✨ Key Features

### 🗺️ Smart Route Planning (Kolkata Road Network)
* **A\* Pathfinding Algorithm:** Computes **Fastest** and **Shortest** routes across Kolkata using OSMnx and NetworkX on a real road graph (`data/roads/kolkata_roads.graphml`).
* **Interactive Leaflet.js Map:** Displays route polylines, road node counts, distance, estimated travel time, major **Via** roads, GPS current-location detection, endpoint swapping, and Kolkata place search.
* **Nearby Places Explorer:** Discover local hangout spots, landmarks, and restaurants around Kolkata using curated GeoJSON datasets.

### ⛽ Live Fuel Cost Calculator
* Uses Kolkata's petrol rate (**₹113.51/L**) to calculate trip fuel consumption and estimated cost in real time.
* Supports vehicle presets (**Bike:** 45 km/L, **Scooter:** 40 km/L, **Car:** 15 km/L) alongside a **live custom mileage input** and one-click **Reset** to default.

### 🚨 Three-Role Roadside Assistance & Dispatch System
Built with **independent role sessions** so Customer, Admin, and Technician portals can run simultaneously in separate tabs of the same browser.

* **Customer Portal:** Register/log in, submit breakdown tickets with vehicle details, problem category, and GPS or manual Kolkata location, and track request status.
* **Admin Dispatch Dashboard:**
  * Ranks registered technicians dynamically using **A\* road ETA**, road distance, **specialty match**, and live availability.
  * Previews each technician's A\* route from their base area to the breakdown pin directly on a Leaflet map.
  * Enforces **busy-technician locks** (`Busy (On Job)`) to prevent double-booking, while retaining an emergency Admin resolve override.
* **Field Technician Portal:**
  * Restricted login exclusively for registered technicians stored in the `technicians` table (no public signup).
  * **Live 10-second polling** (`/api/technician/active-job`) triggers a pulsing notification banner and Web Audio alert chime the moment an admin dispatches a job.
  * Displays customer details, an interactive A\* route map from base to breakdown spot, completed job history, and one-click **Resolve** that automatically frees the technician (`is_available = 1`).

---

## 🧰 Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python, Flask, SQLite3, Werkzeug (`generate_password_hash` / `check_password_hash`) |
| **Routing & Geospatial** | OSMnx, NetworkX (A\* algorithm), GeoJSON, OpenStreetMap |
| **Frontend** | HTML5, CSS3 (Light & Dark Mode), Vanilla JavaScript, Leaflet.js 1.9.4 |

---

## 📁 Project Structure

```text
Route-Wise-Kolkata/
├── algorithms/                  # A* pathfinding & routing logic
├── data/
│   ├── roads/
│   │   ├── kolkata_roads.graphml
│   │   └── kolkata_roads.png
│   ├── kolkata_places.geojson
│   ├── restaurants_kolkata.geojson
│   └── roadside_assistance.db   # Auto-generated locally (gitignored)
├── scripts/                     # Utility & data scripts
├── static/
│   ├── css/
│   └── js/
│       ├── script.js            # Map, A* API calls, live custom mileage calculator
│       └── theme.js             # Light/dark theme persistence
├── templates/                   # Jinja2 templates (Home, Customer, Admin, Technician)
├── admin_setup.py               # Seeds admin credentials in SQLite
├── technicians_setup.py         # Geocodes bases & seeds 10 demo technicians
├── app.py                       # Main Flask application & REST endpoints
├── requirements.txt
└── .gitignore
```

---

## 🗄️ Database Schema (`data/roadside_assistance.db`)

SQLite initializes **4 application tables** automatically on setup:

1. **`customers`** — Registered customer profiles and hashed passwords.
2. **`admin_users`** — Dispatch admin login credentials.
3. **`technicians`** — Technician profiles, specialties, Kolkata base coordinates, live `is_available` flag, `email`, and `password_hash`.
4. **`assistance_requests`** — Breakdown tickets, vehicle/location metadata, status lifecycle (`Pending` → `Accepted` → `Technician Assigned` → `Resolved` / `Rejected`), assigned technician FK, and A\* dispatch distance/ETA.

---

## 🚀 Local Setup & Installation

### 1. Clone the Repository
```powershell
git clone [https://github.com/SoumyojeetDutta121/Route-Wise-Kolkata.git](https://github.com/SoumyojeetDutta121/Route-Wise-Kolkata.git)
cd Route-Wise-Kolkata
```

### 2. Create & Activate a Virtual Environment
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```
*(On macOS/Linux: `source venv/bin/activate`)*

### 3. Install Dependencies
```powershell
pip install -r requirements.txt
```

### 4. Seed Admin & Technician Accounts
Run both setup scripts once to create `data/roadside_assistance.db`, register your admin user, and geocode/seed the 10 Kolkata technicians:
```powershell
python admin_setup.py
python technicians_setup.py
```

### 5. Run the Flask Application
```powershell
python app.py
```
Open **`http://127.0.0.1:5000`** in your browser.

---

## 🔐 Demo Technician Credentials

> **Note:** These are seeded **demo credentials** for testing the Technician Portal (`/technician/login`) locally. Passwords are stored hashed via Werkzeug.

| ID | Technician | Base Area | Specialty | Demo Gmail | Password |
| :-: | :--- | :--- | :--- | :--- | :--- |
| 1 | Soumen Dutta | Salt Lake | Engine | `soumen.dutta@gmail.com` | `Tech@1001` |
| 2 | Anish Das | Howrah | Tyre | `anish.das@gmail.com` | `Tech@1002` |
| 3 | Soumik Ghosh | Park Street | Battery | `soumik.ghosh@gmail.com` | `Tech@1003` |
| 4 | Parthib Das | Behala | Electrical | `parthib.das@gmail.com` | `Tech@1004` |
| 5 | Arjun Singh | New Town | Fuel | `arjun.singh@gmail.com` | `Tech@1005` |
| 6 | Anish Dutta | Shyambazar | General | `anish.dutta@gmail.com` | `Tech@1006` |
| 7 | Anish Neogi | Garia | Engine | `anish.neogi@gmail.com` | `Tech@1007` |
| 8 | Debjit Dey | Tollygunge | Tyre | `debjit.dey@gmail.com` | `Tech@1008` |
| 9 | Prakash Verma | Dum Dum | Battery | `prakash.verma@gmail.com` | `Tech@1009` |
| 10 | Rakesh Sanai | Esplanade | General | `rakesh.sanai@gmail.com` | `Tech@1010` |

---

## 🧪 Testing the End-to-End 3-Role Workflow

1. **Tab 1 (Customer):** Visit `/`, open **Vehicle related issues**, sign up or log in, and submit a breakdown request in Kolkata.
2. **Tab 2 (Technician):** Visit `/technician/login` and sign in with a demo account (e.g., `soumen.dutta@gmail.com` / `Tech@1001`). Leave the tab open.
3. **Tab 3 (Admin):** Visit `/admin/login`, open the incoming request, preview the A\* routes on the map, and click **Assign & Dispatch** for **Soumen Dutta**.
4. **Tab 2 (Technician):** Within 10 seconds, the pulsing **New Dispatch Assigned** alert and chime trigger automatically. Click **View Assignment**, inspect the A\* route map, and click **Mark Work Completed & Resolve Request** to close the ticket and reset availability.

---

## 👤 Author

**Soumyojeet Dutta** — [GitHub (@SoumyojeetDutta121)](https://github.com/SoumyojeetDutta121)
