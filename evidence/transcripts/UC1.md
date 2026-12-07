# UC1 - Multi-turn slot filling for a new journey

- **Goal:** Plan a journey when the user gives the destination first and the origin later
- **Lessons:** L1-L3, L4, L5
- **NLU engine:** gemini+rules-fallback
- **Clock:** Monday 2026-12-07 08:30

**[session A] User:** I need to get to City Hospital

```
Where are you starting from?
```
- intent: `plan_trip`  |  understood by: `gemini`  |  latency: 995.4 ms
- tool calls: `resolve_stop({"query": "City Hospital"})` -> ok
- memory events: none

**[session A] User:** Airport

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
- intent: `modify_trip`  |  understood by: `gemini`  |  latency: 1170.2 ms
- tool calls: `resolve_stop({"query": "Airport"})` -> ok; `plan_journey({"origin_id": "AIR", "destination_id": "HOS", "date": "2026-12-07", "time": "08:30", "time_type": "depart", "preference": "fastest", "modes": ["bus", "metro"], "accessible": false})` -> ok
- memory events: modified the current trip using conversation state
