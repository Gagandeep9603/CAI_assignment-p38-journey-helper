# NT3 - Out-of-scope request

- **Type:** negative
- **Expected:** Classified out_of_scope; polite refusal; no tool called
- **Result:** PASS
- **NLU engine:** gemini

**[session A] User:** book me a cab to the airport

```
That's outside what I can do. I only help with journeys and departures on the Sahyadri City metro and bus network - I can't book or pay for tickets, show live vehicle positions or delays, or answer general questions.
```
- intent: `out_of_scope`  |  understood by: `gemini`  |  latency: 976.8 ms
- tool calls: none
- memory events: none
