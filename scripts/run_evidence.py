"""Runs the five use cases and the test plan against the REAL application and
saves unedited transcripts, structured logs and a test-result table.

    python scripts/run_evidence.py            # NLU per .env (Gemini if a key is set)
    python scripts/run_evidence.py --nlu rules
    python scripts/run_evidence.py --delay 5  # pause between turns (Gemini free-tier rate limit)

Outputs (used by report/build_report.py):
    evidence/transcripts/<id>.md      human-readable transcript per scenario/test
    evidence/logs/evidence_turns.jsonl every turn: NLU, tool calls, memory events, state
    evidence/test_results.json         test table with expected/actual/pass-fail
The clock is fixed at Monday 2026-12-07 08:30 so results are reproducible.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from transit_helper.clock import FixedClock  # noqa: E402
from transit_helper.config import get_settings  # noqa: E402
from transit_helper.dialogue.orchestrator import Orchestrator  # noqa: E402
from transit_helper.logging_utils import TurnLogger  # noqa: E402
from transit_helper.memory.store import MemoryStore  # noqa: E402
from transit_helper.nlu.gemini import GeminiError, GeminiNLU  # noqa: E402
from transit_helper.nlu.router import NLURouter  # noqa: E402

FIXED_NOW = datetime(2026, 12, 7, 8, 30)
EVIDENCE = ROOT / "evidence"

# (session, message) turns; sessions let one scenario span two conversations
USE_CASES = [
    {"id": "UC1", "title": "Multi-turn slot filling for a new journey", "lessons": "L1-L3, L4, L5",
     "goal": "Plan a journey when the user gives the destination first and the origin later",
     "turns": [("A", "I need to get to City Hospital"), ("A", "Airport")]},
    {"id": "UC2", "title": "Changing the plan using conversation context", "lessons": "L5, L4",
     "goal": "Re-plan the same trip for a new time, day and preference without repeating stops",
     "turns": [("A", "From Airport to City Hospital"), ("A", "what about if I leave at 6 pm?"),
               ("A", "and on Sunday?"), ("A", "fewest changes please"), ("A", "option 1")]},
    {"id": "UC3", "title": "Next departures with follow-up questions", "lessons": "L4, L5",
     "goal": "List upcoming departures, continue the list and filter by line",
     "turns": [("A", "When is the next metro from Central Station?"), ("A", "after that?"),
               ("A", "only blue line")]},
    {"id": "UC4", "title": "Long-term memory across sessions", "lessons": "L5",
     "goal": "Save home and an accessibility need, then reuse them in a later session",
     "turns": [("A", "save Green Park as my home"), ("A", "I use a wheelchair, always step-free please"),
               ("B", "hello"), ("B", "take me to Tech Park"), ("B", "from home"),
               ("B", "what do you remember about me?")]},
    {"id": "UC5", "title": "Arrive-by planning with a mode constraint", "lessons": "L4",
     "goal": "Find the latest metro-only journey that arrives before a deadline tomorrow",
     "turns": [("A", "I must reach Airport by 9:30 am tomorrow from University Gate, metro only"),
               ("A", "option 1")]},
]


def last_tool(replies, name):
    for r in reversed(replies):
        for t in reversed(r["tool_calls"]):
            if t["tool"] == name:
                return t
    return None


TESTS = [
    {"id": "FT1", "use_case": "UC1", "type": "functional", "capability": "L1-L3 slot filling + L4 tool",
     "expected": "Turn 1 asks for the origin (pending_slot=origin); turn 2 calls plan_journey AIR->HOS "
                 "and shows at least one option",
     "check": lambda R: R[0]["state_after"]["pending_slot"] == "origin" and bool(R[1]["options"])
     and last_tool(R, "plan_journey")["args"]["origin_id"] == "AIR"},
    {"id": "FT2", "use_case": "UC2", "type": "functional", "capability": "L5 context continuity",
     "expected": "Follow-ups keep AIR->HOS; time becomes 18:00, date becomes Sunday 2026-12-13, "
                 "preference becomes fewest_transfers",
     "check": lambda R: (R[3]["tool_calls"][-1]["args"]["origin_id"], R[3]["tool_calls"][-1]["args"]["destination_id"],
                         R[3]["tool_calls"][-1]["args"]["time"], R[3]["tool_calls"][-1]["args"]["date"],
                         R[3]["tool_calls"][-1]["args"]["preference"]) ==
     ("AIR", "HOS", "18:00", "2026-12-13", "fewest_transfers")},
    {"id": "FT3", "use_case": "UC3", "type": "functional", "capability": "L4 next_departures + L5 follow-up",
     "expected": "Second list starts after the last time of the first list; third list contains only BLUE",
     "check": lambda R: R[1]["departures"]["departures"][0]["time"] > R[0]["departures"]["departures"][-1]["time"]
     and all(d["line_id"] == "BLUE" for d in R[2]["departures"]["departures"])},
    {"id": "FT4", "use_case": "UC4", "type": "functional", "capability": "L5 long-term profile memory",
     "expected": "In a NEW session 'from home' resolves to Green Park and the plan is step-free (accessible=true)",
     "check": lambda R: last_tool(R[4:5], "plan_journey") is not None
     and last_tool(R[4:5], "plan_journey")["args"]["origin_id"] == "GRN"
     and last_tool(R[4:5], "plan_journey")["args"]["accessible"] is True},
    {"id": "FT5", "use_case": "UC5", "type": "functional", "capability": "L4 arrive-by planning",
     "expected": "plan_journey called with time_type=arrive, date 2026-12-08, modes=[metro]; every option "
                 "arrives by 09:30",
     "check": lambda R: last_tool(R, "plan_journey")["args"]["time_type"] == "arrive"
     and last_tool(R, "plan_journey")["args"]["modes"] == ["metro"]
     and bool(R[0]["options"]) and all(o["arrive"] <= "09:30" for o in R[0]["options"])},
    {"id": "NT1", "type": "negative", "capability": "Tool failure path: unknown stop",
     "turns": [("A", "take me to Gotham Tower")],
     "expected": "resolve_stop returns not_found; the bot says the stop is unknown and lists known stops; "
                 "plan_journey is NOT called",
     "check": lambda R: last_tool(R, "plan_journey") is None and "couldn't find a stop" in R[0]["text"]},
    {"id": "NT2", "type": "negative", "capability": "Tool returns no result: no late-night service",
     "turns": [("A", "from Hill Top to Airport at 23:50")],
     "expected": "plan_journey returns no_route / no_service_time; the bot explains and gives the first service time",
     "check": lambda R: last_tool(R, "plan_journey")["result"].get("reason") == "no_service_time"
     and "06:00" in R[0]["text"]},
    {"id": "NT3", "type": "negative", "capability": "Out-of-scope request",
     "turns": [("A", "book me a cab to the airport")],
     "expected": "Classified out_of_scope; polite refusal; no tool called",
     "check": lambda R: R[0]["intent"] == "out_of_scope" and not R[0]["tool_calls"]},
    {"id": "NT4", "type": "edge", "capability": "Input validation: empty and over-long input",
     "turns": [("A", "   "), ("A", "x" * 600)],
     "expected": "Both rejected by preprocessing (invalid_input) with guidance; no NLU or tool call",
     "check": lambda R: all(r["intent"] == "invalid_input" and not r["tool_calls"] for r in R)},
    {"id": "NT5", "type": "edge", "capability": "Ambiguous stop clarification across turns",
     "turns": [("A", "from park to Harbour"), ("A", "the first one")],
     "expected": "Bot asks Green Park or Tech Park; 'the first one' selects Green Park and plans GRN->HAR",
     "check": lambda R: "Green Park or Tech Park" in R[0]["text"]
     and last_tool(R, "plan_journey")["args"]["origin_id"] == "GRN"},
    {"id": "NT6", "type": "negative", "capability": "LLM failure: simulated Gemini outage -> rule fallback",
     "turns": [("A", "from Airport to Stadium")], "llm_outage": True,
     "expected": "Gemini call raises an error; router falls back to rules (nlu_source=rules_fallback) and "
                 "the journey is still planned",
     "check": lambda R: R[0]["nlu_source"] == "rules_fallback" and bool(R[0]["options"])},
]


def _show(m: str) -> str:
    if not m.strip():
        return "(blank: spaces only)"
    if len(m) > 60 and len(set(m)) == 1:
        return f"'{m[0]}' repeated {len(m)} times"
    return m if len(m) <= 60 else m[:57] + "..."


def failing_gemini(network):
    def transport(url, body, headers):
        raise GeminiError("simulated outage: HTTP 503 Service Unavailable")
    return GeminiNLU("simulated-key", "gemini-2.5-flash", network, transport=transport)


def new_bot(settings, logger, llm_outage=False):
    bot = Orchestrator(settings=settings, clock=FixedClock(FIXED_NOW), store=MemoryStore(":memory:"),
                       logger=logger)
    if llm_outage:
        bot.nlu = NLURouter(bot.network, settings=None, gemini=failing_gemini(bot.network))
    return bot


TURN_DELAY_S = 0.0


def run_turns(bot, user, turns, tag):
    replies = []
    sessions = {}
    for s, msg in turns:
        sid = sessions.setdefault(s, f"{tag}-{s}")
        replies.append(bot.handle(user, sid, msg))
        time.sleep(TURN_DELAY_S)
    return replies


def write_transcript(path, title, meta, turns, replies):
    lines = [f"# {title}", "", *[f"- **{k}:** {v}" for k, v in meta.items()], ""]
    for (s, msg), r in zip(turns, replies):
        shown = msg if len(msg) <= 80 else msg[:40] + f"... ({len(msg)} characters)"
        lines += [f"**[session {s}] User:** {shown!r}" if not msg.strip() else f"**[session {s}] User:** {shown}",
                  "", "```", r["text"], "```",
                  f"- intent: `{r['intent']}`  |  understood by: `{r['nlu_source']}`  |  latency: {r['latency_ms']} ms",
                  f"- tool calls: " + ("; ".join(f"`{t['tool']}({json.dumps(t['args'])})` -> "
                                                 f"{'ok' if t['ok'] else t['error']}" for t in r["tool_calls"]) or "none"),
                  f"- memory events: {'; '.join(r['memory_events']) or 'none'}", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nlu", choices=["auto", "gemini", "rules"], default=None)
    ap.add_argument("--delay", type=float, default=0.0, help="seconds to wait after each turn")
    args = ap.parse_args()
    global TURN_DELAY_S
    TURN_DELAY_S = args.delay
    overrides = {"nlu_mode": args.nlu} if args.nlu else {}
    settings = get_settings(**overrides)
    for sub in ("transcripts", "logs"):
        shutil.rmtree(EVIDENCE / sub, ignore_errors=True)
        (EVIDENCE / sub).mkdir(parents=True, exist_ok=True)
    logger = TurnLogger(EVIDENCE / "logs", "evidence_turns.jsonl")
    engine = new_bot(settings, logger).nlu.mode
    run_info = {"executed_at": datetime.now().isoformat(timespec="seconds"),
                "fixed_clock": FIXED_NOW.strftime("%A %Y-%m-%d %H:%M"), "nlu_engine": engine,
                "python": sys.version.split()[0]}
    print(f"NLU engine: {engine}")

    uc_out = []
    for uc in USE_CASES:
        bot = new_bot(settings, logger)
        replies = run_turns(bot, "demo-user", uc["turns"], uc["id"])
        write_transcript(EVIDENCE / "transcripts" / f"{uc['id']}.md", f"{uc['id']} - {uc['title']}",
                         {"Goal": uc["goal"], "Lessons": uc["lessons"], "NLU engine": engine,
                          "Clock": run_info["fixed_clock"]}, uc["turns"], replies)
        uc_out.append({**{k: uc[k] for k in ("id", "title", "goal", "lessons")},
                       "turns": [{"session": s, "user": m, "bot": r["text"], "intent": r["intent"],
                                  "nlu_source": r["nlu_source"],
                                  "tools": [f"{t['tool']}({', '.join(f'{k}={v}' for k, v in t['args'].items())})"
                                            for t in r["tool_calls"]],
                                  "memory": r["memory_events"], "latency_ms": r["latency_ms"]}
                                 for (s, m), r in zip(uc["turns"], replies)]})
        print(f"{uc['id']}: {len(replies)} turns")

    results = []
    for t in TESTS:
        turns = t.get("turns") or next(u["turns"] for u in USE_CASES if u["id"] == t["use_case"])
        bot = new_bot(settings, logger, llm_outage=t.get("llm_outage", False))
        replies = run_turns(bot, "test-user", turns, t["id"])
        try:
            passed = bool(t["check"](replies))
        except Exception as exc:  # a crashing check counts as a failure, recorded honestly
            passed = False
            t["check_error"] = f"{type(exc).__name__}: {exc}"
        write_transcript(EVIDENCE / "transcripts" / f"{t['id']}.md", f"{t['id']} - {t['capability']}",
                         {"Type": t["type"], "Expected": t["expected"], "Result": "PASS" if passed else "FAIL",
                          "NLU engine": replies[0]["nlu_source"]}, turns, replies)
        results.append({
            "id": t["id"], "type": t["type"], "use_case": t.get("use_case", "-"), "capability": t["capability"],
            "input": " | ".join(_show(m) for _, m in turns),
            "expected": t["expected"], "actual": replies[-1]["text"],
            "actual_intents": [r["intent"] for r in replies], "nlu_source": replies[-1]["nlu_source"],
            "tools": [tc["tool"] for r in replies for tc in r["tool_calls"]],
            "result": "PASS" if passed else "FAIL", "check_error": t.get("check_error"),
            "evidence": f"evidence/transcripts/{t['id']}.md",
        })
        print(f"{t['id']}: {'PASS' if passed else 'FAIL'}")

    (EVIDENCE / "use_cases.json").write_text(json.dumps({"run": run_info, "use_cases": uc_out}, indent=2), "utf-8")
    (EVIDENCE / "test_results.json").write_text(json.dumps({"run": run_info, "tests": results}, indent=2), "utf-8")
    n_pass = sum(r["result"] == "PASS" for r in results)
    print(f"\n{n_pass}/{len(results)} tests passed. Evidence written to {EVIDENCE}")


if __name__ == "__main__":
    main()
