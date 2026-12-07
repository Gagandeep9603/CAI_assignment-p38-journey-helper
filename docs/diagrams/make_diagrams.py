"""Generates the architecture diagrams used in the report and README.
Requires: pip install graphviz  +  the Graphviz 'dot' binary.
    python docs/diagrams/make_diagrams.py
"""
from pathlib import Path

import graphviz

OUT = Path(__file__).parent
INK, MUTED, RED, BLUE, TEAL, AMBER = "#1c2430", "#5b6675", "#d7263d", "#1b5faa", "#0f8b8d", "#b7791f"
NODE = dict(shape="box", style="rounded,filled", fillcolor="white", color=INK, fontname="Helvetica",
            fontsize="11", margin="0.15,0.08")


def g(name, **kw):
    d = graphviz.Digraph(name, format="png")
    d.attr(rankdir=kw.pop("rankdir", "LR"), fontname="Helvetica", fontsize="12", bgcolor="white",
           pad="0.3", nodesep="0.35", ranksep="0.45", dpi="170", **kw)
    d.attr("node", **NODE)
    d.attr("edge", fontname="Helvetica", fontsize="9", color=MUTED, fontcolor=MUTED, arrowsize="0.7")
    return d


def overview():
    d = g("architecture_overview", rankdir="TB")
    d.attr(ranksep="0.55", nodesep="0.5")
    d.node("user", "User (CLI or web chat)", shape="oval", fillcolor="#eef2f6")
    d.node("ui", "Interface layer:  cli.py  |  server.py + web/index.html  (POST /api/chat)")
    d.node("orch", "Orchestrator - agent loop run once per turn", penwidth="2")
    with d.subgraph(name="cluster_core") as c:
        c.attr(label="Conversation core (L1-L3)", color=INK, style="rounded", fontcolor=INK)
        c.node("pre", "1. Input preprocessing\n+ validation")
        c.node("nlu", "2. NLU router\nGemini JSON (primary)\nrules (fallback)")
        c.node("pol", "3. Dialogue policy\nslot filling, decisions")
        c.node("resp", "4. Controlled\nresponse templates")
        c.node("val", "5. Output\nvalidator")
    d.node("gem", "Google Gemini API\n(REST, JSON output)", shape="component", color=AMBER, fontcolor=AMBER)
    with d.subgraph(name="cluster_tools") as c:
        c.attr(label="Tools (L4)", color=RED, style="rounded", fontcolor=RED)
        c.node("reg", "Tool registry\nschema + allow-list", color=RED)
        c.node("tools", "resolve_stop | plan_journey\nnext_departures", color=RED)
        c.node("net", "Synthetic network\nnetwork.json + planner", color=RED)
    with d.subgraph(name="cluster_mem") as c:
        c.attr(label="Memory (L5)", color=BLUE, style="rounded", fontcolor=BLUE)
        c.node("mem", "SQLite memory store\nsessions | turns |\nprofiles | trip_history", color=BLUE)
    d.node("logs", "JSON-lines turn log", shape="note", color=MUTED)
    d.edge("user", "ui", "message")
    d.edge("ui", "orch", "user_id, session_id, text")
    d.edge("orch", "ui", "validated reply")
    for n in ("pre", "nlu", "pol", "resp", "val"):
        d.edge("orch", n)
    d.edge("nlu", "gem", "HTTPS", style="dashed")
    d.edge("pol", "reg", "proposed call")
    d.edge("reg", "tools", "validated args")
    d.edge("tools", "net")
    d.edge("orch", "mem", "READ state at start / WRITE at end", color=BLUE, fontcolor=BLUE, dir="both")
    d.edge("pol", "mem", "profile, history", color=BLUE, fontcolor=BLUE, dir="both")
    d.edge("orch", "logs", style="dashed")
    d.render(OUT / "architecture_overview", cleanup=True)


