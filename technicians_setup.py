import os
import sqlite3
import time
import osmnx as ox
from werkzeug.security import generate_password_hash


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_PATH = os.path.join(BASE_DIR, "data", "roadside_assistance.db")


TECHNICIANS = [
    (1, "Soumen Dutta", "9000000001", "Engine", "Salt Lake", "soumen.dutta@gmail.com", "Tech@1001"),
    (2, "Anish Das", "9000000002", "Tyre", "Howrah", "anish.das@gmail.com", "Tech@1002"),
    (3, "Soumik Ghosh", "9000000003", "Battery", "Park Street", "soumik.ghosh@gmail.com", "Tech@1003"),
    (4, "Parthib Das", "9000000004", "Electrical", "Behala", "parthib.das@gmail.com", "Tech@1004"),
    (5, "Arjun Singh", "9000000005", "Fuel", "New Town", "arjun.singh@gmail.com", "Tech@1005"),
    (6, "Anish Dutta", "9000000006", "General", "Shyambazar", "anish.dutta@gmail.com", "Tech@1006"),
    (7, "Anish Neogi", "9000000007", "Engine", "Garia", "anish.neogi@gmail.com", "Tech@1007"),
    (8, "Debjit Dey", "9000000008", "Tyre", "Tollygunge", "debjit.dey@gmail.com", "Tech@1008"),
    (9, "Prakash Verma", "9000000009", "Battery", "Dum Dum", "prakash.verma@gmail.com", "Tech@1009"),
    (10, "Rakesh Sanai", "9000000010", "General", "Esplanade", "rakesh.sanai@gmail.com", "Tech@1010"),
]


def geocode_base_area(area_name):
    queries = [
        f"{area_name}, Kolkata, West Bengal, India",
        f"{area_name}, West Bengal, India",
    ]

    for query in queries:
        try:
            lat, lon = ox.geocode(query)
            # Matches Greater Kolkata service area in app.py
            if 22.20 <= lat <= 22.90 and 88.05 <= lon <= 88.70:
                return round(float(lat), 6), round(float(lon), 6)
        except Exception:
            continue

    raise RuntimeError(f"Could not geocode base area: {area_name}")


def setup_technicians():
    os.makedirs(os.path.dirname(DATABASE_PATH), exist_ok=True)
    conn = sqlite3.connect(DATABASE_PATH)

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS technicians (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                specialty TEXT NOT NULL,
                base_area TEXT NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                is_available INTEGER NOT NULL DEFAULT 1,
                email TEXT,
                password_hash TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Safely migrate existing technicians table
        tech_columns = [
            col[1] for col in conn.execute("PRAGMA table_info(technicians)").fetchall()
        ]

        if "email" not in tech_columns:
            conn.execute("ALTER TABLE technicians ADD COLUMN email TEXT")

        if "password_hash" not in tech_columns:
            conn.execute("ALTER TABLE technicians ADD COLUMN password_hash TEXT")

        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_technicians_email
            ON technicians(email)
        """)

        print("Geocoding technician base areas and saving credentials...\n")

        for tech_id, name, phone, specialty, base_area, email, raw_password in TECHNICIANS:
            lat, lon = geocode_base_area(base_area)
            normalized_email = email.strip().lower()
            password_hash = generate_password_hash(raw_password)

            conn.execute("""
                INSERT INTO technicians (
                    id, name, phone, specialty, base_area,
                    latitude, longitude, is_available, email, password_hash
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    phone = excluded.phone,
                    specialty = excluded.specialty,
                    base_area = excluded.base_area,
                    latitude = excluded.latitude,
                    longitude = excluded.longitude,
                    email = excluded.email,
                    password_hash = COALESCE(
                        NULLIF(technicians.password_hash, ''),
                        excluded.password_hash
                    )
            """, (
                tech_id, name, phone, specialty, base_area,
                lat, lon, normalized_email, password_hash
            ))

            print(
                f"Saved #{tech_id:02d} | {name} ({specialty}) | "
                f"{base_area} -> ({lat}, {lon}) | {normalized_email}"
            )

            # Respect Nominatim rate limit
            time.sleep(1.1)

        conn.commit()
        print(f"\nAll {len(TECHNICIANS)} technicians saved successfully!")

    finally:
        conn.close()


if __name__ == "__main__":
    setup_technicians()
