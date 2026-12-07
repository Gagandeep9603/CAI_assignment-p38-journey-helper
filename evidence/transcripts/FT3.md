# FT3 - L4 next_departures + L5 follow-up

- **Type:** functional
- **Expected:** Second list starts after the last time of the first list; third list contains only BLUE
- **Result:** PASS
- **NLU engine:** gemini

**[session A] User:** When is the next metro from Central Station?

```
Next departures (metro) from Central Station after 08:30 on Monday 07 Dec:
  - 08:32  Metro Red Line towards Stadium
  - 08:34  Metro Blue Line towards University Gate
  - 08:35  Metro Blue Line towards Harbour
Say 'after that?' for later departures.
Note: timetables and fares are synthetic demo data for Sahyadri City.
```
- intent: `next_departures`  |  understood by: `gemini`  |  latency: 898.6 ms
- tool calls: `resolve_stop({"query": "Central Station"})` -> ok; `next_departures({"stop_id": "CEN", "date": "2026-12-07", "time": "08:30", "mode": "metro", "count": 3})` -> ok
- memory events: none

**[session A] User:** after that?

```
Next departures (metro) from Central Station after 08:36 on Monday 07 Dec:
  - 08:37  Metro Red Line towards Airport
  - 08:40  Metro Red Line towards Stadium
  - 08:41  Metro Blue Line towards University Gate
Say 'after that?' for later departures.
```
- intent: `next_departures`  |  understood by: `gemini`  |  latency: 1252.2 ms
- tool calls: `next_departures({"stop_id": "CEN", "date": "2026-12-07", "time": "08:36", "mode": "metro", "count": 3})` -> ok
- memory events: continued departures list for Central Station after 08:35

**[session A] User:** only blue line

```
Next departures (Metro Blue Line) from Central Station after 08:42 on Monday 07 Dec:
  - 08:42  Metro Blue Line towards Harbour
  - 08:48  Metro Blue Line towards University Gate
  - 08:49  Metro Blue Line towards Harbour
Say 'after that?' for later departures.
```
- intent: `next_departures`  |  understood by: `gemini`  |  latency: 998.8 ms
- tool calls: `next_departures({"stop_id": "CEN", "date": "2026-12-07", "time": "08:42", "line_id": "BLUE", "count": 3})` -> ok
- memory events: continued departures list for Central Station after 08:41