def component_flow():
    d = g("component_flow", rankdir="TB")
    steps = [
        ("s1", "1. Receive message\n(user_id, session_id, text)", None),
        ("s2", "2. READ working memory\nload DialogueState (session) + user profile", BLUE),
        ("s3", "3. Preprocess + validate input\nnormalise, empty / too long / unreadable", None),
        ("s4", "4. Understand (NLU)\nGemini JSON -> schema validation\n(on error: rule-based fallback)", AMBER),
        ("s5", "5. Decide (policy)\nmerge slots into state, resolve references\n(home, 'what about Sunday', option 2)", None),
        ("s6", "6. Missing or ambiguous slot?", None),
        ("s7", "7. Act: validated tool call\nresolve_stop / plan_journey / next_departures", RED),
        ("s8", "8. Validate output\njourney consistency, text checks", None),
        ("s9", "9. WRITE memory\nsave DialogueState, turns, trip history,\nprofile updates", BLUE),
        ("s10", "10. Reply + structured log record", None),
    ]
    for sid, label, color in steps:
        d.node(sid, label, color=color or INK, penwidth="2" if color else "1")
    d.node("ask", "Ask a clarifying question\n(set pending_slot / candidates)", color=MUTED)
    d.node("s6", steps[5][1], shape="diamond", style="filled", fillcolor="white")
    order = ["s1", "s2", "s3", "s4", "s5", "s6"]
    for a, b in zip(order, order[1:]):
        d.edge(a, b)
    d.edge("s3", "s8", "invalid input", style="dashed")
    d.edge("s6", "ask", "yes")
    d.edge("s6", "s7", "no")
    d.edge("s7", "s8")
    d.edge("ask", "s8")
    d.edge("s8", "s9")
    d.edge("s9", "s10")
    d.render(OUT / "component_flow", cleanup=True)


def agent_loop():
    d = g("agent_loop", rankdir="LR")
    d.node("goal", "Goal\na valid journey or\ndeparture answer", shape="oval", fillcolor="#eef2f6")
    d.node("obs", "Observe\nuser turn + state")
    d.node("und", "Understand\nintent + slots")
    d.node("dec", "Decide\nnext best action")
    d.node("act", "Act\ntool call or question")
    d.node("chk", "Check\nresult valid?")
    d.node("res", "Respond\n+ update memory")
    for a, b in [("goal", "obs"), ("obs", "und"), ("und", "dec"), ("dec", "act"), ("act", "chk"), ("chk", "res")]:
        d.edge(a, b)
    d.edge("res", "obs", "next turn", constraint="false")
    d.edge("chk", "dec", "no route / ambiguous:\nclarify or relax", constraint="false", style="dashed")
    d.render(OUT / "agent_loop", cleanup=True)


def memory_model():
    d = g("memory_model", rankdir="LR")
    d.attr("node", shape="record", style="filled", fillcolor="white")
    d.node("ws", "{Working memory (per session)|sessions.state_json\\l- trip slots: origin, destination,\\l  date, time, time_type, preference,\\l  modes, accessible\\l- pending_slot / candidates / label\\l- last_options, last_departures\\l}",
           color=BLUE)
    d.node("hist", "{Conversation history|turns(session_id, role, text)\\l- last N turns sent to Gemini\\l  as context\\l}", color=BLUE)
    d.node("prof", "{Long-term profile (per user)|profiles.places_json\\l  home, work, college: stop id\\lprofiles.prefs_json\\l  accessible, modes, preference\\l}", color=BLUE)
    d.node("trips", "{Episodic memory|trip_history(user_id, origin,\\l  destination, time, preference)\\l- 'repeat my last trip'\\l}", color=BLUE)
    d.node("policy", "Dialogue policy", shape="box", style="rounded,filled")
    for n in ("ws", "hist", "prof", "trips"):
        d.edge("policy", n, dir="both")
    d.render(OUT / "memory_model", cleanup=True)


if __name__ == "__main__":
    overview()
    component_flow()
    agent_loop()
    memory_model()
    print("diagrams written to", OUT)
