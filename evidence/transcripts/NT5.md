# NT5 - Ambiguous stop clarification across turns

- **Type:** edge
- **Expected:** Bot asks Green Park or Tech Park; 'the first one' selects Green Park and plans GRN->HAR
- **Result:** PASS
- **NLU engine:** rules_fallback

**[session A] User:** from park to Harbour

```
'Park' matches more than one stop. Did you mean Green Park or Tech Park?
```
- intent: `plan_trip`  |  understood by: `rules_fallback`  |  latency: 937.3 ms
- tool calls: `resolve_stop({"query": "park"})` -> ok; `resolve_stop({"query": "Harbour"})` -> ok
- memory events: none

**[session A] User:** the first one

```
Journeys from Green Park to Harbour on Monday 07 Dec, leaving after 08:30 (fastest first):
Option 1: 08:30 -> 08:50 (20 min, direct, Rs 18)
  - 08:30 Metro Blue Line from Green Park towards Harbour, 4 stops -> Harbour (08:50)
Say 'option 1' for step-by-step details, or change the time, day, mode or preference.
Note: timetables and fares are synthetic demo data for Sahyadri City.
```
- intent: `provide_info`  |  understood by: `gemini`  |  latency: 847.3 ms
- tool calls: `resolve_stop({"query": "Green Park"})` -> ok; `plan_journey({"origin_id": "GRN", "destination_id": "HAR", "date": "2026-12-07", "time": "08:30", "time_type": "depart", "preference": "fastest", "modes": ["bus", "metro"], "accessible": false})` -> ok
- memory events: none
