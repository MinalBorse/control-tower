"""
attack_graph.py
===============
WHO CAN REACH WHAT? A graph of users, devices, servers and machine controllers.

WHY a graph?
    Attackers do not stop at the first laptop: they move along the paths the network allows.
    If an account is compromised, the BLAST RADIUS is everything reachable from it.
    networkx finds that for us (descendants) and the shortest path to the "crown jewels".

Edges mean "can log in to / can reach":
    user -> their laptop, laptop -> the servers its department uses,
    admins -> every server, the supplier -> VPN -> engineering workstation -> machine controllers,
    the planning server -> line L3's controller (the plan drives the line).
"""

import networkx as nx

from cyber.data_generator import SUPPLIER_ACCOUNT, USERS, load

DEPARTMENT_SERVERS = {"Planning": ["SRV-PLAN01", "SRV-FILE01"], "Production": ["SRV-PLAN01", "EWS-02"],
                      "Sales": ["SRV-CRM01", "SRV-FILE01"], "Finance": ["SRV-ERP01", "SRV-FILE01"],
                      "HR": ["SRV-FILE01"], "R&D": ["SRV-FILE01"], "IT": []}
ADMINS = ["it.admin1", "it.admin2"]


def build_graph() -> nx.DiGraph:
    graph = nx.DiGraph()
    assets = load("assets").set_index("asset")
    for asset, row in assets.iterrows():
        graph.add_node(asset, kind=row["type"], criticality=int(row["criticality"]), zone=row["zone"])
    for user, (dept, laptop) in USERS.items():
        graph.add_node(user, kind="user", criticality=1, zone="people")
        graph.add_edge(user, laptop)
        for server in DEPARTMENT_SERVERS[dept]:
            graph.add_edge(laptop, server)
    for admin in ADMINS:                                    # admins can reach every server: high blast radius
        for server in [a for a in assets.index if assets.loc[a, "type"] == "server"]:
            graph.add_edge(USERS[admin][1], server)
    graph.add_node(SUPPLIER_ACCOUNT, kind="supplier", criticality=1, zone="external")
    graph.add_edge(SUPPLIER_ACCOUNT, "VPN-GW")
    graph.add_edge("VPN-GW", "EWS-02")
    graph.add_edge("EWS-02", "PLC-M05")
    graph.add_edge("EWS-02", "PLC-L3A")
    graph.add_edge("SRV-PLAN01", "PLC-L3A")
    return graph


def blast_radius(start: str) -> dict:
    """Everything reachable from a compromised account or device, and the critical part of it."""
    graph = build_graph()
    if start not in graph:
        return {"start": start, "reachable": [], "critical": [], "paths": {}}
    reachable = sorted(nx.descendants(graph, start))
    critical = [n for n in reachable if graph.nodes[n].get("criticality", 0) >= 4]
    paths = {n: nx.shortest_path(graph, start, n) for n in critical}      # how the attacker would get there
    return {"start": start, "reachable": reachable, "critical": critical, "paths": paths}


def reach_by_account() -> list[dict]:
    """How many critical assets each account can reach (admins stand out)."""
    graph = build_graph()
    rows = []
    for node, data in graph.nodes(data=True):
        if data.get("kind") in ("user", "supplier"):
            radius = blast_radius(node)
            rows.append({"account": node, "reachable": len(radius["reachable"]), "critical": len(radius["critical"])})
    return sorted(rows, key=lambda r: -r["critical"])
