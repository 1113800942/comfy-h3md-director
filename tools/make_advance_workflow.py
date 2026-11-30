"""0.6.7: example_workflows/H3MD Director Advance.json = the simple workflow with the Director node swapped for
H3MD Director Advance (same widgets, same links).  Run from the package folder."""
import json
import sys

SRC, DST = "example_workflows/H3MD Director simple.json", "example_workflows/H3MD Director Advance.json"


def walk(obj, hits):
    if isinstance(obj, dict):
        if obj.get("type") == "H3MDDirectorRefMod":
            obj["type"] = "H3MDDirectorAdvance"
            props = obj.get("properties")
            if isinstance(props, dict) and props.get("Node name for S&R") == "H3MDDirectorRefMod":
                props["Node name for S&R"] = "H3MDDirectorAdvance"
            if obj.get("title", "").startswith("H3MD Director"):
                obj["title"] = "H3MD Director Advance"
            hits.append(obj.get("id"))
        for v in obj.values():
            walk(v, hits)
    elif isinstance(obj, list):
        for v in obj:
            walk(v, hits)


wf = json.load(open(SRC, encoding="utf-8"))
hits = []
walk(wf, hits)
if not hits:
    sys.exit("no H3MDDirectorRefMod node found")
json.dump(wf, open(DST, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("swapped", len(hits), "node(s):", hits, "->", DST)
