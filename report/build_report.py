"""Builds the Phase I technical report PDF.

    python report/build_report.py

Inputs: team.json, evidence/use_cases.json, evidence/test_results.json, docs/diagrams/*.png,
docs/ui_screenshot.png and selected source code. Re-run after scripts/run_evidence.py so
the report always shows the latest real executions.
"""
from __future__ import annotations

import inspect
import json
import sys
import textwrap
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, Preformatted, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from transit_helper.dialogue.orchestrator import Orchestrator  # noqa: E402
from transit_helper.dialogue.policy import DialoguePolicy  # noqa: E402
from transit_helper.memory.store import MemoryStore  # noqa: E402
from transit_helper.nlu.router import NLURouter  # noqa: E402
from transit_helper.transit.planner import JourneyPlanner  # noqa: E402
from transit_helper.transit.tools import ToolRegistry  # noqa: E402

TEAM = json.loads((ROOT / "team.json").read_text())
UC = json.loads((ROOT / "evidence" / "use_cases.json").read_text())
TR = json.loads((ROOT / "evidence" / "test_results.json").read_text())
_GID = "ID" if TEAM["group_id"].startswith("[") else TEAM["group_id"].replace(" ", "_")
OUT = ROOT / "report" / f"Group_{_GID}_A1_PhaseI_Report.pdf"

INK = colors.HexColor("#1c2430")
MUTED = colors.HexColor("#5b6675")
BLUE = colors.HexColor("#1b5faa")
RED = colors.HexColor("#d7263d")
LIGHT = colors.HexColor("#eef2f6")
RULE = colors.HexColor("#cfd8e2")

ss = getSampleStyleSheet()
S = {
    "title": ParagraphStyle("t", parent=ss["Title"], fontName="Helvetica-Bold", fontSize=22, leading=27,
                            textColor=INK, spaceAfter=6),
    "subtitle": ParagraphStyle("st", parent=ss["Normal"], fontSize=13, leading=17, textColor=MUTED,
                               alignment=TA_CENTER, spaceAfter=4),
    "h1": ParagraphStyle("h1", parent=ss["Heading1"], fontName="Helvetica-Bold", fontSize=16, leading=20,
                         textColor=INK, spaceBefore=4, spaceAfter=8),
    "h2": ParagraphStyle("h2", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=12.5, leading=16,
                         textColor=BLUE, spaceBefore=10, spaceAfter=5),
    "body": ParagraphStyle("b", parent=ss["Normal"], fontName="Helvetica", fontSize=10, leading=14.2,
                           textColor=INK, spaceAfter=6),
    "small": ParagraphStyle("s", parent=ss["Normal"], fontName="Helvetica", fontSize=8.4, leading=10.8,
                            textColor=INK),
    "smallb": ParagraphStyle("sb", parent=ss["Normal"], fontName="Helvetica-Bold", fontSize=8.4, leading=10.8,
                             textColor=INK),
    "caption": ParagraphStyle("c", parent=ss["Normal"], fontName="Helvetica-Oblique", fontSize=8.5,
                              leading=11, textColor=MUTED, alignment=TA_CENTER, spaceAfter=10),
    "bullet": ParagraphStyle("bl", parent=ss["Normal"], fontName="Helvetica", fontSize=10, leading=14,
                             textColor=INK, leftIndent=12, bulletIndent=2, spaceAfter=2),
    "code": ParagraphStyle("code", fontName="Courier", fontSize=7.6, leading=9.4, textColor=INK),
    "note": ParagraphStyle("n", parent=ss["Normal"], fontName="Helvetica", fontSize=9.2, leading=12.5,
                           textColor=INK, backColor=LIGHT, borderPadding=6, spaceBefore=4, spaceAfter=10),
}
W = A4[0] - 36 * mm


def P(text, style="body"):
    return Paragraph(text, S[style])


def bullets(items):
    return [Paragraph(i, S["bullet"], bulletText="-") for i in items]


