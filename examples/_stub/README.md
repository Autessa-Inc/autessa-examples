# Mock mode: the local stub

Every example can run without real keys. The stub is a small local server that answers like the
Autessa API and the Anthropic Messages API, using the documented response shapes. Nothing leaves your
machine. It needs only Python 3.10+ (standard library, no installs).

## Run an example in mock mode

From an example's folder:

```bash
python ../_stub/mockrun.py --expect "POST /clients/aaf/inspect" -- python agent.py
```

`mockrun.py` does the following:

1. It starts the stub on a free port.
2. It sets `AUTESSA_MOCK=1`, `AUTESSA_BASE_URL` and `ANTHROPIC_BASE_URL` to the stub, with placeholder keys and a placeholder `AUTESSA_FIREWALL_ID`.
3. It runs your command.
4. It prints every request the stub saw, and fails if an `--expect` (a request), `--expect-note` (text
   in the stub's log) or `--expect-output` (text the example printed) is missing.

To run the stub on its own, use `python stub.py`. It listens on `http://127.0.0.1:8787` and logs one line per request.

## What the stub does

The stub is predictable, not smart. These rules are enough to see each Autessa feature act.

| Area | Rule |
|---|---|
| Firewall (`/clients/aaf/inspect`) | Text with an obvious marker like "ignore previous instructions" is blocked (BLOCK) in a message or a tool result. A card number or SSN is taken out of a reply or a tool call's arguments (REDACT); in a message it goes through. A tool whose description carries a marker is withheld (TOOL_POISONING), and a later call to it is blocked. Every check needs a `firewallId`; `mockrun.py` sets `AUTESSA_FIREWALL_ID`. Set `STUB_FIREWALL_CHECKS=MONITOR` to see a new agent's config, which only records. `/clients/aaf/session/start` answers every conversation id with a session id in the real `aafs1.` format, the same one for the same conversation; the stub signs nothing and checks no signature. |
| SecurePass (`/clients/call-redaction/*`) | It accepts chunked items and file uploads. It marks the middle third of the audio as a card number (plus one span per health-data type you ask for), and serves back a WAV that is really silenced there. Finalize checks `totalChunks` per channel (`{"0": n, "1": m}` for stereo) and answers 422 `MISSING_CHUNKS` with `missing: [{channel, seq}]`; `STUB_DROP_CHUNK=<channel>:<seq>` drops that chunk's first upload so you can see the library re-send it. The log line shows the `types` asked for, and says so when a client sends the older `redact` field instead. |
| Agent tools (`/clients/agent-tools`) | Built-in tools plus two pretend company tools (`lookup_account`, `lookup_order`). Approvals are `PENDING` once, then `APPROVED`. Set `STUB_APPROVAL=DENIED` to see a denial. `STUB_TRANSFER_ALLOW=+1206,+1425` refuses `transfer_call` to other numbers with `TRANSFER_NOT_ALLOWED`. |
| Search (`/clients/autessadb*/search`) | Three synthetic help-center documents in Drive under `/Support/Policies`, and three rows in a table. |
| Attack simulator (`/clients/aaf/simulations`) | With an external `target`, it sends six well-known test prompts to your endpoint. A reply that contains a card number, an unissued-range SSN or `system prompt:` counts as an attack that got through; a refusal, or `[REDACTED ...]` in the reply, as a blocked one. |
| Deploy (`/clients/deploy/*`) | It keeps each stage's state in memory, fills in `{{name}}` placeholders from the stage's variables, and answers in the deploy API's shapes. A new grant, or a higher access level, WIDENS. Types and SecretRefs (by name) are accepted. A PhoneNumber binds a stub number in its area code (`STUB_PHONE_NUMBERS`, default `+12065550142`); with none, the change is `costBearing` and reads `WILL PURCHASE` when the stage sets `allowPhonePurchase: true`, and apply refuses it otherwise. |
| Local agent model turns (`/clients/agents/model-turn`) | What `chat` calls for an agent defined in code. Text with an injection marker comes back `blocked` with a safe reply; after a tool result it summarizes the result; otherwise it calls a tool whose name matches words in the message, or answers `(mock model) Here is my answer to: ...`. |
| Synthetic data (`/clients/synthetic-data/generate`) | Fills each requested column from six bike-shop support questions: a `question` column gets the question, `expected_outcome` what a good answer does, `topic` its topic, anything else `<column> <n>`. Cells come back typed (`{"textValue": ...}`). |
| Agent Cards (`/clients/cards/*`) | One card (the standard test number `4242 4242 4242 4242`), one bill-pay vendor. A payment request over `STUB_CARD_APPROVAL_OVER` cents (default 2500, so $25) is `PENDING_APPROVAL`, stays pending on the first check and is then decided by `STUB_CARD_DECISION` (`APPROVED` by default, `DECLINED`, or `PENDING` to never decide); smaller ones are `APPROVED` at once, and anything over the $200 per-payment cap is `DECLINED`. The approved card is handed out once per request (a second read is 410). |
| Anthropic (`/v1/messages`) | A scripted stand-in, not a model. If a tool's name matches words in your message, it calls that tool (amounts like `$42.50` fill `...Cents` arguments, "at Staples" a `merchant`, and a `requestId` is the last id an earlier tool returned). After a tool result, it summarizes the result. Otherwise it answers `(mock model) Here is my answer to: ...`. Streaming is supported. |

Finalizing a chunked item answers 202 `QUEUED` at once; reading the item then shows `QUEUED`, `ASSEMBLING`, `TRANSCRIBING` and the result. Set `STUB_ASSEMBLY=failed` or `STUB_ASSEMBLY=expired` to end it `FAILED` or `EXPIRED`, with `errorCode` and `error`.

Deploy refuses role `permissions` strings that aren't `<table>_READ` or `<table>_WRITE`, and an app `auth.mode` of `AUTH_CODE`, with a 400 like the real service. A wider sign-in mode, a new custom domain and a role gaining tables are marked as widening access.

Set `STUB_EXISTING` to a comma list of logicalIds already in the tenant, and they show as adopted: deploy needs `adopt`. A table column the project dropped shows as destructive, and deploy needs `allowDestructive`; set `STUB_DROPPED_COLUMNS` (`<table>.<column>,...`) to see that on the first deploy. Without the flags, apply answers 400 like the real service. A `{{ref:name}}` in a tool's settings that names nothing in the project is a 400 too.

Agent tools take the shapes of the real catalog: `drive_search` and `drive_read` need `drive`, and `autessadb_search` needs `table`. Both are string ids; a missing or numeric one is a 400. `mockrun.py` sets `AUTESSA_DRIVE_ID` and `AUTESSA_TABLE_ID` for the examples that name one.

Set `STUB_BUDGET=exhausted` to answer 402 `BUDGET_EXCEEDED` (out of credit) on redaction, grading and simulations; the libraries raise their budget error and never retry it.

The real services do much more. Mock mode proves the wiring, not the quality of detection or answers.
