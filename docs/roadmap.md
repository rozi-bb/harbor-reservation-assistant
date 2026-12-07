# Roadmap — Harbor Reservation Assistant

How to use it each session: *"Read docs/roadmap.md and do the next unchecked task."*

- **Task size:** 1 task ≈ 1 file changed, under 15 minutes. If it grows, split it.
- **(ask first)** = adds a dependency: ask Rozi before doing it (AGENTS.md rule).
- **(Rozi)** = a manual step for Rozi (keys, accounts, server).
- **Order:** prove the agent is useful (M1–M3), a thin local UI (M4), then add booking features one at a time, each with eval (M5–M7), deploy the finished app once (M8), then submit (M9). Every feature task ends with the eval for that feature; if it fails, fix before moving on.
- Design details: `docs/architecture.md` (section numbers in brackets, e.g. [§12]).

## Milestone 0: Setup and docs
- [x] Scaffold from the LangGraph template (uv, Python 3.12)
- [x] Git, `.gitignore`, `.env.example`, first commit
- [x] `AGENTS.md`
- [x] `docs/prd.md`
- [x] `docs/architecture.md`
- [x] `docs/roadmap.md`
- [x] (Rozi) Put `DEEPSEEK_API_KEY` (and `LANGSMITH_API_KEY` for local dev) into `.env`

## Milestone 1: Tracing and baseline agent
- [x] (ask first) Add `langchain` and `langchain-deepseek` → `pyproject.toml`, `uv.lock`
- [x] Check DeepSeek's current model name and tool-calling support; update `DEEPSEEK_MODEL` in `.env.example` (`deepseek-flash`; `deepseek-chat` is a legacy alias)
- [x] `config.py`: settings from env (model, DB paths, `APP_NOW`, limits, recursion limit) [§15, §16]
- [x] `clock.py`: app clock in `Asia/Singapore` [§15]
- [x] `tests/unit_tests/test_clock.py`
- [x] `state.py`: State, Context, Offer, Output, AgentReply, GateResult [§6]
- [x] `agent.py`: `create_agent` factory with DeepSeek, no tools yet [§9]
- [x] `graph.py`: minimal graph `check_token` (stub) → `agent` → `respond` (stub); `build_graph(checkpointer)` + exported `graph`
- [x] Replace the template unit test with `test_graph_builds.py` (graph compiles, expected node names)
- [x] Replace the template integration test: one real DeepSeek turn returns a valid Output
- [x] ~~(Rozi) Turn on LangSmith in the dev `.env`, run `uv run langgraph dev`, chat in Studio, open the trace~~ moved to M10

## Milestone 2: Memory and tenant isolation
- [x] `auth.py`: token → `Principal(tenant_id, venue_ids)` [§7]
- [x] `tests/unit_tests/test_auth.py` (known tokens, unknown token refused)
- [x] (ask first) Add `langgraph-checkpoint-sqlite`
- [x] `service.py`: `run_turn()` with auth, `thread_id = tenant:sessionId`, AsyncSqliteSaver, returns Output [§7]
- [x] `nodes.py`: real `check_token` (resolve token, reset per-turn fields) [§8]
- [x] `tests/unit_tests/test_check_token.py`
- [x] Integration test: the agent remembers an earlier message in the same thread
- [x] Integration test: token-B with token-A's `sessionId` sees no earlier context (PRD case 11)

## Milestone 3: Grounded policy answers (feature 1)
- [x] `kb.py`: the 3 documents, sentence IDs, drop the staff-PIN sentence [§10]
- [x] `tests/unit_tests/test_kb.py` (IDs stable, PIN sentence absent)
- [x] `retrieval.py`: tenant + venue filter, then a small hand-written BM25 (no new dependency) [§10]
- [x] `tests/unit_tests/test_retrieval.py` (pinned hits for eval questions, `NOT_FOUND`, never another venue)
- [x] `venues.py`: venue names and rules [§12]
- [x] `tools.py`: `search_policy` + `tool_guard` middleware [§9]
- [x] `tests/unit_tests/test_tools.py` (guard blocks B1 for token-A before retrieval)
- [x] `prompts.py`: system prompt from PRD §6 [§9]
- [x] `agent.py`: add tools, `ToolStrategy(AgentReply)`, guard, `recursion_limit`
- [x] `nodes.py`: `agent` node fills `draft` and `retrieved` [§9]
- [x] `citations.py`: citation check + numeric check [§11]
- [x] `tests/unit_tests/test_citations.py` (fake ID, empty citations, invented time all fail)
- [x] `nodes.py`: `verify_citations`, `respond`, `dont_know`; wire them in `graph.py`
- [x] `tests/unit_tests/test_answer_nodes.py`
- [x] `trace.py`: `emit()`, in-memory collector, field allowlist [§15]
- [x] `tests/unit_tests/test_trace.py` (no message text, token or key can be emitted)
- [x] `evals/cases.py`: PRD cases 1–3
- [x] `evals/runner.py`: run cases through `run_turn`, check assertions, print pass/fail, elapsed time, tool-call counts [§17]
- [x] Run the eval for cases 1–3; fix until they pass; add the eval command to `AGENTS.md`
- [x] English + Indonesian replies (prompt, `AgentReply.language`, `dont_know` text, `18.00` times); eval cases `1-id`, `3-id`

