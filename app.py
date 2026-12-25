from werkzeug.security import check_password_hash, generate_password_hash
import os
import math
import re
import sqlite3
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pandas as pd
import osmnx as ox
import geopandas as gpd
import flask
from shapely.geometry import Point, LineString

from algorithms.astar import astar


# ==========================================
# 1. INITIALIZE FLASK
# ==========================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = flask.Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static")
)

app.secret_key = os.environ.get(
    "FLASK_SECRET_KEY",
    "routewise-local-development-secret"
)

GRAPH_PATH = os.path.join(
    BASE_DIR, "data", "roads", "kolkata_roads.graphml"
)

PLACES_PATH = os.path.join(
    BASE_DIR, "data", "kolkata_places.geojson"
)

DATABASE_PATH = os.path.join(
    BASE_DIR, "data", "roadside_assistance.db"
)


# ==========================================
# 2. UTC TO INDIAN TIME FILTER
# ==========================================

@app.template_filter("ist_datetime")
def ist_datetime(value):
    if not value:
        return "Not available"

    try:
        utc_time = datetime.strptime(
            str(value), "%Y-%m-%d %H:%M:%S"
        ).replace(tzinfo=timezone.utc)

        indian_time = utc_time.astimezone(
            ZoneInfo("Asia/Kolkata")
        )

        return indian_time.strftime(
            "%d %b %Y, %I:%M:%S %p"
        )
    except (ValueError, TypeError):
        return str(value)


# ==========================================
# 3. DATABASE FUNCTIONS
# ==========================================

