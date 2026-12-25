import sqlite3

conn = sqlite3.connect("data/roadside_assistance.db")

cursor = conn.cursor()

cursor.execute("SELECT * FROM assistance_requests")
print("\tUSERS REQUESTESD FOR ASSISTANCE \t")
print("\n\n\n")
for row in cursor.fetchall():
    print(row)

cursor.execute("SELECT * FROM technicians")
print("\tTECHNICIANS DETAILS\t")
print("\n\n\n")
for row in cursor.fetchall():
    print(row)



cursor.execute("SELECT * FROM customers")
print("\tCUSTOMER DETAILS\t")
print("\n\n\n")
for row in cursor.fetchall():
    print(row)
conn.close()