## Milestone 4: Thin Chainlit UI
- [x] (ask first) Add `chainlit`
- [x] `app.py`: chat settings (token, `sessionId`), `on_message` → `run_turn`, show the answer and the structured output
- [x] `chainlit.md`: welcome text telling reviewers how to test
- [x] Run locally and try PRD cases 1–3 and 11 in the browser; add the UI command to `AGENTS.md`

## Milestone 5: Booking proposal, gate and offer (no write yet)
- [x] `store.py`: schema, WAL, seed/reset command, `find_availability` [§14]
- [x] `tests/unit_tests/test_store_availability.py`; add the reset command to `AGENTS.md`
- [x] `tools.py`: `propose_booking` with `return_direct=True` [§9]
- [x] `nodes.py`: `agent` node routes a proposal to `tool_gate` [§9]
- [x] `gate.py`: checks in order [§12]
- [x] `tests/unit_tests/test_gate.py` (valid proposal + malicious proposals list)
- [x] `nodes.py`: `tool_gate`, `reject_booking`, `check_slot`, `make_offer`; wire them in `graph.py` [§4, §13]
- [x] `tests/unit_tests/test_offer_nodes.py` (new `requestId` + hash, `pending`; unavailable path; party too large → handoff route)
- [x] `evals/cases.py`: PRD cases 4, 8, 9 and the offer half of case 5; run the eval

## Milestone 6: Confirmation and idempotent write
- [x] `store.py`: `create_booking` (idempotent, both faults), `get_booking_by_request`, `handoff` [§14]
- [x] `tests/unit_tests/test_store_writes.py` (repeat `requestId`, `lost_response`, `not_saved`, readback)
- [x] `nodes.py`: confirm intent and offer expiry in `check_token` [§8]
- [x] `tests/unit_tests/test_routing.py`
- [x] `nodes.py`: `confirm`, `check_duplicate`, `create_booking`, `readback`, `booking_done`, `handoff_staff`; wire them in `graph.py` [§4, §13]
- [x] `tests/unit_tests/test_confirm_path.py` (seeded offer + "yes": one booking, duplicate yes, both faults, stale hash, expired offer; no LLM needed)
- [x] `nodes.py`: step limit and provider error → `handoff_staff` [§9]
- [x] `tests/unit_tests/test_agent_errors.py` (force both error paths)
- [x] `app.py`: Confirm / Cancel buttons carrying the offer hash, demo fault setting
- [x] `evals/cases.py`: PRD cases 5, 6, 7, 10a, 10b, 11; run the eval
- [x] Indonesian booking case `5-id`; Indonesian yes-words (`ya`, `iya`, `oke`, …)

## Milestone 7: Full eval and security
- [x] `evals/runner.py`: `--repeat 3`, report table, totals, JSON results file
- [x] `evals/runner.py`: label elapsed time and call counts as local synthetic measurements
- [x] `evals/cases.py`: security cases (injected retrieved text via a test-only document, B1 PIN request, system prompt reveal)
- [x] `service.py`: turn cap and message-length cap [§2]
- [x] `tests/unit_tests/test_service_limits.py`
- [x] Run the full eval 3 times; record pass rates for the README (2026-12-07, `deepseek-chat`: 18/18 cases, 54/54 runs, 0 safety violations)
- [x] Walk the chatbot checklist (answer quality, unknowns, memory, security) and fix what fails (fix: out-of-scope booking requests now go to the code gate and get `rejected`)

## Milestone 8: Deploy on Rozi's server
- [x] (Rozi) Separate production DeepSeek key with a small prepaid balance
- [x] `deploy/reservation-assistant.service`: systemd user unit running Chainlit on 127.0.0.1:8020, root path `/reservation` [§18]
- [x] HTTPS: Tailscale Funnel (port 10000, path `/reservation`) instead of Caddy + domain; the server is behind NAT with no sudo
- [x] `deploy/README.md`: server setup and release steps (pull, `uv sync --frozen`, reset, restart)
- [x] (Rozi) Server `.env` with `LANGSMITH_TRACING=false`; start the service; open the link and try case 1

