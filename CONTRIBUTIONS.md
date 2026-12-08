# Contribution matrix (fill in before submission)

The code is split into four modules with clear interfaces so each member owns, commits,
explains and demonstrates their own part. Update `team.json` with the same details;
the report is generated from it.

| Member | BITS ID | Technical responsibility | Source files / functions | Tests | Cross-module review | Commit IDs | Video timestamp |
|---|---|---|---|---|---|---|---|
| Banisetti Venkata Durga Prasad | 2025AA05162 | Agent loop, decision policy, response control, output validation (L1-L3) | `dialogue/orchestrator.py` (`Orchestrator.handle`), `dialogue/policy.py` (`DialoguePolicy`), `dialogue/responses.py`, `dialogue/validator.py` | `tests/test_dialogue.py` | NLU contract (Member 2) | `6e5ecf2` | [mm:ss-mm:ss] |
| Rishikesh K Nair | 2025AB05131 | Preprocessing and NLU: Gemini, rules, fallback router, schema, time parsing | `preprocessing.py`, `nlu/gemini.py` (`GeminiNLU.parse`), `nlu/rules.py` (`RuleNLU.parse`), `nlu/router.py`, `nlu/schema.py` (`validate_nlu`), `nlu/timeparse.py` | `tests/test_nlu.py` | Tool schemas (Member 3) | `40e13fa` | [mm:ss-mm:ss] |
| Gagandeep Singh Bhatia | 2025AA05067 | Transit data, journey planner, validated tool registry (L4) | `data/network.json`, `transit/network.py`, `transit/planner.py` (`JourneyPlanner.plan`), `transit/tools.py` (`ToolRegistry.call/validate`) | `tests/test_tools_planner.py` | Memory schema (Member 4) | `7853811` | [mm:ss-mm:ss] |
| Manduru Sujitha Sree | 2025AA05277 | Memory (L5), CLI and web interface, evidence runner | `memory/state.py`, `memory/store.py` (`MemoryStore`), `cli.py`, `server.py`, `web/index.html`, `scripts/run_evidence.py` | `tests/test_memory.py` | State updates in policy (Member 1) | `2940cb6` | [mm:ss-mm:ss] |


For each member also record one technical challenge and how it was resolved, and an
individual AI-use declaration.
