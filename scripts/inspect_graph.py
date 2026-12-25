
import osmnx as ox

G = ox.io.load_graphml(
    "data/roads/kolkata_roads.graphml"
)

print("Total nodes:", len(G.nodes))
print("Total edges:", len(G.edges))

# Display first 5 nodes
print("\nFIRST 5 NODES")

for node, data in list(G.nodes(data=True))[:5]:
    print(node, data)

# Display first 5 edges
print("\nFIRST 5 EDGES")

for u, v, key, data in list(G.edges(keys=True, data=True))[:5]:
    print("From:", u)
    print("To:", v)
    print("Distance:", data["length"], "metres")
