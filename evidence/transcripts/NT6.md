# NT6 - LLM failure: simulated Gemini outage -> rule fallback

- **Type:** negative
- **Expected:** Gemini call raises an error; router falls back to rules (nlu_source=rules_fallback) and the journey is still planned
- **Result:** PASS
- **NLU engine:** rules_fallback

**[session A] User:** from Airport to Stadium

```
Journeys from Airport to Stadium on Monday 07 Dec, leaving after 08:30 (fastest first):
Option 1: 08:34 -> 08:59 (25 min, direct, Rs 22)
  - 08:34 Metro Red Line from Airport towards Stadium, 6 stops -> Stadium (08:59)
Say 'option 1' for step-by-step details, or change the time, day, mode or preference.
Note: timetables and fares are synthetic demo data for Sahyadri City.
```
- intent: `plan_trip`  |  understood by: `rules_fallback`  |  latency: 1.1 ms
- tool calls: `resolve_stop({"query": "Airport"})` -> ok; `resolve_stop({"query": "Stadium"})` -> ok; `plan_journey({"origin_id": "AIR", "destination_id": "STA", "date": "2026-12-07", "time": "08:30", "time_type": "depart", "preference": "fastest", "modes": ["bus", "metro"], "accessible": false})` -> ok
- memory events: none
