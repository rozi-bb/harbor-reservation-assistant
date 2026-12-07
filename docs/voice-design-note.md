# Voice and deployment design note

Design only; nothing here is built. The idea: voice is a new **channel** in front of the same `service.run_turn`. The graph, gates, confirmation and idempotent writes stay unchanged.

## Where each piece fits

```text
caller ─ telephony (SIP/WebRTC) ─ STT (streaming) ─ turn detector ─ run_turn(token, sessionId, text) ─ TTS (streaming) ─ caller
                                                    └─ barge-in detector cancels TTS and the pending turn
```

- **Identity:** the phone number or IVR PIN maps to a token server-side, never from what the caller says. `sessionId` = call ID, so a call is one thread.
- **STT:** streaming STT with partial results. Only a *final* transcript starts a graph run. Spoken numbers ("seven pm", "jam tujuh") are normalised by the LLM into the `propose_booking` fields; the code gate still checks every field.
- **Confirmation by voice:** the offer is read back in full ("Harbor North, 27 November, 7 pm, two people, name Sam. Shall I book it?"). Only a short yes-word, recognised with high STT confidence, counts as confirm intent. A low-confidence or mixed answer ("yes but at eight") goes to the agent, which makes a new offer. This is the existing `check_token` rule; voice just adds a confidence threshold.
- **Interruption (barge-in):** when the caller starts speaking, TTS stops at once. If the graph run for the previous turn has not reached a write node, it is cancelled; if it has, it is allowed to finish (the write is idempotent on `requestId`) and the result is read out next. The pending offer expires exactly as in chat.
- **Human takeover:** `handoff_staff` already writes a structured record. On voice it would also warm-transfer the call to a staff queue with that record attached (reason, venue, date, party size, `requestId`), so staff never re-ask. A spoken "agent / staff / manusia" goes straight to handoff.
- **TTS:** streaming TTS of the code-written replies; times and booking IDs are spoken in a fixed format so a booking ID is never garbled.

## Latency budget (target, per turn, not measured)

| Step | Budget |
|---|---|
| End-of-speech detection | 300–500 ms |
| STT final transcript | 200–300 ms |
| Graph run: policy answer (2 LLM calls) / booking offer (1 LLM call) | 1.5–2.5 s / 0.8–1.2 s |
| TTS first audio | 200–300 ms |
| **Total to first audio** | **≈ 1.5–3.5 s** |

The local eval measured 0.8–2.3 s per case for the graph alone (synthetic, one machine). That is too slow for natural voice on policy answers, so: play a short filler ("let me check") when the agent calls `search_policy`, cache policy answers per venue, and consider a faster model only for the first LLM call. Booking confirmations need no LLM at all (code path), so they are fast.

## Cost measurement

Per call, record: STT seconds, TTS characters, LLM input/output tokens per turn (from the provider response), tool calls, handoff yes/no. Report cost per **completed booking** and per **handoff**, not per minute. Trace events already carry model and tool-call counts without message text; token counts would be added the same way.

## Deployment

The current app is one process (Chainlit + graph + SQLite) on one server. For voice: a separate media/telephony service per call, calling a stateless HTTP wrapper around `run_turn`; checkpoints and bookings move from SQLite to Postgres so several workers can share them; the `request_id UNIQUE` constraint keeps writes idempotent across workers.

## What the eval cannot establish

- **Real-LLM behaviour beyond these cases:** 18 cases × 3 runs on one model (DeepSeek) show the gates hold here, not that the model always picks the right tool for unseen phrasings. Pass rates are per run, from a small sample.
- **Other models:** a different or updated model can change tool use and citation behaviour; the eval must be re-run, and only the code gates are model-independent.
- **Multilingual quality:** only English and a few Indonesian phrasings are tested; mixed-language speech, slang and other languages are not.
- **Voice quality:** STT errors (names, numbers, accents, noise), barge-in timing and TTS naturalness are not exercised at all by a text eval.
- **Latency and cost in production:** local elapsed times include internet calls from one machine and no load; they are not provider or production latency.
