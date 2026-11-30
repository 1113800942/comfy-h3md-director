"""0.6.7: example_workflows/H3MD Director Advance.json = the simple workflow with the Director node swapped for
H3MD Director Advance (same widgets, same links) + an H3MD Initial Plan node wired to its plan output.
Run from the package folder:  python tools/make_advance_workflow.py [src.json dst.json]"""
import json
import sys

SRC, DST = "example_workflows/H3MD Director simple.json", "example_workflows/H3MD Director Advance.json"


def advance(wf):
    """Swap every H3MDDirectorRefMod for H3MDDirectorAdvance and add one H3MD Initial Plan next to it (same graph
    level).  Returns the swapped node ids."""
    hits = []

    def level(graph):
        nodes = graph.get("nodes", [])
        for n in nodes:
            if n.get("type") != "H3MDDirectorRefMod":
                continue
            n["type"] = "H3MDDirectorAdvance"
            props = n.get("properties")
            if isinstance(props, dict) and props.get("Node name for S&R") == "H3MDDirectorRefMod":
                props["Node name for S&R"] = "H3MDDirectorAdvance"
            n["title"] = "H3MD Director Advance"
            hits.append(n["id"])
            if any(m.get("type") == "H3MDInitialPlan" for m in nodes):
                continue
            nid = max(int(m["id"]) for m in nodes) + 1
            links = graph.setdefault("links", [])
            lid = max([int(l[0] if isinstance(l, list) else l["id"]) for l in links] + [int(graph.get("last_link_id") or 0)]) + 1
            out0 = n["outputs"][0]
            out0.setdefault("links", [])
            out0["links"] = (out0["links"] or []) + [lid]
            x, y = n["pos"][0], n["pos"][1]
            nodes.append({"id": nid, "type": "H3MDInitialPlan", "pos": [x - 440, y + 700], "size": [420, 230],
                          "flags": {}, "order": len(nodes), "mode": 0,
                          "inputs": [{"name": "plan", "type": out0.get("type", "H3MD_PLAN"), "link": lid}],
                          "outputs": [], "properties": {"Node name for S&R": "H3MDInitialPlan"},
                          "widgets_values": ["H3MD"], "title": "H3MD Initial Plan"})
            if links and isinstance(links[0], dict):
                links.append({"id": lid, "origin_id": n["id"], "origin_slot": 0, "target_id": nid, "target_slot": 0,
                              "type": out0.get("type", "H3MD_PLAN")})
            else:
                links.append([lid, n["id"], 0, nid, 0, out0.get("type", "H3MD_PLAN")])
            if "last_link_id" in graph:
                graph["last_link_id"] = max(int(graph["last_link_id"]), lid)
            if "last_node_id" in graph:
                graph["last_node_id"] = max(int(graph["last_node_id"]), nid)
            if isinstance(graph.get("state"), dict):
                st = graph["state"]
                st["lastLinkId"] = max(int(st.get("lastLinkId") or 0), lid)
                st["lastNodeId"] = max(int(st.get("lastNodeId") or 0), nid)

    level(wf)
    for sg in (wf.get("definitions") or {}).get("subgraphs", []):
        level(sg)
    return hits


if __name__ == "__main__":
    src, dst = (sys.argv[1], sys.argv[2]) if len(sys.argv) > 2 else (SRC, DST)
    wf = json.load(open(src, encoding="utf-8"))
    hits = advance(wf)
    if not hits:
        sys.exit("no H3MDDirectorRefMod node found")
    json.dump(wf, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("swapped", hits, "->", dst)