def get_db_connection():
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database():
    os.makedirs(os.path.dirname(DATABASE_PATH), exist_ok=True)

    connection = get_db_connection()

    try:
        # Assistance requests table
        connection.execute("""
            CREATE TABLE IF NOT EXISTS assistance_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                email TEXT NOT NULL,
                vehicle_type TEXT NOT NULL,
                vehicle_model TEXT NOT NULL,
                registration_number TEXT NOT NULL,
                problem_category TEXT NOT NULL,
                problem_description TEXT NOT NULL,
                manual_location TEXT,
                latitude REAL,
                longitude REAL,
                status TEXT NOT NULL DEFAULT 'Pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Customer accounts table
        connection.execute("""
            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                phone TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Technicians table (populated by technicians_setup.py)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS technicians (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                specialty TEXT NOT NULL,
                base_area TEXT NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                is_available INTEGER NOT NULL DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Safely migrate existing assistance_requests table
        columns = connection.execute(
            "PRAGMA table_info(assistance_requests)"
        ).fetchall()

        column_names = [column["name"] for column in columns]

        if "customer_id" not in column_names:
            connection.execute("""
                ALTER TABLE assistance_requests
                ADD COLUMN customer_id INTEGER
                REFERENCES customers(id)
            """)

        if "assigned_technician_id" not in column_names:
            connection.execute("""
                ALTER TABLE assistance_requests
                ADD COLUMN assigned_technician_id INTEGER
                REFERENCES technicians(id)
            """)

        if "dispatch_distance_km" not in column_names:
            connection.execute("""
                ALTER TABLE assistance_requests
                ADD COLUMN dispatch_distance_km REAL
            """)

        if "dispatch_eta_minutes" not in column_names:
            connection.execute("""
                ALTER TABLE assistance_requests
                ADD COLUMN dispatch_eta_minutes REAL
            """)
        # Safely migrate technicians table for login credentials
        tech_columns = [
            col["name"]
            for col in connection.execute("PRAGMA table_info(technicians)").fetchall()
        ]

        if "email" not in tech_columns:
            connection.execute("ALTER TABLE technicians ADD COLUMN email TEXT")

        if "password_hash" not in tech_columns:
            connection.execute("ALTER TABLE technicians ADD COLUMN password_hash TEXT")

        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_technicians_email
            ON technicians(email)
        """)

        connection.commit()
        print("Customer, technician and assistance databases initialized successfully!")

    finally:
        connection.close()


# ==========================================
# 4. LOAD KOLKATA ROAD NETWORK
# ==========================================

print("Loading Kolkata road network...")

G = ox.io.load_graphml(GRAPH_PATH)

print("Road network loaded!")
print("Total nodes:", len(G.nodes))
print("Total edges:", len(G.edges))


# ==========================================
# 5. ADD SPEED AND TRAVEL TIME
# ==========================================

print("Estimating road speeds...")

# Estimated baseline speeds (km/h) by road type — not live traffic data
hwy_speeds = {
    "motorway": 60,
    "trunk": 50,
    "primary": 40,
    "secondary": 32,
    "tertiary": 25,
    "unclassified": 20,
    "residential": 16,
    "living_street": 12,
    "service": 15,
    "motorway_link": 40,
    "trunk_link": 35,
    "primary_link": 30,
    "secondary_link": 25,
    "tertiary_link": 20,
}

# Clear existing OSM maxspeed/speed_kph tags so hwy_speeds apply uniformly
for _, _, edge_data in G.edges(data=True):
    edge_data.pop("maxspeed", None)
    edge_data.pop("speed_kph", None)

G = ox.routing.add_edge_speeds(G, hwy_speeds=hwy_speeds, fallback=20)

print("Calculating road travel times...")
G = ox.routing.add_edge_travel_times(G)

speed_count = len({
    round(float(data.get("speed_kph", 0)), 1)
    for _, _, data in G.edges(data=True)
})
print(
    f"Speed and travel time added successfully! "
    f"({speed_count} distinct speed values)"
)


# ==========================================
# 6. LOAD KOLKATA BOUNDARY
# ==========================================

print("Loading Kolkata boundary...")

kolkata_boundary = ox.geocode_to_gdf(
    "Kolkata, West Bengal, India"
).geometry.iloc[0]

print("Kolkata boundary loaded!")


# ==========================================
# 7. LOAD PLACES DATASET
# ==========================================

print("Loading restaurants, cafes and hotels...")

places_gdf = gpd.read_file(PLACES_PATH)

if places_gdf.crs is None:
    places_gdf = places_gdf.set_crs("EPSG:4326")

places_gdf = places_gdf.reset_index(drop=True)
places_metric = places_gdf.to_crs(epsg=32645)

print("Places dataset loaded successfully!")
print("Total places:", len(places_gdf))


# ==========================================
# 8. LOCATION SEARCH FUNCTION & API
# ==========================================

def get_coordinates(location):
    search_queries = [
        location + ", Kolkata, West Bengal, India",
        location + ", North Kolkata, West Bengal, India",
        location + ", West Bengal, India"
    ]

    for query in search_queries:
        try:
            lat, lon = ox.geocode(query)
            point = Point(lon, lat)

            if kolkata_boundary.covers(point):
                return lat, lon

        except Exception:
            continue

    return None


@app.route("/api/location-search", methods=["GET"])
def search_location():

    location = flask.request.args.get("location", "").strip()

    if not location:
        return flask.jsonify({
            "error": "Please enter a location."
        }), 400

    coordinates = get_coordinates(location)

    if coordinates is None:
        return flask.jsonify({
            "error": "Location not found inside Kolkata."
        }), 404

    lat, lon = coordinates

    return flask.jsonify({
        "name": location,
        "lat": lat,
        "lon": lon
    })


# ==========================================
# 9. HOME AND OTHER PAGES
# ==========================================

@app.route("/favicon.ico")
def favicon():
    return "", 204


@app.route("/")
def home():
    return flask.render_template("index.html")


@app.route("/explore")
def explore():
    return flask.render_template("explore.html")


@app.route("/assistance")
def assistance():
    if not flask.session.get("customer_id"):
        return flask.redirect(flask.url_for("customer_auth"))

    return flask.render_template("assistance.html")


# ==========================================
# 10. ROUTE API - CUSTOM A*
# ==========================================

@app.route("/api/route", methods=["POST"])
def calculate_route():
    data = flask.request.get_json(silent=True) or {}

    source = data.get("source")
    destination = data.get("destination")
    raw_mode = data.get("mode", "fastest")
    gps_source = data.get("source_coords")

    mode = raw_mode.strip().lower() if isinstance(raw_mode, str) else "fastest"

    if mode not in ("fastest", "shortest"):
        print(
            f"Warning: unexpected route mode received ({raw_mode!r}); "
            "defaulting to 'fastest'"
        )
        mode = "fastest"

    if not isinstance(source, str) or not isinstance(destination, str):
        return flask.jsonify({
            "error": "Source and destination must be text."
        }), 400

    source = source.strip()
    destination = destination.strip()

    if not source or not destination:
        return flask.jsonify({
            "error": "Source and destination are required."
        }), 400

    # Use GPS coordinates if provided, otherwise geocode the source text
    if isinstance(gps_source, dict) and "lat" in gps_source and "lon" in gps_source:
        raw_lat = gps_source["lat"]
        raw_lon = gps_source["lon"]

        if isinstance(raw_lat, bool) or isinstance(raw_lon, bool):
            return flask.jsonify({
                "error": "Invalid GPS coordinates received."
            }), 400

        try:
            source_lat = float(raw_lat)
            source_lon = float(raw_lon)

            if not (
                math.isfinite(source_lat)
                and math.isfinite(source_lon)
                and -90 <= source_lat <= 90
                and -180 <= source_lon <= 180
            ):
                return flask.jsonify({
                    "error": "Invalid GPS coordinates received."
                }), 400

            if not kolkata_boundary.covers(Point(source_lon, source_lat)):
                return flask.jsonify({
                    "error": "Your current GPS location is outside Kolkata."
                }), 404

            source_coords = (source_lat, source_lon)
        except (ValueError, TypeError):
            return flask.jsonify({
                "error": "Invalid GPS coordinates received."
            }), 400
    else:
        source_coords = get_coordinates(source)

    dest_coords = get_coordinates(destination)

    if source_coords is None:
        return flask.jsonify({
            "error": "Source location not found inside Kolkata."
        }), 404

    if dest_coords is None:
        return flask.jsonify({
            "error": "Destination location not found inside Kolkata."
        }), 404

    source_lat, source_lon = source_coords
    dest_lat, dest_lon = dest_coords

    start = ox.distance.nearest_nodes(
        G, X=source_lon, Y=source_lat
    )

    goal = ox.distance.nearest_nodes(
        G, X=dest_lon, Y=dest_lat
    )

    path, travel_time, distance, via_roads = astar(
        G, start, goal, mode=mode
    )

    if not path:
        return flask.jsonify({
            "error": "No route found between these locations."
        }), 404

    print(
        f"Route calculated: {source} -> {destination} | "
        f"mode={mode} | dist={distance / 1000:.2f} km | "
        f"time={travel_time:.2f}s | nodes={len(path)}"
    )

    route_coordinates = [
        {
            "lat": G.nodes[node]["y"],
            "lon": G.nodes[node]["x"]
        }
        for node in path
    ]

    estimated_time_minutes = travel_time / 60

    return flask.jsonify({
        "message": f"{mode.capitalize()} estimated route found successfully!",
        "mode": mode,
        "source": source,
        "destination": destination,
        "total_nodes": len(path),
        "distance_km": round(distance / 1000, 2),
        "travel_time_seconds": round(travel_time, 2),
        "estimated_time_minutes": round(estimated_time_minutes, 2),
        "via_roads": via_roads,
        "route": route_coordinates
    })


# ==========================================
# 11. NEARBY PLACES API
# ==========================================

def clean_place_field(value):
    if isinstance(value, (list, tuple)):
        return ", ".join(
            part for part in (clean_place_field(item) for item in value) if part
        )

    if isinstance(value, dict) or value is None:
        return ""

    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        return ""

    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        return str(int(value))

    text = str(value).strip()
    if text.lower() in ("nan", "none", "null"):
        return ""

    return text


@app.route("/api/nearby", methods=["POST"])
def find_nearby_places():
    data = flask.request.get_json(silent=True) or {}

    route_coordinates = data.get("route")
    selected_categories = data.get("categories")
    raw_radius = data.get("radius", 500)

    # Validate adjustable search radius (metres)
    if isinstance(raw_radius, bool):
        return flask.jsonify({
            "error": "Search radius must be a number in metres."
        }), 400

    try:
        radius_m = float(raw_radius)
    except (ValueError, TypeError):
        return flask.jsonify({
            "error": "Search radius must be a number in metres."
        }), 400

    if not math.isfinite(radius_m) or not (100 <= radius_m <= 2000):
        return flask.jsonify({
            "error": "Search radius must be between 100 and 2000 metres."
        }), 400

    radius_m = int(round(radius_m))

    if not isinstance(route_coordinates, list) or len(route_coordinates) < 2:
        return flask.jsonify({
            "error": "Valid route coordinates are required."
        }), 400

    allowed_categories = {"restaurant", "cafe", "hotel"}

    if (
        not isinstance(selected_categories, list)
        or not selected_categories
        or not all(
            isinstance(category, str) and category in allowed_categories
            for category in selected_categories
        )
    ):
        return flask.jsonify({
            "error": "Please select at least one valid category."
        }), 400

    selected_categories = set(selected_categories)

    try:
        route_points = []

        for point in route_coordinates:
            if not isinstance(point, dict):
                raise ValueError("Invalid route point.")

            lat = float(point["lat"])
            lon = float(point["lon"])

            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError("Invalid coordinates.")

            route_points.append((lon, lat))

        route_line = LineString(route_points)

        if route_line.is_empty or not route_line.is_valid:
            raise ValueError("Invalid route geometry.")

        route_metric = gpd.GeoSeries(
            [route_line], crs="EPSG:4326"
        ).to_crs(epsg=32645).iloc[0]

    except (ValueError, TypeError, KeyError, OverflowError):
        return flask.jsonify({
            "error": "Invalid route coordinates."
        }), 400

    nearby_places = []

    for index, row in places_gdf.iterrows():
        original_geometry = row.geometry
        metric_geometry = places_metric.geometry.iloc[index]

        if original_geometry is None or original_geometry.is_empty:
            continue

        if metric_geometry is None or metric_geometry.is_empty:
            continue

        amenity = row.get("amenity", "")
        tourism = row.get("tourism", "")

        if amenity == "restaurant":
            category = "restaurant"
        elif amenity == "cafe":
            category = "cafe"
        elif tourism == "hotel":
            category = "hotel"
        else:
            continue

        if category not in selected_categories:
            continue

        distance = route_metric.distance(metric_geometry)

        if distance > radius_m:
            continue

        location = original_geometry.representative_point()
        name = clean_place_field(row.get("name")) or "Unnamed place"

        nearby_places.append({
            "name": name,
            "category": category,
            "lat": location.y,
            "lon": location.x,
            "distance_from_route_m": round(distance, 2),
            "cuisine": clean_place_field(row.get("cuisine")),
            "opening_hours": clean_place_field(row.get("opening_hours")),
            "stars": clean_place_field(row.get("stars")),
            "phone": clean_place_field(row.get("phone")),
            "website": clean_place_field(row.get("website"))
        })

    nearby_places.sort(
        key=lambda place: place["distance_from_route_m"]
    )

    print(
        f"Found {len(nearby_places)} nearby places "
        f"within {radius_m}m for categories: {selected_categories}"
    )

    return flask.jsonify({
        "message": "Nearby places found successfully!",
        "radius_m": radius_m,
        "total_places": len(nearby_places),
        "places": nearby_places
    })


# ==========================================
# 12A. A* TECHNICIAN DISPATCH & KOLKATA LOCATION HELPERS
# ==========================================

PROBLEM_TO_SPECIALTY = {
    "engine problem": "engine",
    "flat tyre": "tyre",
    "battery issue": "battery",
    "electrical issue": "electrical",
    "fuel problem": "fuel",
    "brake problem": "general",
    "other": "general",
}

MANUAL_LOCATION_CACHE = {}

GENERIC_LOCATION_TOKENS = {
    "kolkata",
    "calcutta",
    "west bengal",
    "westbengal",
    "wb",
    "india",
}


def get_specialty_match(problem_category, tech_specialty):
    target = PROBLEM_TO_SPECIALTY.get(
        str(problem_category or "").strip().lower(),
        ""
    )
    specialty = str(tech_specialty or "").strip().lower()

    if target and specialty == target:
        return "exact"
    if specialty == "general":
        return "general"
    return None


def is_in_kolkata_service_area(lat, lon):
    if not (math.isfinite(lat) and math.isfinite(lon)):
        return False

    if kolkata_boundary.covers(Point(lon, lat)):
        return True

    # Covers Greater Kolkata technician bases (Salt Lake, New Town, Dum Dum, Howrah, Behala, Garia)
    return 22.20 <= lat <= 22.90 and 88.05 <= lon <= 88.70


def build_kolkata_geocode_queries(raw_location):
    cleaned = re.sub(
        r"\bwest\s*bengal\b",
        "West Bengal",
        raw_location,
        flags=re.IGNORECASE
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,")

    parts = [p.strip() for p in cleaned.split(",") if p.strip()]
    core_parts = [
        p for p in parts
        if p.lower() not in GENERIC_LOCATION_TOKENS
    ]

    queries = []

    def add_query(text):
        q = text.strip(" ,")
        if q and q not in queries:
            queries.append(q)

    # 1. Core locality without duplicated city/state (e.g. "gariahat, Kolkata, West Bengal, India")
    if core_parts:
        core_joined = ", ".join(core_parts)
        add_query(f"{core_joined}, Kolkata, West Bengal, India")

        stripped = re.sub(
            r"^(near|beside|opposite|opp\.?|behind|in front of)\s+",
            "",
            core_joined,
            flags=re.IGNORECASE,
        ).strip()
        if stripped and stripped != core_joined:
            add_query(f"{stripped}, Kolkata, West Bengal, India")

    # 2. Normalized full string
    add_query(cleaned)
    if "india" not in cleaned.lower():
        add_query(f"{cleaned}, India")

    # 3. Fallback: try individual non-generic parts one by one
    for part in core_parts:
        add_query(f"{part}, Kolkata, West Bengal, India")
        add_query(f"{part}, West Bengal, India")

    return queries


def resolve_breakdown_location(request_data):
    lat = request_data["latitude"]
    lon = request_data["longitude"]

    # 1. Use saved GPS coordinates if valid and within Greater Kolkata
    if lat is not None and lon is not None:
        try:
            lat_f = float(lat)
            lon_f = float(lon)
            if is_in_kolkata_service_area(lat_f, lon_f):
                return {
                    "lat": lat_f,
                    "lon": lon_f,
                    "source": "Customer GPS"
                }
        except (ValueError, TypeError):
            pass

    # 2. Fallback: smart geocode for manual location inside Greater Kolkata
    manual = (request_data["manual_location"] or "").strip()
    if not manual:
        return None

    cache_key = manual.lower()
    if cache_key in MANUAL_LOCATION_CACHE:
        return MANUAL_LOCATION_CACHE[cache_key]

    for query in build_kolkata_geocode_queries(manual):
        try:
            g_lat, g_lon = ox.geocode(query)
            if is_in_kolkata_service_area(float(g_lat), float(g_lon)):
                result = {
                    "lat": float(g_lat),
                    "lon": float(g_lon),
                    "source": f"Manual Location ({manual})"
                }
                MANUAL_LOCATION_CACHE[cache_key] = result
                print(
                    f"Resolved breakdown location '{manual}' via '{query}' "
                    f"-> ({g_lat:.5f}, {g_lon:.5f})"
                )
                return result
        except Exception:
            continue

    return None


def compute_single_technician_route(tech, breakdown_loc):
    start_node = ox.distance.nearest_nodes(
        G, X=float(tech["longitude"]), Y=float(tech["latitude"])
    )
    goal_node = ox.distance.nearest_nodes(
        G, X=float(breakdown_loc["lon"]), Y=float(breakdown_loc["lat"])
    )

    path, travel_time, distance, via_roads = astar(
        G, start_node, goal_node, mode="fastest"
    )

    if not path:
        return None

    route_coords = [
        {"lat": G.nodes[node]["y"], "lon": G.nodes[node]["x"]}
        for node in path
    ]

    return {
        "distance_km": round(distance / 1000, 2),
        "eta_minutes": max(1.0, round(travel_time / 60, 1)),
        "via_roads": via_roads,
        "route": route_coords,
    }


def compute_ranked_technicians(request_data, technicians):
    breakdown_loc = resolve_breakdown_location(request_data)
    ranked = []

    for tech in technicians:
        entry = {
            "id": tech["id"],
            "name": tech["name"],
            "phone": tech["phone"],
            "specialty": tech["specialty"],
            "base_area": tech["base_area"],
            "latitude": float(tech["latitude"]),
            "longitude": float(tech["longitude"]),
            "is_available": bool(tech["is_available"]),
            "match_type": get_specialty_match(
                request_data["problem_category"], tech["specialty"]
            ),
            "distance_km": None,
            "eta_minutes": None,
            "via_roads": [],
            "route": [],
        }

        if breakdown_loc is not None:
            route_info = compute_single_technician_route(tech, breakdown_loc)
            if route_info:
                entry.update(route_info)

        ranked.append(entry)

    # Sort: available first, then fastest A* ETA, then shortest road distance
    ranked.sort(
        key=lambda t: (
            0 if t["is_available"] else 1,
            t["eta_minutes"] if t["eta_minutes"] is not None else float("inf"),
            t["distance_km"] if t["distance_km"] is not None else float("inf"),
        )
    )

    return breakdown_loc, ranked


# ==========================================
# 12B. INSTANT GPS SERVICE-AREA CHECK API
# ==========================================

@app.route("/api/check-location", methods=["POST"])
def check_assistance_location():
    data = flask.request.get_json(silent=True) or {}
    raw_lat = data.get("latitude")
    raw_lon = data.get("longitude")

    if isinstance(raw_lat, bool) or isinstance(raw_lon, bool):
        return flask.jsonify({
            "in_kolkata": False,
            "error": "Invalid GPS coordinates."
        }), 400

    try:
        lat = float(raw_lat)
        lon = float(raw_lon)
    except (ValueError, TypeError):
        return flask.jsonify({
            "in_kolkata": False,
            "error": "Invalid GPS coordinates."
        }), 400

    if not (
        math.isfinite(lat)
        and math.isfinite(lon)
        and -90 <= lat <= 90
        and -180 <= lon <= 180
    ):
        return flask.jsonify({
            "in_kolkata": False,
            "error": "Invalid GPS coordinates."
        }), 400

    if not is_in_kolkata_service_area(lat, lon):
        return flask.jsonify({
            "in_kolkata": False,
            "error": (
                "Service is currently available only inside Kolkata. "
                "Your current GPS location is outside our Kolkata service area."
            )
        }), 200

    return flask.jsonify({
        "in_kolkata": True,
        "message": "Kolkata GPS location detected successfully!"
    }), 200


# ==========================================
# 12C. ROADSIDE ASSISTANCE REQUEST API
# ==========================================

@app.route("/api/assistance", methods=["POST"])
def submit_assistance_request():

    if not flask.session.get("customer_id"):
        return flask.jsonify({
            "error": "Please log in before requesting assistance."
        }), 401

    customer_id = flask.session["customer_id"]

    data = flask.request.get_json(silent=True)

    if not isinstance(data, dict):
        return flask.jsonify({
            "error": "Invalid request data."
        }), 400

    full_name = data.get("fullName")
    phone = data.get("phone")
    email = data.get("email")

    vehicle_type = data.get("vehicleType")
    vehicle_model = data.get("vehicleModel")
    registration_number = data.get("registrationNumber")

    problem_category = data.get("problemCategory")
    problem_description = data.get("problemDescription")

    manual_location = data.get("manualLocation")
    latitude = data.get("latitude")
    longitude = data.get("longitude")

    required_fields = {
        "Full name": full_name,
        "Phone": phone,
        "Email": email,
        "Vehicle type": vehicle_type,
        "Vehicle model": vehicle_model,
        "Registration number": registration_number,
        "Problem category": problem_category,
        "Problem description": problem_description
    }

    for field_name, value in required_fields.items():
        if not isinstance(value, str) or not value.strip():
            return flask.jsonify({
                "error": f"{field_name} is required."
            }), 400

    full_name = full_name.strip()
    phone = phone.strip()
    email = email.strip().lower()

    vehicle_type = vehicle_type.strip()
    vehicle_model = vehicle_model.strip()
    registration_number = registration_number.strip().upper()

    problem_category = problem_category.strip()
    problem_description = problem_description.strip()

    allowed_vehicle_types = {
        "Bike", "Scooter", "Car", "SUV", "Other"
    }

    if vehicle_type not in allowed_vehicle_types:
        return flask.jsonify({
            "error": "Invalid vehicle type."
        }), 400

    allowed_problem_categories = {
        "Engine Problem",
        "Flat Tyre",
        "Battery Issue",
        "Brake Problem",
        "Fuel Problem",
        "Electrical Issue",
        "Other"
    }

    if problem_category not in allowed_problem_categories:
        return flask.jsonify({
            "error": "Invalid problem category."
        }), 400

    if len(full_name) > 100 or len(phone) > 20:
        return flask.jsonify({
            "error": "Name or phone number is too long."
        }), 400

    if len(email) > 254 or len(vehicle_model) > 100:
        return flask.jsonify({
            "error": "Email or vehicle model is too long."
        }), 400

    if len(registration_number) > 30:
        return flask.jsonify({
            "error": "Invalid registration number."
        }), 400

    if len(problem_description) > 2000:
        return flask.jsonify({
            "error": "Problem description is too long."
        }), 400

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return flask.jsonify({
            "error": "Please enter a valid email address."
        }), 400

    phone_digits = re.sub(r"\D", "", phone)

    if not 7 <= len(phone_digits) <= 15:
        return flask.jsonify({
            "error": "Please enter a valid phone number."
        }), 400

    if not re.fullmatch(r"[0-9+\-\s()]+", phone):
        return flask.jsonify({
            "error": "Invalid phone number format."
        }), 400

    if manual_location is not None:
        if not isinstance(manual_location, str):
            return flask.jsonify({
                "error": "Invalid location."
            }), 400

        manual_location = manual_location.strip()

        if len(manual_location) > 300:
            return flask.jsonify({
                "error": "Location description is too long."
            }), 400

        if not manual_location:
            manual_location = None

    # Validate GPS or manual location inside Kolkata
    try:
        if latitude in (None, "") and longitude in (None, ""):
            latitude = None
            longitude = None

            if not manual_location:
                return flask.jsonify({
                    "error": "Please provide your location inside Kolkata."
                }), 400

            resolved = resolve_breakdown_location({
                "latitude": None,
                "longitude": None,
                "manual_location": manual_location
            })

            if resolved is None:
                return flask.jsonify({
                    "error": (
                        "Service is currently available only inside Kolkata. "
                        "Please enter a valid Kolkata location or landmark."
                    )
                }), 400

            latitude = resolved["lat"]
            longitude = resolved["lon"]

        elif latitude in (None, "") or longitude in (None, ""):
            return flask.jsonify({
                "error": "Both GPS coordinates are required."
            }), 400

        else:
            if isinstance(latitude, bool) or isinstance(longitude, bool):
                raise ValueError("Invalid GPS coordinates.")

            latitude = float(latitude)
            longitude = float(longitude)

            if not (
                math.isfinite(latitude)
                and math.isfinite(longitude)
                and -90 <= latitude <= 90
                and -180 <= longitude <= 180
            ):
                return flask.jsonify({
                    "error": "Invalid GPS coordinates."
                }), 400

            if not is_in_kolkata_service_area(latitude, longitude):
                return flask.jsonify({
                    "error": (
                        "Service is currently available only inside Kolkata. "
                        "Your current location is outside our Kolkata service area."
                    )
                }), 400

    except (ValueError, TypeError, OverflowError):
        return flask.jsonify({
            "error": "Invalid GPS coordinates."
        }), 400

    connection = get_db_connection()

    try:
        cursor = connection.execute("""
            INSERT INTO assistance_requests (
                customer_id,
                full_name,
                phone,
                email,
                vehicle_type,
                vehicle_model,
                registration_number,
                problem_category,
                problem_description,
                manual_location,
                latitude,
                longitude
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            customer_id,
            full_name,
            phone,
            email,
            vehicle_type,
            vehicle_model,
            registration_number,
            problem_category,
            problem_description,
            manual_location,
            latitude,
            longitude
        ))

        connection.commit()
        request_id = cursor.lastrowid

    except sqlite3.Error:
        connection.rollback()
        app.logger.exception("Failed to save assistance request")

        return flask.jsonify({
            "error": "Unable to save your assistance request."
        }), 500

    finally:
        connection.close()

    print(
        f"New assistance request received: #{request_id} "
        f"for customer #{customer_id}"
    )

    return flask.jsonify({
        "message": "Your assistance request has been submitted successfully!",
        "request_id": request_id,
        "status": "Pending"
    }), 201


# ==========================================
# 13. ADMIN AUTHENTICATION
# ==========================================

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():

    if flask.session.get("admin_id"):
        return flask.redirect(flask.url_for("admin_dashboard"))

    error = None

    if flask.request.method == "POST":
        username = flask.request.form.get("username", "").strip()
        password = flask.request.form.get("password", "")

        conn = get_db_connection()

        try:
            admin = conn.execute(
                "SELECT * FROM admin_users WHERE username = ?",
                (username,)
            ).fetchone()
        finally:
            conn.close()

        if admin and check_password_hash(
            admin["password_hash"], password
        ):
            flask.session.pop("admin_id", None)
            flask.session.pop("admin_username", None)

            flask.session["admin_id"] = admin["id"]
            flask.session["admin_username"] = admin["username"]

            return flask.redirect(
                flask.url_for("admin_dashboard")
            )

        error = "Invalid username or password."

    return flask.render_template(
        "admin_login.html",
        error=error
    )


# ==========================================
# 14. ADMIN DASHBOARD
# ==========================================

@app.route("/admin")
def admin_dashboard():

    if not flask.session.get("admin_id"):
        return flask.redirect(flask.url_for("admin_login"))

    conn = get_db_connection()

    try:
        requests = conn.execute("""
            SELECT
                r.*,
                t.name AS technician_name,
                t.base_area AS technician_base_area,
                t.specialty AS technician_specialty
            FROM assistance_requests r
            LEFT JOIN technicians t ON r.assigned_technician_id = t.id
            ORDER BY r.created_at DESC
        """).fetchall()
    finally:
        conn.close()

    return flask.render_template(
        "admin_dashboard.html",
        requests=requests,
        admin_username=flask.session["admin_username"]
    )


# ==========================================
# 15. ADMIN LOGOUT
# ==========================================

@app.route("/admin/logout")
def admin_logout():
    flask.session.pop("admin_id", None)
    flask.session.pop("admin_username", None)

    return flask.redirect(flask.url_for("admin_login"))


# ==========================================
# 16. ADMIN - VIEW REQUEST DETAILS + A* DISPATCH
# ==========================================

@app.route("/admin/request/<int:request_id>")
def admin_request_details(request_id):

    if not flask.session.get("admin_id"):
        return flask.redirect(flask.url_for("admin_login"))

    conn = get_db_connection()

    try:
        request_data = conn.execute("""
            SELECT
                r.*,
                t.name AS technician_name,
                t.phone AS technician_phone,
                t.specialty AS technician_specialty,
                t.base_area AS technician_base_area,
                t.latitude AS technician_lat,
                t.longitude AS technician_lon
            FROM assistance_requests r
            LEFT JOIN technicians t ON r.assigned_technician_id = t.id
            WHERE r.id = ?
        """, (request_id,)).fetchone()

        if request_data is None:
            return "Assistance request not found.", 404

        technicians = conn.execute("""
            SELECT *
            FROM technicians
            ORDER BY id ASC
        """).fetchall()
    finally:
        conn.close()

    breakdown_location, ranked_technicians = compute_ranked_technicians(
        request_data, technicians
    )

    return flask.render_template(
        "admin_request_details.html",
        request=request_data,
        breakdown_location=breakdown_location,
        ranked_technicians=ranked_technicians
    )


# ==========================================
# 17. ADMIN - UPDATE REQUEST STATUS
# ==========================================

@app.route(
    "/admin/request/<int:request_id>/status",
    methods=["POST"]
)
def update_request_status(request_id):

    if not flask.session.get("admin_id"):
        return flask.redirect(flask.url_for("admin_login"))

    new_status = flask.request.form.get("status", "").strip()

    if new_status not in ["Accepted", "Rejected", "Resolved"]:
        return "Invalid request status.", 400

    conn = get_db_connection()

    try:
        existing = conn.execute(
            "SELECT assigned_technician_id FROM assistance_requests WHERE id = ?",
            (request_id,)
        ).fetchone()

        if existing is None:
            return "Assistance request not found.", 404

        conn.execute("""
            UPDATE assistance_requests
            SET status = ?
            WHERE id = ?
        """, (new_status, request_id))

        # Free assigned technician once job is resolved or rejected
        if new_status in ("Resolved", "Rejected") and existing["assigned_technician_id"]:
            conn.execute("""
                UPDATE technicians
                SET is_available = 1
                WHERE id = ?
            """, (existing["assigned_technician_id"],))

        conn.commit()

    finally:
        conn.close()

    flask.flash(
        f"Request #{request_id} has been marked as {new_status}."
    )

    return flask.redirect(
        flask.url_for(
            "admin_request_details",
            request_id=request_id
        )
    )

# ==========================================
# 17B. ADMIN - ASSIGN TECHNICIAN VIA A* DISPATCH
# ==========================================

@app.route(
    "/admin/request/<int:request_id>/assign",
    methods=["POST"]
)
def assign_technician(request_id):

    if not flask.session.get("admin_id"):
        return flask.redirect(flask.url_for("admin_login"))

    raw_tech_id = flask.request.form.get("technician_id", "").strip()

    try:
        tech_id = int(raw_tech_id)
    except (ValueError, TypeError):
        return "Invalid technician selected.", 400

    conn = get_db_connection()

    try:
        request_data = conn.execute(
            "SELECT * FROM assistance_requests WHERE id = ?",
            (request_id,)
        ).fetchone()

        if request_data is None:
            return "Assistance request not found.", 404

        if request_data["status"] in ("Resolved", "Rejected"):
            flask.flash(
                f"Cannot assign a technician to a {request_data['status']} request."
            )
            return flask.redirect(
                flask.url_for("admin_request_details", request_id=request_id)
            )

        tech = conn.execute(
            "SELECT * FROM technicians WHERE id = ?",
            (tech_id,)
        ).fetchone()

        if tech is None:
            return "Technician not found.", 404

        if request_data["assigned_technician_id"] == tech_id:
            flask.flash(
                f"{tech['name']} is already assigned to Request #{request_id}."
            )
            return flask.redirect(
                flask.url_for("admin_request_details", request_id=request_id)
            )

        # Atomically lock the technician only if currently available
        claim_cursor = conn.execute("""
            UPDATE technicians
            SET is_available = 0
            WHERE id = ? AND is_available = 1
        """, (tech_id,))

        if claim_cursor.rowcount == 0:
            conn.rollback()
            flask.flash(
                f"{tech['name']} is currently on another active job and cannot be assigned."
            )
            return flask.redirect(
                flask.url_for("admin_request_details", request_id=request_id)
            )

        distance_km = None
        eta_minutes = None
        breakdown_loc = resolve_breakdown_location(request_data)

        if breakdown_loc is not None:
            route_info = compute_single_technician_route(tech, breakdown_loc)
            if route_info:
                distance_km = route_info["distance_km"]
                eta_minutes = route_info["eta_minutes"]

        # Free any previously assigned technician if reassigning this request
        previous_tech_id = request_data["assigned_technician_id"]
        if previous_tech_id and previous_tech_id != tech_id:
            conn.execute(
                "UPDATE technicians SET is_available = 1 WHERE id = ?",
                (previous_tech_id,)
            )

        conn.execute("""
            UPDATE assistance_requests
            SET
                assigned_technician_id = ?,
                dispatch_distance_km = ?,
                dispatch_eta_minutes = ?,
                status = 'Technician Assigned'
            WHERE id = ?
        """, (tech_id, distance_km, eta_minutes, request_id))

        conn.commit()

    finally:
        conn.close()

    if distance_km is not None and eta_minutes is not None:
        flask.flash(
            f"Dispatched {tech['name']} ({tech['base_area']}) — "
            f"A* road distance: {distance_km} km, Est. arrival: {eta_minutes} min."
        )
    else:
        flask.flash(
            f"Dispatched {tech['name']} ({tech['base_area']}) to Request #{request_id}."
        )

    return flask.redirect(
        flask.url_for("admin_request_details", request_id=request_id)
    )


# ==========================================
# 18. CUSTOMER AUTHENTICATION PAGE
# ==========================================

@app.route("/customer")
def customer_auth():

    if flask.session.get("customer_id"):
        return flask.redirect(
            flask.url_for("customer_dashboard")
        )

    return flask.render_template("customer_auth.html")


# ==========================================
# 19. CUSTOMER SIGNUP
# ==========================================

@app.route("/customer/signup", methods=["POST"])
def customer_signup():

    full_name = flask.request.form.get(
        "full_name", ""
    ).strip()

    email = flask.request.form.get(
        "email", ""
    ).strip().lower()

    phone = flask.request.form.get(
        "phone", ""
    ).strip()

    password = flask.request.form.get("password", "")
    confirm_password = flask.request.form.get(
        "confirm_password", ""
    )

    if not all([
        full_name, email, phone, password, confirm_password
    ]):
        return flask.render_template(
            "customer_auth.html",
            error="Please fill in all the fields."
        )

    if len(full_name) > 100 or len(phone) > 20 or len(email) > 254:
        return flask.render_template(
            "customer_auth.html",
            error="One or more fields are too long."
        )

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return flask.render_template(
            "customer_auth.html",
            error="Please enter a valid email address."
        )

    phone_digits = re.sub(r"\D", "", phone)

    if not 7 <= len(phone_digits) <= 15:
        return flask.render_template(
            "customer_auth.html",
            error="Please enter a valid phone number."
        )

    if password != confirm_password:
        return flask.render_template(
            "customer_auth.html",
            error="Passwords do not match."
        )

    if len(password) < 8:
        return flask.render_template(
            "customer_auth.html",
            error="Password must contain at least 8 characters."
        )

    password_hash = generate_password_hash(password)
    conn = get_db_connection()

    try:
        cursor = conn.execute("""
            INSERT INTO customers (
                full_name, email, phone, password_hash
            )
            VALUES (?, ?, ?, ?)
        """, (
            full_name,
            email,
            phone,
            password_hash
        ))

        conn.commit()

        customer_id = cursor.lastrowid

        flask.session.pop("customer_id", None)
        flask.session.pop("customer_name", None)
        flask.session["customer_id"] = customer_id
        flask.session["customer_name"] = full_name

        return flask.redirect(
            flask.url_for("customer_dashboard")
        )

    except sqlite3.IntegrityError:
        return flask.render_template(
            "customer_auth.html",
            error="This email is already registered. Please log in."
        )

    finally:
        conn.close()


# ==========================================
# 20. CUSTOMER LOGIN
# ==========================================

@app.route("/customer/login", methods=["POST"])
def customer_login():

    email = flask.request.form.get(
        "email", ""
    ).strip().lower()

    password = flask.request.form.get("password", "")

    conn = get_db_connection()

    try:
        customer = conn.execute("""
            SELECT *
            FROM customers
            WHERE email = ?
        """, (email,)).fetchone()
    finally:
        conn.close()

    if customer and check_password_hash(
        customer["password_hash"], password
    ):
        flask.session.pop("customer_id", None)
        flask.session.pop("customer_name", None)

        flask.session["customer_id"] = customer["id"]
        flask.session["customer_name"] = customer["full_name"]

        return flask.redirect(
            flask.url_for("customer_dashboard")
        )

    return flask.render_template(
        "customer_auth.html",
        error="Invalid email or password."
    )


# ==========================================
# 21. CUSTOMER LOGOUT
# ==========================================

@app.route("/customer/logout")
def customer_logout():

    flask.session.pop("customer_id", None)
    flask.session.pop("customer_name", None)

    return flask.redirect(
        flask.url_for("customer_auth")
    )


# ==========================================
# 22. CUSTOMER DASHBOARD
# ==========================================

@app.route("/customer/dashboard")
def customer_dashboard():

    customer_id = flask.session.get("customer_id")

    if not customer_id:
        return flask.redirect(
            flask.url_for("customer_auth")
        )

    conn = get_db_connection()

    try:
        requests = conn.execute("""
            SELECT
                r.*,
                t.name AS technician_name,
                t.phone AS technician_phone,
                t.specialty AS technician_specialty,
                t.base_area AS technician_base_area
            FROM assistance_requests r
            LEFT JOIN technicians t ON r.assigned_technician_id = t.id
            WHERE r.customer_id = ?
            ORDER BY r.created_at DESC
        """, (customer_id,)).fetchall()
    finally:
        conn.close()

    return flask.render_template(
        "customer_dashboard.html",
        requests=requests,
        customer_name=flask.session.get("customer_name", "Customer")
    )

# ==========================================
# 22B. TECHNICIAN PORTAL (LOGIN, DASHBOARD, POLLING, RESOLVE)
# ==========================================

@app.route("/technician/login", methods=["GET", "POST"])
def technician_login():

    if flask.session.get("technician_id"):
        return flask.redirect(flask.url_for("technician_dashboard"))

    error = None

    if flask.request.method == "POST":
        email = flask.request.form.get("email", "").strip().lower()
        password = flask.request.form.get("password", "")

        conn = get_db_connection()

        try:
            tech = conn.execute(
                "SELECT * FROM technicians WHERE LOWER(email) = ?",
                (email,)
            ).fetchone()
        finally:
            conn.close()

        if (
            tech
            and tech["password_hash"]
            and check_password_hash(tech["password_hash"], password)
        ):
            flask.session.pop("technician_id", None)
            flask.session.pop("technician_name", None)
            flask.session["technician_id"] = tech["id"]
            flask.session["technician_name"] = tech["name"]
            return flask.redirect(flask.url_for("technician_dashboard"))

        error = "Invalid Gmail or password. Only registered technicians can log in."

    return flask.render_template("technician_login.html", error=error)


@app.route("/technician/logout")
def technician_logout():
    flask.session.pop("technician_id", None)
    flask.session.pop("technician_name", None)
    return flask.redirect(flask.url_for("technician_login"))


@app.route("/technician/dashboard")
def technician_dashboard():
    tech_id = flask.session.get("technician_id")

    if not tech_id:
        return flask.redirect(flask.url_for("technician_login"))

    conn = get_db_connection()

    try:
        technician = conn.execute(
            "SELECT * FROM technicians WHERE id = ?",
            (tech_id,)
        ).fetchone()

        if technician is None:
            flask.session.pop("technician_id", None)
            flask.session.pop("technician_name", None)
            return flask.redirect(flask.url_for("technician_login"))

        active_job = conn.execute("""
            SELECT *
            FROM assistance_requests
            WHERE assigned_technician_id = ?
              AND status = 'Technician Assigned'
            ORDER BY created_at DESC
            LIMIT 1
        """, (tech_id,)).fetchone()

        completed_jobs = conn.execute("""
            SELECT *
            FROM assistance_requests
            WHERE assigned_technician_id = ?
              AND status = 'Resolved'
            ORDER BY created_at DESC
            LIMIT 15
        """, (tech_id,)).fetchall()
    finally:
        conn.close()

    breakdown_location = None
    active_route = None

    if active_job is not None:
        breakdown_location = resolve_breakdown_location(active_job)
        if breakdown_location is not None:
            active_route = compute_single_technician_route(
                technician, breakdown_location
            )

    return flask.render_template(
        "technician_dashboard.html",
        technician=technician,
        active_job=active_job,
        completed_jobs=completed_jobs,
        breakdown_location=breakdown_location,
        active_route=active_route
    )


@app.route("/technician/job/<int:request_id>/resolve", methods=["POST"])
def technician_resolve_job(request_id):
    tech_id = flask.session.get("technician_id")

    if not tech_id:
        return flask.redirect(flask.url_for("technician_login"))

    conn = get_db_connection()

    try:
        cursor = conn.execute("""
            UPDATE assistance_requests
            SET status = 'Resolved'
            WHERE id = ?
              AND assigned_technician_id = ?
              AND status = 'Technician Assigned'
        """, (request_id, tech_id))

        if cursor.rowcount == 0:
            conn.rollback()
            flask.flash(
                "This job is no longer active or is not assigned to your account."
            )
            return flask.redirect(flask.url_for("technician_dashboard"))

        conn.execute("""
            UPDATE technicians
            SET is_available = 1
            WHERE id = ?
        """, (tech_id,))

        conn.commit()
    finally:
        conn.close()

    flask.flash(
        f"Job #{request_id} marked as Resolved! You are now Available for new dispatches."
    )
    return flask.redirect(flask.url_for("technician_dashboard"))


@app.route("/api/technician/active-job", methods=["GET"])
def technician_active_job_api():
    tech_id = flask.session.get("technician_id")

    if not tech_id:
        return flask.jsonify({"error": "Unauthorized"}), 401

    conn = get_db_connection()

    try:
        active_job = conn.execute("""
            SELECT
                id,
                full_name,
                phone,
                vehicle_type,
                vehicle_model,
                registration_number,
                problem_category,
                manual_location,
                dispatch_distance_km,
                dispatch_eta_minutes
            FROM assistance_requests
            WHERE assigned_technician_id = ?
              AND status = 'Technician Assigned'
            ORDER BY created_at DESC
            LIMIT 1
        """, (tech_id,)).fetchone()
    finally:
        conn.close()

    if active_job is None:
        return flask.jsonify({"has_active_job": False, "job": None})

    return flask.jsonify({
        "has_active_job": True,
        "job": dict(active_job)
    })

# ==========================================
# 23. RUN FLASK
# ==========================================

if __name__ == "__main__":

    initialize_database()

    print("\n========== REGISTERED ROUTES ==========")

    for rule in app.url_map.iter_rules():
        print(rule, rule.methods)

    print("=======================================\n")

    app.run(
        debug=True,
        use_reloader=False
    )
