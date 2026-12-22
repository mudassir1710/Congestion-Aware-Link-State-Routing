import networkx as nx
import matplotlib.pyplot as plt

#Small network: letters are routers, "delay" is the link cost
G = nx.Graph()
G.add_edge("A", "B", delay=2)
G.add_edge("B", "C", delay=3)
G.add_edge("A", "D", delay=3)
G.add_edge("D", "C", delay=3)
G.add_edge("B", "E", delay=1)
G.add_edge("E", "C", delay=1)

# Dijkstra finds the cheapest path from A to C
path = nx.dijkstra_path(G, "A", "C", weight="delay")
cost = nx.dijkstra_path_length(G, "A", "C", weight="delay")
print("Cheapest path:", path, "cost:", cost)

# Draw the network
pos = nx.spring_layout(G, seed=1)
nx.draw(G, pos, with_labels=True, node_color="lightblue")
nx.draw_networkx_edge_labels(G, pos, edge_labels=nx.get_edge_attributes(G, "delay"))
plt.show()