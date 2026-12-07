# NT2 - Tool returns no result: no late-night service

- **Type:** negative
- **Expected:** plan_journey returns no_route / no_service_time; the bot explains and gives the first service time
- **Result:** PASS
- **NLU engine:** gemini

**[session A] User:** from Hill Top to Airport at 23:50

```
I couldn't find a journey from Hill Top to Airport: no service can complete this journey at the requested time. The last connections have already left; the first service from Hill Top that day is at 06:00. Try a different time or another day.
Note: timetables and fares are synthetic demo data for Sahyadri City.
```
- intent: `plan_trip`  |  understood by: `gemini`  |  latency: 1209.7 ms
- tool calls: `resolve_stop({"query": "Hill Top"})` -> ok; `resolve_stop({"query": "Airport"})` -> ok; `plan_journey({"origin_id": "HIL", "destination_id": "AIR", "date": "2026-12-07", "time": "23:50", "time_type": "depart", "preference": "fastest", "modes": ["bus", "metro"], "accessible": false})` -> ok
- memory events: none
