# Contribution matrix

This matrix records the four members' responsibilities, implementation files, repository evidence, and video segments for Assignment 1 Phase I. The report's contribution matrix is generated from `team.json`; keep the details consistent.

| Member | BITS ID | Technical responsibility | Source files | Tests completed | Commit evidence | Video timestamp | Demonstration |
|---|---|---|---|---|---|---|---|
| Banisetti Venkata Durga Prasad | 2025AA05162 | Dialogue orchestration, decision policy, response control, and output validation (L1-L3) | `src/transit_helper/dialogue/orchestrator.py`, `policy.py`, `responses.py`, `validator.py`; `tests/test_dialogue.py` | Done | `6e5ecf2` | 6:45-8:57 | Agent loop, UC1 slot filling, NT3 out-of-scope handling |
| Rishikesh K Nair | 2025AB05131 | Input preprocessing and NLU: Gemini, rules, fallback routing, schema validation, and time/date parsing | `src/transit_helper/preprocessing.py`, `src/transit_helper/nlu/`; `tests/test_nlu.py` | Done | `40e13fa` | 8:57-15:20 | Gemini JSON versus rules, NT4 invalid input, NT6 fallback |
| Gagandeep Singh Bhatia | 2025AA05067 | Transit data, journey planner, and validated tool registry (L4) | `data/network.json`, `src/transit_helper/transit/network.py`, `planner.py`, `tools.py`; `tests/test_tools_planner.py` | Done | `7853811` | 0:00-6:45; 18:40-21:30 | Tool registry and planner, UC5 arrive-by, NT1/NT2 tool failure paths |
| Manduru Sujitha Sree | 2025AA05277 | SQLite memory (L5), CLI and web interface, and evidence runner | `src/transit_helper/memory/state.py`, `store.py`, `src/transit_helper/cli.py`, `server.py`, `web/index.html`, `scripts/run_evidence.py`; `tests/test_memory.py` | Done | `2940cb6` | 15:20-18:40 | UC4 cross-session memory, UC2/UC3 context, web UI debug panel |

## Technical challenges described for the report

- **Banisetti Venkata Durga Prasad:** Maintain a coherent trip as origin, destination, and follow-up details arrive across turns. The policy tracks missing slots, merges details into dialogue state, and asks for clarification when a stop is missing or ambiguous.
- **Rishikesh K Nair:** Interpret different date/time phrasing while keeping NLU output predictable and handling Gemini failures. Gemini and the rules parser share a validated schema; the router falls back to rules on Gemini errors.
- **Gagandeep Singh Bhatia:** For an arrive-by request such as reaching Airport by 09:30, find the latest feasible first departure while preserving scheduled connections. `JourneyPlanner.latest_for_arrival` checks first-leg departures latest-first, simulates the complete path with the 4-minute transfer buffer, and returns only a journey that meets the deadline; UC5/FT5 exercise this behavior.
- **Manduru Sujitha Sree:** Preserve trip context within a conversation and reusable places/preferences across sessions. SQLite stores session state, turn history, profiles, and trip history separately; the web interface exposes relevant state.

The report contains the group's AI-use disclosure. Each member should confirm that it accurately describes the tools and assistance used for their own work before submission.
