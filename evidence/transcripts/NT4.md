# NT4 - Input validation: empty and over-long input

- **Type:** edge
- **Expected:** Both rejected by preprocessing (invalid_input) with guidance; no NLU or tool call
- **Result:** PASS
- **NLU engine:** preprocessing

**[session A] User:** '   '

```
Your message was empty. Where would you like to go?
```
- intent: `invalid_input`  |  understood by: `preprocessing`  |  latency: 0.0 ms
- tool calls: none
- memory events: none

**[session A] User:** xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx... (600 characters)

```
That message is too long (over 500 characters). Please keep it short, for example 'From Airport to Stadium at 9 am'.
```
- intent: `invalid_input`  |  understood by: `preprocessing`  |  latency: 0.0 ms
- tool calls: none
- memory events: none
