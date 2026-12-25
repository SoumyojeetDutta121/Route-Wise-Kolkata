import math
import heapq
from itertools import count


# Haversine distance in metres
def haversine(lat1, lon1, lat2, lon2):

    R = 6371000

    lat1 = math.radians(lat1)
    lon1 = math.radians(lon1)

    lat2 = math.radians(lat2)
    lon2 = math.radians(lon2)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(dlon / 2) ** 2
    )

    return 2 * R * math.asin(math.sqrt(a))


# Heuristic: seconds for "fastest", metres for "shortest"
def heuristic(G, node, goal, mode, max_speed_mps):

    n1 = G.nodes[node]
    n2 = G.nodes[goal]

    straight_distance = haversine(
        n1["y"], n1["x"],
        n2["y"], n2["x"]
    )

    if mode == "shortest":
        return straight_distance

    return straight_distance / max_speed_mps


# Extract a clean road name from an OSMnx edge
def extract_road_name(edge_data):
    name = edge_data.get("name")

    if isinstance(name, list):
        for item in name:
            if isinstance(item, str) and item.strip():
                return item.strip()
        return None

    if isinstance(name, str) and name.strip():
        return name.strip()

    return None


# Custom A* algorithm for fastest or shortest estimated route
def astar(G, start, goal, mode="fastest"):

    if mode not in ("fastest", "shortest"):
        mode = "fastest"

    # Find maximum estimated speed in the graph (used for fastest heuristic)
    max_speed_kph = max(
        float(data["speed_kph"])
        for u, v, key, data in G.edges(keys=True, data=True)
        if float(data["speed_kph"]) > 0
    )

    max_speed_mps = max_speed_kph * 1000 / 3600

    open_list = []
    counter = count()

    heapq.heappush(
        open_list,
        (0, next(counter), 0, start)
    )

    g_score = {start: 0}

    parent = {}
    parent_edge_length = {}
    parent_edge_time = {}
    parent_edge_name = {}

    while open_list:

        f, _, current_g, current = heapq.heappop(
            open_list
        )

        # Ignore outdated queue entries
        if current_g != g_score.get(current):
            continue

        # Destination reached
        if current == goal:

            path = [goal]
            total_distance = 0.0
            total_time = 0.0
            raw_roads = []

            while path[-1] != start:

                node = path[-1]

                total_distance += parent_edge_length[node]
                total_time += parent_edge_time[node]

                road_name = parent_edge_name.get(node)
                if road_name:
                    raw_roads.append(road_name)

                path.append(parent[node])

            path.reverse()
            raw_roads.reverse()

            # Keep unique road names in travel order (up to 5 key roads)
            via_roads = []
            seen = set()
            for road in raw_roads:
                if road not in seen:
                    seen.add(road)
                    via_roads.append(road)
                if len(via_roads) == 5:
                    break

            return path, total_time, total_distance, via_roads

        # Explore neighbouring road nodes
        for neighbor in G.neighbors(current):

            edge_data = G.get_edge_data(
                current, neighbor
            )

            # Pick the best parallel edge based on the selected mode
            if mode == "shortest":
                best_edge = min(
                    edge_data.values(),
                    key=lambda data: float(data["length"])
                )
            else:
                best_edge = min(
                    edge_data.values(),
                    key=lambda data: float(data["travel_time"])
                )

            travel_time = float(best_edge["travel_time"])
            distance = float(best_edge["length"])

            step_cost = distance if mode == "shortest" else travel_time
            tentative_g = current_g + step_cost

            if tentative_g < g_score.get(
                neighbor, float("inf")
            ):

                parent[neighbor] = current
                parent_edge_length[neighbor] = distance
                parent_edge_time[neighbor] = travel_time
                parent_edge_name[neighbor] = extract_road_name(best_edge)

                g_score[neighbor] = tentative_g

                h = heuristic(
                    G, neighbor, goal, mode, max_speed_mps
                )

                f_score = tentative_g + h

                heapq.heappush(
                    open_list,
                    (
                        f_score,
                        next(counter),
                        tentative_g,
                        neighbor
                    )
                )

    return None, float("inf"), float("inf"), []
