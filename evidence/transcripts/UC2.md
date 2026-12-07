# UC2 - Changing the plan using conversation context

- **Goal:** Re-plan the same trip for a new time, day and preference without repeating stops
- **Lessons:** L5, L4
- **NLU engine:** gemini+rules-fallback
- **Clock:** Monday 2026-12-07 08:30

**[session A] User:** From Airport to City Hospital

```
Journeys from Airport to City Hospital on Monday 07 Dec, leaving after 08:30 (fastest first):
Option 1: 08:34 -> 09:00 (26 min, 1 change, Rs 28)
  - 08:34 Metro Red Line from Airport towards Stadium, 3 stops -> Central Station (08:48)
  - change, 08:56 Metro Blue Line from Central Station towards Harbour, 1 stop -> City Hospital (09:00)
Option 2: 08:34 -> 09:15 (41 min, 1 change, Rs 25)
  - 08:34 Metro Red Line from Airport towards Stadium, 4 stops -> Old Market (08:51)
  - change, 09:07 Bus 10 from Old Market towards Hill Top, 1 stop -> City Hospital (09:15)
Say 'option 2' for step-by-step details, or change the time, day, mode or preference.
Note: timetables and fares are synthetic demo data for Sahyadri City.
```
- intent: `plan_trip`  |  understood by: `gemini`  |  latency: 815.2 ms
- tool calls: `resolve_stop({"query": "Airport"})` -> ok; `resolve_stop({"query": "City Hospital"})` -> ok; `plan_journey({"origin_id": "AIR", "destination_id": "HOS", "date": "2026-12-07", "time": "08:30", "time_type": "depart", "preference": "fastest", "modes": ["bus", "metro"], "accessible": false})` -> ok
- memory events: none

**[session A] User:** what about if I leave at 6 pm?

```
Journeys from Airport to City Hospital on Monday 07 Dec, leaving after 18:00 (fastest first):
Option 1: 18:02 -> 18:27 (25 min, 1 change, Rs 28)
  - 18:02 Metro Red Line from Airport towards Stadium, 3 stops -> Central Station (18:16)
  - change, 18:23 Metro Blue Line from Central Station towards Harbour, 1 stop -> City Hospital (18:27)
Option 2: 18:02 -> 18:45 (43 min, 1 change, Rs 25)
  - 18:02 Metro Red Line from Airport towards Stadium, 4 stops -> Old Market (18:19)
  - change, 18:37 Bus 10 from Old Market towards Hill Top, 1 stop -> City Hospital (18:45)
Say 'option 2' for step-by-step details, or change the time, day, mode or preference.
```
- intent: `modify_trip`  |  understood by: `gemini`  |  latency: 1037.8 ms
- tool calls: `plan_journey({"origin_id": "AIR", "destination_id": "HOS", "date": "2026-12-07", "time": "18:00", "time_type": "depart", "preference": "fastest", "modes": ["bus", "metro"], "accessible": false})` -> ok
- memory events: modified the current trip using conversation state

**[session A] User:** and on Sunday?

```
Journeys from Airport to City Hospital on Sunday 13 Dec, leaving after 18:00 (fastest first):
Option 1: 18:00 -> 18:25 (25 min, 1 change, Rs 28)
  - 18:00 Metro Red Line from Airport towards Stadium, 3 stops -> Central Station (18:14)
  - change, 18:21 Metro Blue Line from Central Station towards Harbour, 1 stop -> City Hospital (18:25)
Option 2: 18:00 -> 18:45 (45 min, 1 change, Rs 25)
  - 18:00 Metro Red Line from Airport towards Stadium, 4 stops -> Old Market (18:17)
  - change, 18:37 Bus 10 from Old Market towards Hill Top, 1 stop -> City Hospital (18:45)
Say 'option 2' for step-by-step details, or change the time, day, mode or preference.
```
- intent: `modify_trip`  |  understood by: `gemini`  |  latency: 1001.9 ms
- tool calls: `plan_journey({"origin_id": "AIR", "destination_id": "HOS", "date": "2026-12-13", "time": "18:00", "time_type": "depart", "preference": "fastest", "modes": ["bus", "metro"], "accessible": false})` -> ok
- memory events: modified the current trip using conversation state

**[session A] User:** fewest changes please

```
Journeys from Airport to City Hospital on Sunday 13 Dec, leaving after 18:00 (fewest changes first):
Option 1: 18:00 -> 18:25 (25 min, 1 change, Rs 28)
  - 18:00 Metro Red Line from Airport towards Stadium, 3 stops -> Central Station (18:14)
  - change, 18:21 Metro Blue Line from Central Station towards Harbour, 1 stop -> City Hospital (18:25)
Option 2: 18:00 -> 18:45 (45 min, 1 change, Rs 25)
  - 18:00 Metro Red Line from Airport towards Stadium, 4 stops -> Old Market (18:17)
  - change, 18:37 Bus 10 from Old Market towards Hill Top, 1 stop -> City Hospital (18:45)
Say 'option 2' for step-by-step details, or change the time, day, mode or preference.
```
- intent: `modify_trip`  |  understood by: `gemini`  |  latency: 1190.0 ms
- tool calls: `plan_journey({"origin_id": "AIR", "destination_id": "HOS", "date": "2026-12-13", "time": "18:00", "time_type": "depart", "preference": "fewest_transfers", "modes": ["bus", "metro"], "accessible": false})` -> ok
- memory events: modified the current trip using conversation state

**[session A] User:** option 1

```
Option 1 step by step:
  18:00  Board Metro Red Line at Airport (towards Stadium).
  18:14  Get off at Central Station after 3 stops. Fare Rs 16.
  Walk to the Metro Blue Line platform at Central Station (allow a few minutes).
  18:21  Board Metro Blue Line at Central Station (towards Harbour).
  18:25  Get off at City Hospital after 1 stop. Fare Rs 12.
Total: 25 min, Rs 28.
```
- intent: `select_option`  |  understood by: `gemini`  |  latency: 1437.7 ms
- tool calls: none
- memory events: none
