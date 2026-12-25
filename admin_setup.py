
import os
import sqlite3
from werkzeug.security import generate_password_hash
from getpass import getpass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DATABASE_PATH = os.path.join(
    BASE_DIR,
    "data",
    "roadside_assistance.db"
)


def create_admin():

    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS admin_users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("SELECT COUNT(*) FROM admin_users")

    if cursor.fetchone()[0] > 0:
        print("An admin account already exists.")
        conn.close()
        return

    print("\n===== ROUTEWISE ADMIN SETUP =====\n")

    username = input("Enter admin username: ").strip()

    password = getpass("Enter admin password: ")
    confirm_password = getpass("Confirm admin password: ")

    if not username or len(password) < 8:
        print("Username is required and password must be at least 8 characters.")
        conn.close()
        return

    if password != confirm_password:
        print("Passwords do not match.")
        conn.close()
        return

    password_hash = generate_password_hash(password)

    cursor.execute("""
        INSERT INTO admin_users (username, password_hash)
        VALUES (?, ?)
    """, (username, password_hash))

    conn.commit()
    conn.close()

    print("\nAdmin account created successfully!")


if __name__ == "__main__":
    create_admin()
