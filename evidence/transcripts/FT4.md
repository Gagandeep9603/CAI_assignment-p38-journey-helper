# FT4 - L5 long-term profile memory

- **Type:** functional
- **Expected:** In a NEW session 'from home' resolves to Green Park and the plan is step-free (accessible=true)
- **Result:** PASS
- **NLU engine:** rules_fallback

**[session A] User:** save Green Park as my home

```
Saved Green Park as your home. Next time you can just say 'take me home' or 'from home'.
```
- intent: `save_place`  |  understood by: `rules_fallback`  |  latency: 863.6 ms
- tool calls: `resolve_stop({"query": "green park"})` -> ok
- memory events: saved place home = Green Park

**[session A] User:** I use a wheelchair, always step-free please

```
Got it - from now on I'll only suggest step-free routes.
```
- intent: `set_preference`  |  understood by: `gemini`  |  latency: 964.4 ms
- tool calls: none
- memory events: saved standing preferences {'accessible': True}

**[session B] User:** hello

```
Welcome back! Your saved places are home (Green Park). Where would you like to go?
```
- intent: `greeting`  |  understood by: `gemini`  |  latency: 876.1 ms
- tool calls: none
- memory events: greeted returning user with saved places

**[session B] User:** take me to Tech Park

```
Journeys from Green Park to Tech Park on Monday 07 Dec, leaving after 08:30 (fastest first):
(using your saved step-free preference)
Option 1: 08:30 -> 08:53 (23 min, 1 change, Rs 26)
  - 08:30 Metro Blue Line from Green Park towards Harbour, 1 stop -> Central Station (08:35)
  - change, 08:45 Metro Red Line from Central Station towards Airport, 2 stops -> Tech Park (08:53)
Option 2: 08:32 -> 09:17 (45 min, 2 changes, Rs 37)
  - 08:32 Metro Blue Line from Green Park towards University Gate, 1 stop -> University Gate (08:36)
  - change, 08:48 Bus 5 from University Gate towards Bus Terminus, 1 stop -> Riverfront (08:57)
  - change, 09:02 Metro Red Line from Riverfront towards Airport, 4 stops -> Tech Park (09:17)
Say 'option 2' for step-by-step details, or change the time, day, mode or preference.
Note: timetables and fares are synthetic demo data for Sahyadri City.
```
- intent: `plan_trip`  |  understood by: `gemini`  |  latency: 857.9 ms
- tool calls: `resolve_stop({"query": "Tech Park"})` -> ok; `plan_journey({"origin_id": "GRN", "destination_id": "TEC", "date": "2026-12-07", "time": "08:30", "time_type": "depart", "preference": "fastest", "modes": ["bus", "metro"], "accessible": true})` -> ok
- memory events: used saved place home = Green Park; using your saved step-free preference

**[session B] User:** from home

```
Journeys from Green Park to Tech Park on Monday 07 Dec, leaving after 08:30 (fastest first):
(using your saved step-free preference)
Option 1: 08:30 -> 08:53 (23 min, 1 change, Rs 26)
  - 08:30 Metro Blue Line from Green Park towards Harbour, 1 stop -> Central Station (08:35)
  - change, 08:45 Metro Red Line from Central Station towards Airport, 2 stops -> Tech Park (08:53)
Option 2: 08:32 -> 09:17 (45 min, 2 changes, Rs 37)
  - 08:32 Metro Blue Line from Green Park towards University Gate, 1 stop -> University Gate (08:36)
  - change, 08:48 Bus 5 from University Gate towards Bus Terminus, 1 stop -> Riverfront (08:57)
  - change, 09:02 Metro Red Line from Riverfront towards Airport, 4 stops -> Tech Park (09:17)
Say 'option 2' for step-by-step details, or change the time, day, mode or preference.
```
- intent: `modify_trip`  |  understood by: `gemini`  |  latency: 1287.6 ms
- tool calls: `plan_journey({"origin_id": "GRN", "destination_id": "TEC", "date": "2026-12-07", "time": "08:30", "time_type": "depart", "preference": "fastest", "modes": ["bus", "metro"], "accessible": true})` -> ok
- memory events: modified the current trip using conversation state; used saved place home = Green Park; using your saved step-free preference

**[session B] User:** what do you remember about me?

```
Here's what I remember about you:
- Saved places: home = Green Park
- Standing preferences: step-free routes only
- Last planned trip: Green Park to Tech Park (2 trip(s) planned so far)
```
- intent: `recall_memory`  |  understood by: `gemini`  |  latency: 901.9 ms
- tool calls: none
- memory events: read long-term profile and trip history