def table(rows, widths, header=True, style="small", zebra=True):
    data = []
    for r_i, row in enumerate(rows):
        st = "smallb" if (header and r_i == 0) else style
        data.append([c if not isinstance(c, str) else Paragraph(c, S[st]) for c in row])
    t = Table(data, colWidths=[w * W for w in widths], repeatRows=1 if header else 0)
    cmds = [("GRID", (0, 0), (-1, -1), 0.4, RULE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if header:
        cmds.append(("BACKGROUND", (0, 0), (-1, 0), LIGHT))
    if zebra:
        for i in range(2 if header else 1, len(data), 2):
            cmds.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#f8fafc")))
    t.setStyle(TableStyle(cmds))
    return t


def image(path, width_frac=1.0, caption=None):
    from reportlab.lib.utils import ImageReader
    iw, ih = ImageReader(str(path)).getSize()
    w = W * width_frac
    h = w * ih / iw
    max_h = 205 * mm
    if h > max_h:
        w, h = w * max_h / h, max_h
    out = [Image(str(path), width=w, height=h)]
    if caption:
        out.append(P(caption, "caption"))
    return KeepTogether(out)


def code(src: str, max_lines=60):
    lines = textwrap.dedent(src).rstrip().splitlines()
    if len(lines) > max_lines:
        lines = lines[:max_lines] + ["    ...  (truncated - see repository)"]
    wrapped = []
    for ln in lines:
        while len(ln) > 108:
            wrapped.append(ln[:108])
            ln = "        " + ln[108:]
        wrapped.append(ln)
    t = Table([[Preformatted("\n".join(wrapped), S["code"])]], colWidths=[W])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f4f6f8")),
                           ("BOX", (0, 0), (-1, -1), 0.4, RULE), ("LEFTPADDING", (0, 0), (-1, -1), 6),
                           ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    return t


def src_of(obj, max_lines=60):
    return code(inspect.getsource(obj), max_lines)


def e(text):
    return escape(str(text))


def mono(text):
    return "<font face='Courier' size='7.8'>" + e(text).replace("\n", "<br/>") + "</font>"


# ------------------------------------------------------------------ page decoration
def on_page(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 10 * mm, f"Conversational AI (S1-26_AIMLCZG521) - Assignment 1 Phase I - "
                                        f"P38 Public Transport Journey Helper - {TEAM['group_id']}")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
    canvas.setStrokeColor(RED)
    canvas.setLineWidth(2)
    canvas.line(18 * mm, A4[1] - 12 * mm, 40 * mm, A4[1] - 12 * mm)
    canvas.setStrokeColor(BLUE)
    canvas.line(40 * mm, A4[1] - 12 * mm, 62 * mm, A4[1] - 12 * mm)
    canvas.restoreState()


def on_first(canvas, doc):
    pass


# ------------------------------------------------------------------ content
def cover(story):
    story += [Spacer(1, 30 * mm),
              P("BITS Pilani WILP - Conversational AI (S1-26_AIMLCZG521)", "subtitle"),
              P("Assignment 1 - Phase I: Conversational AI System Design and Core Implementation", "subtitle"),
              Spacer(1, 10 * mm),
              P("Public Transport Journey Helper", "title"),
              P("Project P38 - a multi-turn assistant with validated tools (L4) and conversation memory (L5)",
                "subtitle"),
              Spacer(1, 14 * mm)]
    rows = [["Group ID", e(TEAM["group_id"])], ["Coordinator", e(TEAM["coordinator"])]]
    story.append(table(rows, [0.3, 0.7], header=False, style="body", zebra=False))
    story.append(Spacer(1, 6 * mm))
    rows = [["#", "Name", "BITS registration number"]]
    rows += [[str(i), e(m["name"]), e(m["bits_id"])] for i, m in enumerate(TEAM["members"], 1)]
    story.append(table(rows, [0.08, 0.52, 0.40], style="body"))
    story.append(Spacer(1, 6 * mm))
    story.append(table([["GitHub repository", e(TEAM["github_url"])], ["Microsoft Stream video", e(TEAM["stream_url"])]],
                       [0.3, 0.7], header=False, style="body", zebra=False))
    story.append(PageBreak())


def section_abstract(story):
    story.append(P("2. Abstract and objective", "h1"))
    story.append(P(
        "Planning a bus or metro trip usually means switching between route maps, timetables and fare tables, "
        "and starting again whenever the departure time or day changes. This project builds a conversational "
        "journey helper for a synthetic city network (Sahyadri City: 16 stops, 2 metro lines and 3 bus routes). "
        "The user can state a trip in pieces across several turns, ask follow-up questions such as "
        "<i>\"what about Sunday?\"</i> or <i>\"after that?\"</i>, and save places and preferences that are reused "
        "in later conversations."))
    story.append(P(
        "The system is a Python application with a command-line and a web interface. Every turn runs one agent "
        "loop: input validation, language understanding with Google Gemini (with a deterministic rule-based "
        "fallback), a goal-directed dialogue policy, calls to a validated tool registry (L4), controlled "
        "template responses, output validation, and updates to a three-part SQLite memory (L5). The LLM is used "
        "only to understand the user; every departure time, line and fare in an answer comes from a tool "
        "result, which keeps answers grounded and testable."))
    story.append(P("<b>Objective.</b> Deliver a working, reproducible Phase I application that (a) completes journey "
                   "and departure tasks in multi-turn dialogue, (b) demonstrates tool calling with argument "
                   "validation and failure handling, and (c) demonstrates memory beyond the latest message, both "
                   "within a session and across sessions."))


def section_problem(story):
    story.append(P("3. Problem statement, scope, lesson mapping, requirements and use cases", "h1"))
    story.append(P("3.1 Project allotment", "h2"))
    ids = [m["bits_id"] for m in TEAM["members"]]
    digits = [int(i[-4:]) for i in ids]
    total = sum(digits)
    story.append(P(f"Last four digits of the members' BITS IDs: {', '.join(map(str, digits))}. "
                   f"Sum = {total}; {total} mod 50 = {total % 50}; P = {total % 50} + 1 = <b>P{total % 50 + 1:02d}</b> "
                   "- <i>Public Transport Journey Helper</i>: capture source, destination and timing preferences; "
                   "call mock route/schedule functions and preserve trip context (L4, L5)."))
    story.append(P("3.2 Problem statement", "h2"))
    rows = [["Aspect", "Definition"],
            ["(a) Domain and problem", "Urban public transport. Travellers need a feasible journey (which line, where to "
             "change, when to leave) for a given time and day, and they usually refine the request several times. "
             "Static timetables do not handle follow-ups or remember the traveller's needs."],
            ["(b) Intended users", "Commuters, students and visitors using the city's metro and buses, including people "
             "who need step-free routes."],
            ["(c) Why conversation helps", "The trip is naturally specified in fragments (\"to the hospital\" ... \"from the "
             "airport\" ... \"actually on Sunday\"). Dialogue lets the system ask only for what is missing, resolve "
             "references to earlier turns and saved places, and explain options in plain language."],
            ["(d) In scope", "Journey planning between known stops (depart-after or arrive-by, any day of the week); "
             "ranking by fastest, fewest changes or cheapest; metro-only, bus-only and step-free constraints; next "
             "departures at a stop with follow-ups and line filters; option details; saved places (home, work, "
             "college); standing preferences; trip history; recall and forget."],
            ["(d) Out of scope", "Live vehicle positions, delays and disruptions; ticket booking and payment; journeys "
             "crossing midnight; walking between different stops; other cities; general chit-chat; real personal data."],
            ["(e) Success criteria", "See 3.6. In short: all use cases execute, at least 90% of the documented tests pass, "
             "every answer passes output validation, follow-ups reuse context correctly, and failures are handled "
             "with a helpful message rather than a crash."]]
    story.append(table(rows, [0.22, 0.78]))
    story.append(P("3.3 Mapping to course lessons L1-L8", "h2"))
    rows = [["Lesson area", "Used in Phase I", "Where"],
            ["L1-L3 agent / conversation workflow, controlled outputs, architecture", "Yes (mandatory)",
             "Per-turn agent loop, slot-filling policy, intent handlers, template responses, input and output "
             "validation, layered architecture (Sections 4-5)"],
            ["L4 tools / function calling", "<b>Yes - selected capability 1</b>",
             "Tool registry with schemas and allow-list; resolve_stop, plan_journey, next_departures; structured "
             "errors; LLM output can only propose arguments that are re-validated"],
            ["L5 memory", "<b>Yes - selected capability 2</b>",
             "Working memory (session state), conversation history window, long-term profile, episodic trip "
             "history, all persisted in SQLite"],
            ["L6 semantic retrieval", "No", "Stop matching uses exact and fuzzy string matching, not embeddings"],
            ["L7-L8 grounded RAG", "No", "Answers are grounded in tool results; no document retrieval in Phase I"],
            ["L9-L16 advanced topics", "Not implemented", "One Phase II plan only (3.8)"]]
    story.append(table(rows, [0.32, 0.2, 0.48]))
    story.append(P("<b>Why L4 and L5 fit this domain.</b> Journey facts change with time, day and constraints, so "
                   "they must be computed by a deterministic timetable function rather than generated by a language "
                   "model: this is exactly what tool calling is for. Travel requests are also incremental and "
                   "personal: a trip is built across turns, refined with short follow-ups, and repeated from the "
                   "same home or work stop with the same accessibility needs. That requires working memory within "
                   "a session and long-term memory across sessions."))

    story.append(P("3.4 Functional requirements", "h2"))
    frs = [
        "FR1 Accept free-text messages via CLI or web; reject empty, unreadable or over-long input (over 500 characters) with guidance.",
        "FR2 Extract intent and slots (origin, destination, time, depart/arrive, date, preference, modes, step-free, line, option).",
        "FR3 Ask for missing origin or destination and accept the answer in the next turn; clarify ambiguous or unknown stops.",
        "FR4 Plan journeys with up to two changes via a validated tool; support depart-after and arrive-by.",
        "FR5 Re-plan when the user changes time, day, preference, mode or a stop, without repeating the other details.",
        "FR6 List next departures at a stop, continue the list (\"after that?\") and filter by line or mode.",
        "FR7 Save, recall and forget home/work/college stops and standing preferences per user; reuse them in new sessions.",
        "FR8 Keep a trip history and support \"repeat my last trip\".",
        "FR9 Decline out-of-scope requests; never crash on tool or LLM failure (fall back to rules).",
        "FR10 Log every turn (NLU result, tool calls, memory events, state) for evidence and debugging.",
    ]
    story += bullets(frs)
    story.append(P("<b>Constraints.</b> Python 3.10+, standard library only at runtime; Gemini optional (free-tier "
                   "key); synthetic data only; responses must be reproducible with a fixed clock. "
                   "<b>Exclusions.</b> No real operator data, no personal data, no external actions."))
    story.append(P("3.5 Use cases", "h2"))
    rows = [["ID", "Task goal", "User input and prior context", "Expected system operation", "Expected response",
             "Success condition", "Lessons"],
            ["UC1", "Plan a trip given in pieces", "\"I need to get to City Hospital\" then \"Airport\"; no prior context",
             "NLU finds destination only; policy asks for origin (pending_slot=origin); next turn fills it; "
             "resolve_stop x2, plan_journey", "Question for origin, then ranked journey options",
             "pending_slot set in turn 1; plan_journey(AIR, HOS) in turn 2", "L1-L3, L4, L5"],
            ["UC2", "Change the plan", "After UC1-style answer: \"what about if I leave at 6 pm?\", \"and on Sunday?\", "
             "\"fewest changes please\", \"option 1\"",
             "modify_trip merges new fields into stored trip slots; plan_journey re-called each time; option details "
             "read from last_options", "Updated options for 18:00, then Sunday, re-ranked; step-by-step option",
             "Same AIR/HOS kept; time 18:00, date 2026-12-13, preference fewest_transfers", "L5, L4"],
            ["UC3", "Check next departures", "\"When is the next metro from Central Station?\", \"after that?\", "
             "\"only blue line\"", "next_departures tool; follow-up uses last_departures (stop, last time); "
             "line filter refines the same stop", "Three departures each time, later ones, then Blue Line only",
             "Second list starts after the first; third list only BLUE", "L4, L5"],
            ["UC4", "Remember the user", "Session A: \"save Green Park as my home\", \"I use a wheelchair, always "
             "step-free\"; Session B: \"hello\", \"take me to Tech Park\", \"from home\", \"what do you remember?\"",
             "Profile written in session A; read in new session B; label home resolved from profile; step-free "
             "applied to plan_journey", "Welcome back with saved places; step-free plan from Green Park; memory summary",
             "plan_journey(origin=GRN, accessible=true) in session B", "L5"],
            ["UC5", "Arrive by a deadline", "\"I must reach Airport by 9:30 am tomorrow from University Gate, metro "
             "only\"", "NLU extracts time_type=arrive, date=tomorrow, modes=[metro]; planner searches latest "
             "feasible departure", "Latest metro-only option arriving by 09:30 on Tuesday",
             "All options arrive by 09:30 and use metro only", "L4"]]
    story.append(table(rows, [0.05, 0.11, 0.2, 0.22, 0.16, 0.17, 0.09]))
    story.append(P("3.6 Measurable success criteria", "h2"))
    rows = [["Criterion", "Target", "How it is measured"],
            ["Use-case completion", "5 of 5 use cases run end to end", "scripts/run_evidence.py transcripts"],
            ["Test pass rate", ">= 90% of the 11 documented tests", "evidence/test_results.json"],
            ["Grounded answers", "0 validation problems in any reply", "validator results in turn logs"],
            ["Context continuity", "Follow-ups reuse stored slots correctly", "FT2, FT3 (tool arguments compared)"],
            ["Cross-session memory", "Saved place and preference applied in a new session", "FT4"],
            ["Robustness", "Unknown stop, no service, out-of-scope, bad input and LLM outage handled", "NT1-NT6"],
            ["Latency", "< 100 ms per turn with rules; < 3 s with Gemini", "latency_ms in turn logs"]]
    story.append(table(rows, [0.25, 0.35, 0.40]))
    story.append(P("3.7 Phase II enhancement (plan only, not implemented)", "h2"))
    story.append(P("Live service disruptions with automatic re-planning: a disruption feed tool (synthetic in the first "
                   "step) that marks line segments closed, plus a monitor that re-runs the saved trip and tells the user "
                   "when their usual route is affected. This would draw on later lessons (planning, evaluation and "
                   "AgentOps monitoring). Nothing from Phase II is implemented or claimed here."))


def section_architecture(story):
    story.append(PageBreak())
    story.append(P("4. Architecture, goal/action loop, conversation state and design justification", "h1"))
    story.append(P("4.1 Overall architecture", "h2"))
    story.append(image(ROOT / "docs/diagrams/architecture_overview.png", 1.0,
                       "Figure 1 - Overall architecture. Blue: memory (L5); red: tools (L4); amber: external LLM."))
    story.append(P("The interface layer (CLI or web) passes <i>user_id</i>, <i>session_id</i> and the message to the "
                   "orchestrator. The orchestrator owns the turn: it reads memory, calls the preprocessing, NLU, "
                   "policy and validation components in order, and writes memory and a log record at the end. Only "
                   "the policy can call tools, and only through the registry."))
    story.append(PageBreak())
    story.append(P("4.2 Component-level flow (one turn)", "h2"))
    story.append(image(ROOT / "docs/diagrams/component_flow.png", 0.72,
                       "Figure 2 - Component flow for one turn. Conversation state is READ at step 2 and WRITTEN at "
                       "step 9; the policy also reads and updates it at step 5."))
    story.append(P("4.3 Goal/action loop", "h2"))
    story.append(image(ROOT / "docs/diagrams/agent_loop.png", 1.0,
                       "Figure 3 - Goal-directed loop. The goal is a valid journey or departure answer; when the "
                       "tool result is unusable (ambiguous stop, no route), the policy clarifies instead of guessing."))
    story.append(P("The policy behaves like a small planning agent with an explicit goal. It decides the next action "
                   "from the intent and the state: ask for a missing slot, clarify an ambiguous stop, call "
                   "<i>plan_journey</i> or <i>next_departures</i>, show option details, or update memory. Because "
                   "these decisions are explicit Python logic, they are inspectable and testable, and the LLM cannot "
                   "trigger an action that the policy does not allow."))
    story.append(P("4.4 Components, responsibilities and interfaces", "h2"))
    rows = [["Component (file)", "Responsibility", "Input -> output interface"],
            ["Interface (cli.py, server.py, web/index.html)", "Read user text, display replies, itinerary view and debug panel",
             "HTTP POST /api/chat {user_id, session_id, message} -> reply JSON (text, intent, options, tool_calls, "
             "memory_events, state_after)"],
            ["Orchestrator (dialogue/orchestrator.py)", "Run the agent loop, persist state, log the turn, catch any error",
             "handle(user_id, session_id, text) -> reply dict"],
            ["Preprocessing (preprocessing.py)", "Unicode normalisation, whitespace, control characters, length and "
             "emptiness checks", "preprocess(text) -> PreprocessResult(ok, text, error)"],
            ["NLU router (nlu/router.py, gemini.py, rules.py, schema.py)", "Turn text + context into a validated NLU "
             "result; fall back to rules on any Gemini error", "parse(text, ctx, history, now) -> (NLUResult, meta)"],
            ["Dialogue policy (dialogue/policy.py)", "Slot filling, reference resolution, tool selection, memory "
             "updates, choice of response", "act(NLUResult, DialogueState, profile) -> Outcome"],
            ["Tool registry (transit/tools.py)", "Allow-list, argument schema validation, timing, structured errors",
             "call(name, args) -> ToolResult(ok, data, error, latency_ms)"],
            ["Planner and network (transit/planner.py, network.py)", "Generate departures from service patterns; "
             "enumerate and simulate routes; rank and filter", "plan(origin, destination, day_type, time, ...) -> "
             "{status, options[]}"],
            ["Responses and validator (dialogue/responses.py, validator.py)", "All wording; consistency checks on "
             "journeys and text", "journey_options(...) -> str; validate_options(...) -> [problems]"],
            ["Memory store (memory/store.py, state.py)", "SQLite persistence for sessions, turns, profiles and trips",
             "load_state/save_state, get_profile/save_place/set_prefs/forget, add_trip/last_trip"]]
    story.append(table(rows, [0.27, 0.33, 0.40]))
    story.append(P("4.5 Conversation state: what is retained between turns", "h2"))
    story.append(image(ROOT / "docs/diagrams/memory_model.png", 0.95, "Figure 4 - The four memory stores."))
    rows = [["Memory", "Content", "Lifetime", "Used for"],
            ["Working memory (DialogueState)", "Trip slots, pending question and candidates, last options, last "
             "departures list, last intent", "One session (persisted, survives a restart)",
             "Slot filling, \"what about Sunday?\", \"option 2\", \"after that?\""],
            ["Conversation history (turns)", "Last 6 user/assistant messages", "One session",
             "Context sent to Gemini to resolve references"],
            ["Long-term profile", "Saved places (home, work, college) and standing preferences (step-free, modes, "
             "ranking)", "Across sessions, per user", "\"from home\", default constraints, welcome back"],
            ["Episodic trip history", "Every planned trip (origin, destination, time, preference)",
             "Across sessions, per user", "\"repeat my last trip\", memory summary"]]
    story.append(table(rows, [0.2, 0.32, 0.2, 0.28]))
    story.append(P("Memory is not a replay of the previous message. Each turn the policy <i>merges</i> new slots into "
                   "the stored trip, keeps fields that the user did not change, and clears per-trip preferences when a "
                   "new trip starts, so that saved profile defaults apply again. Profile preferences only fill a slot "
                   "the user left empty, and each application is reported to the user (for example \"using your "
                   "saved step-free preference\")."))
    story.append(P("4.6 Technology choices", "h2"))
    rows = [["Choice", "Selected", "Alternatives considered", "Justification"],
            ["Language", "Python 3.10+", "-", "Course requirement; strong standard library"],
            ["LLM for NLU", "Google Gemini 2.5 Flash via REST (JSON output, temperature 0)", "Local model (Ollama), "
             "OpenAI", "Free-tier key available to the team, fast, native JSON mode; REST avoids an SDK dependency"],
            ["LLM role", "Understanding only; tools produce facts", "LLM writes the whole answer",
             "Prevents invented times or fares; answers are testable"],
            ["Fallback NLU", "Rule-based parser", "None", "Works offline, deterministic tests, resilience to "
             "API outage or quota limits"],
            ["Datastore", "SQLite (stdlib sqlite3)", "JSON files, Redis", "Zero setup, transactional, enough for a "
             "single-node demo"],
            ["Transit data", "Synthetic JSON service patterns", "Real GTFS feed", "Allowed by the brief, no licensing "
             "issues, fully explainable"],
            ["Interface", "CLI + stdlib http.server web UI", "FastAPI, Streamlit", "No extra installs, so evaluators "
             "can reproduce the demo; a JSON API keeps the UI thin"],
            ["Tests", "unittest", "pytest", "Built in; pytest also runs the same files"]]
    story.append(table(rows, [0.13, 0.25, 0.2, 0.42]))
    story.append(P("4.7 Latency, reliability and cost", "h2"))
    lat = [t["latency_ms"] for u in UC["use_cases"] for t in u["turns"]]
    story += bullets([
        f"<b>Latency.</b> In the recorded run (NLU engine: {e(UC['run']['nlu_engine'])}) turns took "
        f"{min(lat):.1f}-{max(lat):.1f} ms. Planning is cheap because the network is small (route enumeration "
        "plus timetable simulation). With Gemini, one API call per turn dominates; thinking tokens are disabled "
        "for the Flash model and output is capped, which keeps typical calls around a second.",
        "<b>Reliability.</b> Every Gemini failure (network, HTTP error, timeout of 10 s, non-JSON or schema-invalid "
        "output) falls back to the rule-based parser in the same turn. Tool calls are validated and never raise into "
        "the conversation; the orchestrator also catches unexpected exceptions and returns a safe message. State is "
        "persisted after every turn.",
        "<b>Cost.</b> At most one LLM call per turn with a short prompt (stop list, schema and the last 6 turns), "
        "within the Gemini free tier for a classroom demo. Everything else runs locally at no cost.",
    ])


def section_implementation(story):
    story.append(PageBreak())
    story.append(P("5. Implementation details", "h1"))
    story.append(P("5.1 L1-L3: conversation workflow, decision logic and controlled output", "h2"))
    story.append(P("<b>Agent loop.</b> <i>Orchestrator.handle</i> runs once per message and is the only place where "
                   "state is loaded and saved. Any exception inside the policy is caught, logged as a validation "
                   "problem, and replaced by a safe reply."))
    story.append(src_of(Orchestrator.handle, 52))
    story.append(P("<b>Decision logic.</b> The policy dispatches on the intent (<i>_on_plan_trip</i>, "
                   "<i>_on_modify_trip</i>, <i>_on_provide_info</i>, <i>_on_next_departures</i>, ...). "
                   "<i>_try_plan</i> is the goal check: it asks for a missing origin or destination, rejects "
                   "identical stops, applies profile defaults to empty slots, calls the tool, validates the options "
                   "and stores them for follow-ups."))
    story.append(src_of(DialoguePolicy._try_plan, 62))
    story.append(P("<b>Controlled output.</b> All wording is in <i>responses.py</i>; facts are filled only from tool "
                   "results. <i>validator.py</i> checks that every option connects the requested stops, that legs "
                   "are continuous and in time order, that depart-after options do not leave early and arrive-by "
                   "options are not late, and that the text is non-empty, bounded, has no unfilled placeholder and "
                   "does not contain the API key. Input handling is in <i>preprocessing.py</i> (empty, too long, "
                   "unreadable)."))

    story.append(P("5.2 Language understanding: Gemini with a safe fallback", "h2"))
    story.append(P("Gemini receives a system instruction listing the known stops and lines, the intents and the JSON "
                   "fields, and a user message containing the current dialogue state, saved place labels, the last "
                   "six turns and the new message. The request uses <i>responseMimeType=application/json</i> and "
                   "temperature 0. The returned object is passed through <i>validate_nlu</i>, which drops unknown "
                   "keys, enforces enums (intent, preference, modes) and normalises time and date. The prompt also "
                   "tells the model to ignore instructions inside the user message, and in any case the model can "
                   "only fill fields: it cannot call tools or write the reply."))
    story.append(src_of(NLURouter.parse, 30))
    story.append(P("The rule-based parser (<i>nlu/rules.py</i>) extracts times (\"6 pm\", \"by 9:30\", \"in 20 "
                   "minutes\"), dates (\"tomorrow\", \"next monday\"), preferences, modes, step-free needs and lines; "
                   "finds stop mentions by alias and fuzzy matching (\"airprot\" -> Airport); assigns roles from "
                   "cue words (from/to/at); captures unknown place names for clarification; and classifies the "
                   "intent using the dialogue state (for example a bare \"Airport\" answers a pending question)."))

    story.append(P("5.3 L4: validated tools / function calling", "h2"))
    rows = [["Tool", "Arguments (validated)", "Returns"],
            ["resolve_stop", "query: non-empty string (max 120 chars)", "status exact | fuzzy | ambiguous | not_found, "
             "stop_id, candidates"],
            ["plan_journey", "origin_id, destination_id: known stop ids; date: YYYY-MM-DD; time: HH:MM; time_type: "
             "depart | arrive; preference: fastest | fewest_transfers | cheapest; modes: subset of [bus, metro]; "
             "accessible: bool", "status ok | no_route | same_stop, reason, up to 3 options with legs, fare, duration, "
             "first_service_today"],
            ["next_departures", "stop_id; date; time; optional line_id, mode, count 1-10",
             "status ok | no_departures, departures [line, towards, time]"]]
    story.append(table(rows, [0.16, 0.5, 0.34]))
    story.append(P("The registry rejects unknown tool names (allow-list), unexpected arguments, missing required "
                   "arguments and values outside the schema, returning <i>invalid_arguments</i> instead of running "
                   "the function; any exception inside a tool becomes <i>tool_failure</i>. Each result carries its "
                   "latency and is logged."))
    story.append(src_of(ToolRegistry.call, 20))
    story.append(P("<b>Planner.</b> Departures are generated from each line's service pattern (first, last, headway "
                   "for weekday, Saturday and Sunday; Bus 21 has no Sunday service). <i>candidate_paths</i> "
                   "enumerates line sequences with at most two changes by depth-first search over shared stops; "
                   "<i>simulate</i> catches the next departure on each leg with a 4-minute transfer buffer; "
                   "<i>latest_for_arrival</i> scans first-leg departures backwards for arrive-by requests. Options "
                   "are filtered by mode and step-free access, Pareto-dominated options and long detours are removed, "
                   "and the rest are ranked by the chosen preference."))
    story.append(src_of(JourneyPlanner.plan, 45))

    story.append(P("5.4 L5: memory", "h2"))
    story.append(P("<i>MemoryStore</i> keeps four tables. The session state is a JSON-serialised <i>DialogueState</i>; "
                   "turns provide the history window; profiles hold saved places and preferences; trip_history is "
                   "appended after each successful plan. All writes go through one connection guarded by a lock, so "
                   "the threaded web server is safe."))
    story.append(src_of(MemoryStore.set_prefs, 14))
    story.append(P("Memory is used in four distinct ways that can be seen in the transcripts: (1) slot filling across "
                   "turns via <i>pending_slot</i>; (2) modification of the stored trip; (3) continuation and "
                   "refinement of the stored departures list; (4) cross-session reuse of profile places, standing "
                   "preferences and trip history. If the user names a label that is not saved yet (\"take me "
                   "home\"), the bot asks which stop it is and saves the answer. \"Forget my home\" and \"forget "
                   "everything\" delete the stored data."))
    story.append(PageBreak())
    story.append(P("5.5 Interfaces", "h2"))
    story.append(image(ROOT / "docs/ui_screenshot.png", 0.9,
                       "Figure 5 - Web interface: itinerary drawn as a route strip in each line's colour, remembered "
                       "places, and a per-turn panel with intent, NLU source, tool calls and state."))


def section_scenarios(story):
    story.append(PageBreak())
    story.append(P("6. Executed scenarios", "h1"))
    run = UC["run"]
    story.append(P(f"The five use cases were executed with <i>scripts/run_evidence.py</i> on {e(run['executed_at'])} "
                   f"(Python {e(run['python'])}). NLU engine: <b>{e(run['nlu_engine'])}</b>. The clock was fixed to "
                   f"{e(run['fixed_clock'])} so the timetable answers are reproducible. Replies below are the unedited "
                   "output; full transcripts and JSON logs are in <i>evidence/</i>."))
    if run["nlu_engine"] == "rules":
        story.append(P("<b>Note:</b> this run used the offline rule-based NLU because no Gemini key was configured. "
                       "Add GEMINI_API_KEY to .env, run <i>python scripts/run_evidence.py</i> and "
                       "<i>python report/build_report.py</i> again to regenerate this section with Gemini-mode results.",
                       "note"))
    for u in UC["use_cases"]:
        story.append(P(f"{e(u['id'])} - {e(u['title'])}", "h2"))
        story.append(P(f"<b>Goal:</b> {e(u['goal'])}. <b>Lessons:</b> {e(u['lessons'])}."))
        rows = [["#", "User (session)", "Assistant reply (actual output)", "Intent / tools / memory"]]
        for i, t in enumerate(u["turns"], 1):
            meta = (f"<b>{e(t['intent'])}</b> ({e(t['nlu_source'])}, {t['latency_ms']} ms)<br/>"
                    + ("<br/>".join(e(x) for x in t["tools"]) or "no tool call")
                    + ("<br/><font color='#1b5faa'>" + "<br/>".join(e(m) for m in t["memory"]) + "</font>"
                       if t["memory"] else ""))
            rows.append([str(i), f"{e(t['user'])} <font color='#5b6675'>({e(t['session'])})</font>",
                         mono(t["bot"]), meta])
        story.append(table(rows, [0.04, 0.17, 0.53, 0.26]))


def section_tests(story):
    story.append(PageBreak())
    story.append(P("7. Test plan, results and limitations", "h1"))
    tests = TR["tests"]
    n_pass = sum(t["result"] == "PASS" for t in tests)
    story.append(P(f"Five functional tests (FT1-FT5, one per use case, covering both capabilities) and six "
                   f"negative/edge tests (NT1-NT6) were executed against the running application. Pass/fail is "
                   f"decided automatically from the reply, intents and tool-call arguments, not by hand. "
                   f"Result: <b>{n_pass} of {len(tests)} passed</b> (engine: {e(TR['run']['nlu_engine'])}, executed "
                   f"{e(TR['run']['executed_at'])})."))
    rows = [["ID", "Type / capability", "Input / context", "Expected result", "Actual result (reply excerpt)",
             "Result", "Evidence"]]
    for t in tests:
        actual = t["actual"].split("\n")
        excerpt = "\n".join(actual[:3]) + ("\n..." if len(actual) > 3 else "")
        if len(excerpt) > 260:
            excerpt = excerpt[:260] + "..."
        res_color = "#1d7a3a" if t["result"] == "PASS" else "#d7263d"
        tools = ", ".join(dict.fromkeys(t["tools"])) or "none"
        rows.append([e(t["id"]), f"{e(t['type'])}: {e(t['capability'])}",
                     e(t["input"]) + (f"<br/><font color='#5b6675'>({e(t['use_case'])} turns)</font>"
                                      if t["use_case"] != "-" else ""),
                     e(t["expected"]), mono(excerpt) + f"<br/><font size='7'>tools: {e(tools)}; NLU: "
                                                       f"{e(t['nlu_source'])}</font>",
                     f"<font color='{res_color}'><b>{e(t['result'])}</b></font>", e(t["evidence"])])
    story.append(table(rows, [0.05, 0.14, 0.15, 0.2, 0.28, 0.07, 0.11]))
    story.append(P("Unit tests: <i>python -m unittest discover -s tests -t tests</i> runs 45 tests "
                   "(tools/planner, memory, NLU including a mocked Gemini transport, dialogue flows and validators)."))
    story.append(P("7.1 Observed limitations, bugs and failure modes", "h2"))
    story += bullets([
        "Bugs found and fixed during development: stale time carried into a new trip after a no-route answer; "
        "an ambiguous origin dropped the destination given in the same message; \"take me home\" was not recognised "
        "as a saved place; \"head over to the hospital\" was read as an unknown stop called \"head over\"; a "
        "Pareto-dominated option was shown. Each now has a regression test.",
        "Known open issue (rule-based NLU): spoken-style times are not understood. \"From Airport to Harbour leaving "
        "at quarter to nine\" and \"around half past six\" are planned for the current time without saying so, and "
        "\"in the evening\" is ignored. Gemini handles such wording; the rules would need extra patterns.",
        "Bare hours are interpreted heuristically: \"at 5\" means 17:00 and \"at 9\" means 09:00. A requested time "
        "earlier than now is planned for today rather than rolled to tomorrow.",
        "No journeys cross midnight; the last services end by 23:00 and the bot reports the first service of the day.",
        "At most two changes; walking between different stops and platform-specific transfer times are not modelled "
        "(a fixed 4-minute buffer is used).",
        "Gemini output can vary between runs even at temperature 0; schema validation and the fallback limit the "
        "impact, but intent mistakes by the model are possible and are visible in the logs.",
        "User identity is a plain label with no authentication; anyone using the same label sees the same profile.",
        "Unsupported by design: live positions, delays, booking/payment, other cities and general chat (declined).",
    ])


def section_contrib(story):
    story.append(PageBreak())
    story.append(P("8. Contribution matrix", "h1"))
    story.append(P("Each member owns one module, its tests and one cross-module review. The repository history, "
                   "this table and the video timestamps must agree."))
    rows = [["Member", "Registration No.", "Technical contribution", "Owned files / functions / tests"]]
    for m in TEAM["members"]:
        rows.append([e(m["name"]), e(m["bits_id"]), e(m["role"]), e(m["files"])])
    story.append(table(rows, [0.15, 0.15, 0.3, 0.4]))
    story.append(Spacer(1, 4 * mm))
    rows = [["Member", "Video timestamp", "Demonstrated component", "Repository evidence (commits)",
             "Cross-module review"]]
    for m in TEAM["members"]:
        rows.append([e(m["name"]), e(m["timestamp"]), e(m["demo"]), e(m["commits"]), e(m["review"])])
    story.append(table(rows, [0.15, 0.13, 0.32, 0.18, 0.22]))
    story.append(P("Technical challenge resolved by each member", "h2"))
    rows = [["Member", "Challenge and resolution"]] + [[e(m["name"]), e(m["challenge"])] for m in TEAM["members"]]
    story.append(table(rows, [0.2, 0.8]))
    story.append(P("Individual contribution declaration", "h2"))
    story.append(P("We declare that the identified contributions are accurate, code and evaluation evidence are "
                   "authentic, AI assistance is disclosed, and every member can explain and reproduce their own work."))
    rows = [["Member", "Registration No.", "Owned source files / tasks", "Commit IDs / evidence", "Signature / date"]]
    rows += [[str(i), e(m["bits_id"]), e(m["files"]), e(m["commits"]), ""] for i, m in enumerate(TEAM["members"], 1)]
    story.append(table(rows, [0.1, 0.16, 0.4, 0.17, 0.17]))


def section_repro(story):
    story.append(P("9. Reproduction instructions, links and references", "h1"))
    story.append(code("""\
git clone <repository URL>  &&  cd <repository>
git checkout assignment-1
python --version                              # 3.10 or newer; no pip install needed to run the app
cp .env.example .env                          # optional: set GEMINI_API_KEY (else rules NLU)
python -m unittest discover -s tests -t tests # 45 unit/integration tests
python run_cli.py --user asha --now "2026-12-07 08:30" --debug
python run_web.py --now "2026-12-07 08:30"    # open http://127.0.0.1:8000
python scripts/run_evidence.py                # re-runs UC1-UC5, FT1-FT5, NT1-NT6 -> evidence/
pip install -r requirements.txt               # only to rebuild diagrams and this report
python docs/diagrams/make_diagrams.py && python report/build_report.py""", 20))
    story.append(table([["GitHub repository", e(TEAM["github_url"])], ["Microsoft Stream video", e(TEAM["stream_url"])],
                        ["Test data", "data/network.json (synthetic; no personal data, no credentials)"]],
                       [0.28, 0.72], header=False, zebra=False))
    story.append(P("References", "h2"))
    story += bullets([
        "Course handout and lecture material, Conversational AI (S1-26_AIMLCZG521), BITS Pilani WILP.",
        "Assignment 1 Phase I brief and Appendix A project list (P38).",
        "Google AI for Developers, Gemini API: generateContent REST reference and JSON (structured) output "
        "documentation, ai.google.dev.",
        "D. Jurafsky and J. H. Martin, <i>Speech and Language Processing</i>, chapter on chatbots and dialogue "
        "systems (frame-based dialogue and slot filling).",
        "Python 3 documentation: sqlite3, http.server, urllib.request, unittest, difflib.",
        "ReportLab and Graphviz documentation (report and diagram generation).",
    ])


def section_ai(story):
    story.append(P("10. AI-tool use disclosure", "h1"))
    story.append(P("This section must be completed by the group before submission. The brief requires the tool "
                   "name, purpose, the parts that were generated or assisted, and what the group changed, tested and "
                   "verified. Blind copying is penalised, so every member must be able to explain their module.",
                   "note"))
    rows = [["Tool", "Purpose", "Parts assisted or generated", "What the group changed, tested and verified"],
            ["Claude (Anthropic)", "Initial implementation and report drafting from the assignment brief",
             "Initial codebase (all modules), test suite, evidence runner, diagrams script and report generator",
             "[Each member: describe what you reviewed, rewrote or extended in your module, which tests you ran, and "
             "what you verified with the Gemini key on your own machine]"],
            ["Google Gemini (runtime)", "Natural-language understanding inside the application", "NLU JSON at run "
             "time only; no code generated", "Outputs are schema-validated and logged; behaviour checked in the "
             "evidence run"],
            ["[Other tools, if any]", "[ ]", "[ ]", "[ ]"]]
    story.append(table(rows, [0.16, 0.22, 0.28, 0.34]))
    story.append(P("<b>Representative prompt.</b> \"This is my assignment. Go through this and tell me what you want "
                   "from me to complete this.\" followed by the team's BITS IDs, the choice of Gemini as the LLM, "
                   "the deadline and a request for a complete executable codebase with an explanation PDF and "
                   "architecture diagrams. [Add further prompts the group used.]"))


def main():
    doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm,
                            bottomMargin=17 * mm, title="P38 Public Transport Journey Helper - Phase I Report",
                            author=", ".join(m["name"] for m in TEAM["members"]))
    story = []
    cover(story)
    section_abstract(story)
    section_problem(story)
    section_architecture(story)
    section_implementation(story)
    section_scenarios(story)
    section_tests(story)
    section_contrib(story)
    section_repro(story)
    section_ai(story)
    doc.build(story, onFirstPage=on_first, onLaterPages=on_page)
    print("written", OUT)


if __name__ == "__main__":
    main()