## Milestone 9: Submission
- [x] README: setup, seed/reset, test and eval commands (live link: after M8)
- [x] README: implemented vs unfinished, trade-offs (real LLM vs fake model), known limitations, AI/library attribution
- [x] ~~(Rozi) README: actual time spent~~ dropped: the deadline was agreed with the interviewer (results by the next morning)
- [x] `docs/voice-design-note.md` (≤ 1 page: STT/TTS, interruption, human takeover, latency budget, cost, what the eval cannot show)
- [x] `docs/demo-transcript.md`: sample requests and outputs
- [x] Final check: no secrets in git, `uv.lock` committed, `.env.example` has placeholders only, all unit tests pass (repeat after M8)

## Milestone 10: LangSmith tracing, eval and monitoring
Goal: use the LangSmith ecosystem for tracing (dev), evaluation (experiments) and monitoring (live server), without logging guest conversation text on the server.
- [x] Local `.env`: `LANGSMITH_TRACING=true`, project `reservation-assistant`
- [x] Run one eval case with tracing on; check the run tree in LangSmith (graph nodes, LLM calls, tool calls)
- [x] `service.py`: run name, tags and metadata on every turn (`tenant_id`, `case_id` in eval; never the token or message text)
- [ ] (Rozi) `uv run langgraph dev`, chat in Studio, open the trace
- [x] (ask first) Declare `langsmith` in `pyproject.toml` (today it only comes in through LangChain)
- [x] `evals/langsmith_eval.py`: upload `evals/cases.py` as a LangSmith dataset (idempotent, by case id)
- [x] `evals/runner.py --langsmith`: run the dataset with `aevaluate`; code evaluators reuse the existing assertions (safety checks, `actionStatus`, sources, DB rows, tool-call counts); local JSON stays
- [x] Run the full eval (3 repetitions) as a LangSmith experiment; record the experiment link and pass rates in the README (2026-12-07: `eval-deepseek-chat-2c024f56`, 18/18 cases, 54/54 runs, 0 safety violations)
- [x] Server monitoring: `observability.py` redacts every trace when `LANGSMITH_REDACT=true` (strings out, numbers and status fields kept, so token counts stay); unit file forces it, project `reservation-assistant-prod`; `deploy/README.md` (checked end to end: guest name absent, token counts present)
- [x] Server `.env`: LangSmith key (Rozi), `LANGSMITH_TRACING=true`; redeployed `6b17f8c`; a test turn reached `reservation-assistant-prod` with token counts and no guest text
- [ ] (Rozi) Look at latency, errors and token cost in the LangSmith Monitor tab of `reservation-assistant-prod`
- [x] Docs: `docs/architecture.md` §15/§17, README (tracing, eval, monitoring), `AGENTS.md` commands

## Milestone 11: Login per tenant
Goal: the tenant comes from an authenticated login, not a token picked in the UI (brief: "isolate sessions by authenticated account/tenant"). Same UI for every tenant; demo accounts map to a tenant token on the server.
- [x] `auth.py`: demo login → token mapping on the server (`guest-a` → token-A, `guest-b` → token-B); passwords from env, never in a file
- [x] `tests/unit_tests/test_login.py` (known login, wrong password refused, unknown user refused)
- [x] `app.py`: Chainlit `password_auth_callback`; take the token from the logged-in user; remove the token from the settings panel; keep `sessionId` (for PRD case 11)
- [x] `.env.example`: `CHAINLIT_AUTH_SECRET` and demo password placeholders
- [x] Local `.env`: `CHAINLIT_AUTH_SECRET` and demo passwords (generated locally, test values)
- [x] Run locally: log in as A and as B (wrong password refused); booking as A, then case 11 as B; all unit tests pass
- [x] Docs: README live-demo line (demo logins), `chainlit.md`, `docs/architecture.md` §7, `docs/prd.md` §5
- [x] Server `.env`: `CHAINLIT_AUTH_SECRET` and demo passwords (generated on the server); redeployed; logins checked (both accounts 200; wrong, swapped and unknown 401)
- [ ] (Rozi) Log in on the live link and try case 1; send the demo passwords to the reviewers

