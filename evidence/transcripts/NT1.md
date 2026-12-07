# NT1 - Tool failure path: unknown stop

- **Type:** negative
- **Expected:** resolve_stop returns not_found; the bot says the stop is unknown and lists known stops; plan_journey is NOT called
- **Result:** PASS
- **NLU engine:** gemini

**[session A] User:** take me to Gotham Tower

```
I couldn't find a stop called 'Gotham Tower' on this network. Known stops are: Airport, Bus Terminus, Central Station, City Hospital, Green Park, Harbour, Hill Top, Industrial Estate, Lake View, Mall Road, Old Market, Railway Colony, Riverfront, Stadium, Tech Park, University Gate.
```
- intent: `plan_trip`  |  understood by: `gemini`  |  latency: 990.8 ms
- tool calls: `resolve_stop({"query": "Gotham Tower"})` -> ok
- memory events: none
