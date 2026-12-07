"""Command-line chat interface.

    python run_cli.py --user asha
    python run_cli.py --user asha --now "2026-12-07 08:30" --nlu rules --debug
"""
from __future__ import annotations

import argparse
import json

from .clock import parse_clock_arg
from .config import get_settings
from .dialogue.orchestrator import Orchestrator

BANNER = """Sahyadri City Journey Helper (P38) - type 'help' for examples.
Commands: /debug (toggle details), /state, /profile, /new (new session), /quit"""


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Public Transport Journey Helper - CLI")
    ap.add_argument("--user", default="guest", help="user id (long-term memory is per user)")
    ap.add_argument("--session", default=None, help="session id to resume (default: new session)")
    ap.add_argument("--now", default=None, help='fixed clock "YYYY-MM-DD HH:MM" for reproducible demos')
    ap.add_argument("--nlu", choices=["auto", "gemini", "rules"], default=None)
    ap.add_argument("--debug", action="store_true")
    args = ap.parse_args(argv)

    overrides = {"nlu_mode": args.nlu} if args.nlu else {}
    bot = Orchestrator(settings=get_settings(**overrides), clock=parse_clock_arg(args.now))
    session = args.session or bot.new_session_id()
    debug = args.debug
    print(BANNER)
    print(f"[user={args.user} session={session} nlu={bot.nlu.mode}]\n")
    while True:
        try:
            text = input("you> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        cmd = text.strip().lower()
        if cmd in ("/quit", "/exit"):
            break
        if cmd == "/debug":
            debug = not debug
            print(f"[debug {'on' if debug else 'off'}]")
            continue
        if cmd == "/state":
            print(json.dumps(bot.store.load_state(session, args.user).summary(), indent=2))
            continue
        if cmd == "/profile":
            print(json.dumps(bot.store.get_profile(args.user), indent=2))
            continue
        if cmd == "/new":
            session = bot.new_session_id()
            print(f"[new session {session}; long-term memory for '{args.user}' is kept]")
            continue
        reply = bot.handle(args.user, session, text)
        print(f"bot> {reply['text']}\n")
        if debug:
            print(json.dumps({k: reply[k] for k in ("intent", "nlu_source", "nlu", "nlu_meta", "tool_calls",
                                                    "memory_events", "validation_problems", "latency_ms")},
                             indent=2, default=str))
            print()


if __name__ == "__main__":
    main()
