
import os
import sys
import osmnx as ox
import matplotlib.pyplot as plt

from shapely.geometry import Point

sys.path.append(".")

from algorithms.astar import astar


# ==========================================
# 1. LOAD KOLKATA ROAD NETWORK
# ==========================================

GRAPH_PATH = "data/roads/kolkata_roads.graphml"

if not os.path.exists(GRAPH_PATH):
    print("Kolkata road network file not found!")
    sys.exit()

G = ox.io.load_graphml(GRAPH_PATH)

print("Kolkata road network loaded successfully!")
print("Total road nodes:", len(G.nodes))
print("Total road edges:", len(G.edges))


# ==========================================
# 2. LOAD KOLKATA BOUNDARY
# ==========================================

print("\nLoading Kolkata boundary...")

kolkata_boundary = ox.geocode_to_gdf(
    "Kolkata, West Bengal, India"
).geometry.iloc[0]


# ==========================================
# 3. LOCATION SEARCH FUNCTION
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

                print("\nLocation found:", location)
                print("Latitude:", lat)
                print("Longitude:", lon)

                return lat, lon

        except Exception:
            continue

    print("\nLocation not found inside Kolkata:", location)

    return None


# ==========================================
# 4. USER INPUT
# ==========================================

print("\n================================")
print("       ROUTEWISE INDIA")
print("   Shortest Road Path Finder")
print("================================\n")

source = input("Enter source location: ").strip()
destination = input("Enter destination location: ").strip()


if not source or not destination:
    print("Please enter both locations.")
    sys.exit()


# ==========================================
# 5. GET LOCATION COORDINATES
# ==========================================

source_coords = get_coordinates(source)
dest_coords = get_coordinates(destination)


if source_coords is None or dest_coords is None:

    print("\nPlease enter valid locations within Kolkata.")
    sys.exit()


source_lat, source_lon = source_coords
dest_lat, dest_lon = dest_coords


# ==========================================
# 6. FIND NEAREST ROAD NODES
# ==========================================

start = ox.distance.nearest_nodes(
    G,
    X=source_lon,
    Y=source_lat
)

goal = ox.distance.nearest_nodes(
    G,
    X=dest_lon,
    Y=dest_lat
)

print("\nSource road node:", start)
print("Destination road node:", goal)


# ==========================================
# 7. RUN CUSTOM A* ALGORITHM
# ==========================================

print("\nCalculating shortest route...")

path, distance = astar(G, start, goal)


if not path:

    print("\nNo route found!")
    sys.exit()


# ==========================================
# 8. DISPLAY ROUTE INFORMATION
# ==========================================

print("\n================================")
print("          ROUTE FOUND!")
print("================================")

print("Total nodes:", len(path))

print(
    "Total distance:",
    round(distance / 1000, 2),
    "km"
)


# ==========================================
# 9. VISUALIZE ROUTE
# ==========================================

fig, ax = ox.plot_graph_route(
    G,
    path,
    route_color="#2563EB",
    route_linewidth=4,
    route_alpha=0.9,
    orig_dest_size=120,
    node_size=0,
    edge_color="#D1D5DB",
    edge_linewidth=0.7,
    bgcolor="#F8FAFC",
    show=False,
    close=False
)


# Get coordinates of all route nodes

route_x = [
    G.nodes[node]["x"] for node in path
]

route_y = [
    G.nodes[node]["y"] for node in path
]


# ==========================================
# 10. MARK INTERMEDIATE NODES
# ==========================================

ax.scatter(
    route_x[1:-1],
    route_y[1:-1],
    s=22,
    color="#F59E0B",
    edgecolors="white",
    linewidths=0.8,
    zorder=5,
    label="Intermediate Nodes"
)


# ==========================================
# 11. MARK SOURCE
# ==========================================

ax.scatter(
    route_x[0],
    route_y[0],
    s=110,
    color="#16A34A",
    edgecolors="white",
    linewidths=1.5,
    zorder=6,
    label="Source"
)


# ==========================================
# 12. MARK DESTINATION
# ==========================================

ax.scatter(
    route_x[-1],
    route_y[-1],
    s=110,
    color="#DC2626",
    edgecolors="white",
    linewidths=1.5,
    zorder=6,
    label="Destination"
)


# ==========================================
# 13. FINAL MAP SETTINGS
# ==========================================

ax.legend(loc="upper right")

ax.set_title(
    "RouteWise India - Kolkata Shortest Path",
    fontsize=15,
    fontweight="bold",
    pad=15
)

plt.tight_layout()


# ==========================================
# 14. DISPLAY MAP
# ==========================================

plt.show()
