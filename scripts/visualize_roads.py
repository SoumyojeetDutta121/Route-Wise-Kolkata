import osmnx as ox
import matplotlib.pyplot as plt

# Load Kolkata road network
G = ox.io.load_graphml("data/roads/kolkata_roads.graphml")

# Display graph information
print("Total Nodes:", len(G.nodes))
print("Total Edges:", len(G.edges))

# Visualize road network
fig, ax = ox.plot_graph(
    G,
    node_size=0,
    edge_linewidth=0.5,
    bgcolor="white",
    show=False,
    close=False
)

ax.set_title("Kolkata Road Network")

# Save visualization
plt.savefig(
    "data/roads/kolkata_roads.png",
    dpi=300,
    bbox_inches="tight"
)

plt.show()