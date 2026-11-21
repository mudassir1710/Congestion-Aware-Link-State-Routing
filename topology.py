import networkx as nx
import matplotlib.pyplot as plt


def build_topology():
    """Return a 10-router network.
    Each link has a capacity (Mbps) and a propagation delay (ms)."""
    G = nx.Graph()
    # (router1, router2, capacity in Mbps, delay in ms)
    links = [
        (0, 1, 100, 2), (0, 2, 100, 3), (1, 3, 100, 2), (2, 3, 100, 2),
        (1, 4, 50, 4), (2, 5, 50, 4), (3, 6, 100, 3), (4, 6, 50, 2),
        (5, 6, 50, 2), (4, 7, 100, 3), (5, 8, 100, 3), (6, 9, 100, 2),
        (7, 9, 50, 3), (8, 9, 50, 3), (7, 8, 50, 2),
    ]
    for u, v, cap, delay in links:
        G.add_edge(u, v, capacity=cap, delay=delay)
    return G


if __name__ == "__main__":
    G = build_topology()
    print("Routers:", G.number_of_nodes(), " Links:", G.number_of_edges())

    path = nx.dijkstra_path(G, 0, 9, weight="delay")
    cost = nx.dijkstra_path_length(G, 0, 9, weight="delay")
    print("Cheapest path 0 -> 9:", path, "delay:", cost, "ms")

    pos = nx.spring_layout(G, seed=3)
    labels = {(u, v): f"{d['capacity']}M/{d['delay']}ms"
              for u, v, d in G.edges(data=True)}
    nx.draw(G, pos, with_labels=True, node_color="lightblue")
    nx.draw_networkx_edge_labels(G, pos, edge_labels=labels, font_size=7)
    plt.show()