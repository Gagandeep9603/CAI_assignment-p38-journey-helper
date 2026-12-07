# Public Transport Journey Helper (P38)

Conversational AI (S1-26_AIMLCZG521), Assignment 1, Phase I.
Project number: P = ((5162 + 5131 + 5067 + 5277) mod 50) + 1 = (20637 mod 50) + 1 = **P38**.

A multi-turn assistant that plans metro and bus journeys on a **synthetic** city network
("Sahyadri City"). It captures origin, destination and timing over several turns, calls
validated timetable tools, and remembers context within a conversation and preferences
across conversations.

| Capability | Where it is implemented |
|---|---|
| L1-L3 conversation workflow, controlled output, architecture | `src/transit_helper/dialogue/` |
| **L4 tools / function calling** - validated tool registry | `src/transit_helper/transit/tools.py` |
| **L5 memory** - session state, user profile, trip history | `src/transit_helper/memory/` |

## Architecture

![architecture](docs/diagrams/architecture_overview.png)

Each turn runs one agent loop in `dialogue/orchestrator.py`:
read memory -> preprocess input -> understand (Gemini, with rule-based fallback) ->
decide (policy) -> call a validated tool -> controlled response -> validate output ->
write memory and a JSON log record. Gemini is used **only for understanding**; every
time, line and fare in an answer comes from a tool result.

```
src/transit_helper/
  preprocessing.py        input normalisation and validation
  nlu/                    schema.py (NLU contract), gemini.py, rules.py, router.py, timeparse.py
  transit/                network.py, planner.py, tools.py (registry: resolve_stop, plan_journey, next_departures)
  memory/                 state.py (DialogueState), store.py (SQLite: sessions, turns, profiles, trip_history)
  dialogue/               orchestrator.py, policy.py, responses.py, validator.py
  cli.py, server.py, web/index.html
data/network.json         synthetic stops, lines, service patterns, fares
tests/                    unit + end-to-end tests (python -m unittest)
scripts/run_evidence.py   runs the 5 use cases + 11 tests, writes evidence/
report/build_report.py    builds the PDF report from evidence/ and team.json
```

## Prerequisites

- Python 3.10 or newer. The application uses **only the standard library**.
- Optional: a Google Gemini API key (https://aistudio.google.com/apikey). Without a key the
  bot runs with the rule-based NLU, so the demo always works offline.
- Only for regenerating diagrams/report: `pip install -r requirements.txt` and Graphviz.

## Setup

```bash
git clone <repo-url> && cd <repo>
cp .env.example .env          # then put your key in GEMINI_API_KEY (never commit .env)
python -m unittest discover -s tests -t tests    # 45 tests, should all pass
```

## Run

```bash
# command line (add --debug to see intent, tool calls and memory events per turn)
python run_cli.py --user asha
python run_cli.py --user asha --now "2026-12-07 08:30" --nlu rules --debug   # reproducible demo

# web UI at http://127.0.0.1:8000 (shows itineraries, memory panel and per-turn debug)
python run_web.py
python run_web.py --now "2026-12-07 08:30"
```

`--nlu auto` (default) uses Gemini when a key is set and falls back to rules on any error;
`--nlu rules` forces the offline engine; `--now` fixes the clock so timetable answers repeat exactly.

### Example conversation (expected input/output)

```
you> I need to get to City Hospital
bot> Where are you starting from?
you> Airport
bot> Journeys from Airport to City Hospital on Monday 07 Dec, leaving after 08:30 (fastest first):
     Option 1: 08:34 -> 09:00 (26 min, 1 change, Rs 28)
       - 08:34 Metro Red Line from Airport towards Stadium, 3 stops -> Central Station (08:48)
       - change, 08:56 Metro Blue Line from Central Station towards Harbour, 1 stop -> City Hospital (09:00)
     ...
you> what about Sunday?
bot> Journeys from Airport to City Hospital on Sunday 13 Dec, leaving after 08:30 ...
```

Other things to try: `next metro from Central Station`, `after that?`, `only blue line`,
`save Green Park as my home`, `I always need step-free routes`, `take me to Tech Park from home`,
`I must reach Airport by 9:30 tomorrow from University Gate, metro only`, `option 2`,
`what do you remember about me?`, `forget my home`, `repeat my last trip`.

## Evidence and tests

```bash
python scripts/run_evidence.py           # uses Gemini if configured, else rules
python report/build_report.py            # regenerates the PDF from the fresh evidence
```

`run_evidence.py` executes the five use cases (UC1-UC5) and 11 tests (FT1-FT5 functional,
NT1-NT6 negative/edge) against the real application with the clock fixed at Monday
2026-12-07 08:30, and writes `evidence/transcripts/*.md`, `evidence/logs/evidence_turns.jsonl`
and `evidence/test_results.json`. Re-run it after adding your Gemini key so the report shows
Gemini-mode results.

## Limitations

- Synthetic network and timetables; no live data, delays or disruptions.
- No services after midnight; journeys cannot cross into the next day.
- At most two changes per journey; walking between different stops is not modelled.
- English only. The rule-based NLU covers common phrasings; unusual wording needs Gemini.
- No booking, payment or user authentication (user id is a plain label).

## Team ownership

See `CONTRIBUTIONS.md`. Each member commits their own module so the history shows ownership.

## Submission

Tag the snapshot: `git tag assignment-1 && git push origin assignment-1`.
Report file name: `Group_[ID]_A1_PhaseI_Report.pdf`.