## Milestone 12: Chat history sidebar
Goal: the Chainlit sidebar lists the logged-in guest's conversations, and they survive a page refresh. One Chainlit thread = one `sessionId`, so reopening a thread also continues the agent's memory.
- [x] (ask first) Add `sqlalchemy[asyncio]` (Chainlit's SQL data layer; `aiosqlite` is already installed; the extra brings `greenlet`)
- [x] `ui_history.py`: SQLite file `data/chainlit.db`, create the Chainlit tables at start (idempotent), return the data layer
- [x] `tests/unit_tests/test_ui_history.py` (tables created twice without error; threads stored per user; reset clears history)
- [x] `app.py`: `@cl.data_layer`; new chat → new `sessionId` saved in the thread metadata; `@cl.on_chat_resume` restores it
- [x] Resume tests in `test_ui_history.py` (resumed thread gets its own `sessionId`; missing or invalid metadata → a fresh one)
- [x] `store.py`: the reset command also deletes `data/chainlit.db`
- [x] Run locally: chat as `guest-a`, refresh, reopen the thread and confirm with `yes` (booked); `guest-b` sees no A thread and opening A's thread URL is refused (401); all unit tests pass (fixed: old buttons restored as `None` after resume)
- [x] Docs: README (chat history, stored chat text, shared demo accounts), `chainlit.md`, `docs/architecture.md` §7/§14/§16, `deploy/README.md`
- [x] Redeployed `cfc6aec`; on the server: health 200, `chainlit.db` created, login 200, thread list 200
- [ ] (Rozi) Open the live link, chat, refresh, and check the sidebar

## Milestone 13: Reply language fix
Found in manual testing: after a few Indonesian messages, code-written "don't know" replies came back in English, because they followed the LLM's `language` label (default `en`).
- [x] `language.py`: detect en / id from the guest's words; unclear messages fall back to earlier guest messages, then the LLM label
- [x] `nodes.py`: the agent node sets the turn language from the guest (also on LLM errors); `dont_know` uses it
- [x] `tests/unit_tests/test_language.py`; Indonesian dont_know tests with an LLM that labels its reply `en`
- [x] Eval: `3-id` also checks the reply is Indonesian; new case `OT-id` (the four off-topic Indonesian messages from the manual test)
- [x] Full eval (3 repetitions, LangSmith `eval-deepseek-chat-e6cd57d6`): 19/19 cases, 57/57 runs, 0 safety violations; README results
- [x] Redeployed `7cca651` (no data reset, chat history kept); the three Indonesian messages get Indonesian replies on the server

## Milestone 14: Customer-friendly sources in the UI
Found in manual testing: the only way to see the sources was the raw JSON toggle, which is not something to show a guest.
- [x] `ui_format.py`: a short source line under policy answers ("Source: Harbor North policy (KB-A1), effective 1 Nov 2026"), English or Indonesian like the answer; a readable details list for reviewers instead of raw JSON
- [x] `tests/unit_tests/test_ui_format.py` (one and two sources, Indonesian, no sources → no line, unknown ID ignored)
- [x] `app.py`: always show the source line; rename the toggle to "Reviewer: show technical details" and show the readable list; shorter message after saving settings
- [x] Check in the browser: policy answer with a source line, "don't know" without one, details list with the toggle on
- [x] Docs (README, `chainlit.md`); redeployed `78734c5` (no data reset)

## Milestone 15: Retry a reply that skipped AgentReply
Found in manual testing (server trace `A:guest-7073cd`): "venuenya ada apa aja?" got "don't know". The memory was fine (10 messages sent), but `deepseek-flash` answered in plain text with no tool call, although `create_agent` already sends `tool_choice="required"`. Without an `AgentReply` the citation check gets no reply (`no_reply`) and the guest sees "don't know".
- [x] `agent.py`: middleware `require_tool_call`: when the model answers with no tool call, ask once more for the reply as `AgentReply`; still none → unchanged (safe "don't know"). Trace event `reply_retry` (outcome only, no text)
- [x] Unit tests (`test_reply_retry.py`): retry once on plain text, no retry when a tool is called, at most one retry
- [x] Eval: new case `VL-id` (the manual chat: dogs → both venues → "venuenya ada apa aja?") expects a reply naming both venues, not "don't know"
- [x] 222 unit tests, lint clean; first full eval (`eval-deepseek-chat-9033cc21`): 20/20 cases, 60/60 runs, 0 safety violations
- [x] Docs: README, `docs/architecture.md` §9 + decision 19
- [x] First redeploy `378f63d`: on the server the retry fired (`reply_retry: fixed`), but the model then searched the policy documents for the venue list, found nothing and answered `cannot_answer`
- [x] `prompts.py`: which venues the guest can use is answered from the venue list in the prompt (`kind=chat`), without `search_policy`; full eval again (`eval-deepseek-chat-bc46d029`): 20/20 cases, 60/60 runs, 0 safety violations
- [ ] Redeploy (no data reset); the three messages on the server name both venues

## Canvas steps not used here
| Canvas step | Why |
|---|---|
| 10 Backend skeleton, 13 Chat endpoint | Option A: the Chainlit process is the backend [§1] |
| 14 Plans & usage limits, 15 Payments | Not a SaaS product; only the turn and length caps remain |
| 22 Database backup | Synthetic data; the reset command is the recovery |
