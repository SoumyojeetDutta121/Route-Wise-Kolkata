
import osmnx as ox
import os

# Create data directory
DATA_DIR = "data/roads"
os.makedirs(DATA_DIR, exist_ok=True)

# Enable cache
ox.settings.use_cache = True
ox.settings.log_console = True

print("Starting Kolkata road network download...")

# Download Kolkata driving road network
G = ox.graph.graph_from_place(
    "Kolkata, West Bengal, India",
    network_type="drive",
    simplify=True,
    retain_all=True
)

print("\nDownload successful!")

# Save graph
file_path = os.path.join(
    DATA_DIR,
    "kolkata_roads.graphml"
)

ox.io.save_graphml(G, filepath=file_path)

print("\nRoad network saved!")

print("Total Nodes:", len(G.nodes))
print("Total Edges:", len(G.edges))

print("\nFile location:", file_path)
