# UC5 - Arrive-by planning with a mode constraint

- **Goal:** Find the latest metro-only journey that arrives before a deadline tomorrow
- **Lessons:** L4
- **NLU engine:** gemini+rules-fallback
- **Clock:** Monday 2026-12-07 08:30

**[session A] User:** I must reach Airport by 9:30 am tomorrow from University Gate, metro only

```
Journeys from University Gate to Airport on Tuesday 08 Dec, arriving by 09:30 (fastest first):
Option 1: 08:54 -> 09:23 (29 min, 1 change, Rs 30)
  - 08:54 Metro Blue Line from University Gate towards Harbour, 2 stops -> Central Station (09:03)
  - change, 09:09 Metro Red Line from Central Station towards Airport, 3 stops -> Airport (09:23)
Say 'option 1' for step-by-step details, or change the time, day, mode or preference.
Note: timetables and fares are synthetic demo data for Sahyadri City.
```
- intent: `plan_trip`  |  understood by: `gemini`  |  latency: 993.0 ms
- tool calls: `resolve_stop({"query": "University Gate"})` -> ok; `resolve_stop({"query": "Airport"})` -> ok; `plan_journey({"origin_id": "UNI", "destination_id": "AIR", "date": "2026-12-08", "time": "09:30", "time_type": "arrive", "preference": "fastest", "modes": ["metro"], "accessible": false})` -> ok
- memory events: none

**[session A] User:** option 1

```
Option 1 step by step:
  08:54  Board Metro Blue Line at University Gate (towards Harbour).
  09:03  Get off at Central Station after 2 stops. Fare Rs 14.
  Walk to the Metro Red Line platform at Central Station (allow a few minutes).
  09:09  Board Metro Red Line at Central Station (towards Airport).
  09:23  Get off at Airport after 3 stops. Fare Rs 16.
Total: 29 min, Rs 30.
```
- intent: `select_option`  |  understood by: `gemini`  |  latency: 1134.3 ms
- tool calls: none
- memory events: none
