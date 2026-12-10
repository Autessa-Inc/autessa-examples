# Redact a recording

Remove card numbers from a call recording with Autessa SecurePass: one request with curl, or a few
lines of Python, TypeScript or Java.

> Uses early releases (0.x) of the Autessa libraries; APIs may change before 1.0.

## What you'll see

`sample.wav` is a 6-second synthetic "call": a tone, then the keypad tones for the test card
number 4111 1111 1111 1111, then another tone. No real voices and no real card data.
SecurePass finds the card number, silences it in the audio, and tells you where it was:

```
status: COMPLETED
redacted CARD_NUMBER from 2000 ms to 4000 ms
saved redacted.wav 96044 bytes
```

## Run it (3 steps)

1. **Get a key** at [builder.autessa.com/get-api-key](https://builder.autessa.com/get-api-key) (see your credits and limits in [Usage & limits](https://builder.autessa.com/company/usage)), then:

   ```bash
   export AUTESSA_API_KEY="<keyId>:<secret>"
   ```

   On Windows (PowerShell):

   ```powershell
   $env:AUTESSA_API_KEY = "<keyId>:<secret>"
   ```

2. **Pick a language and install** (skip for curl):

   ```bash
   (cd python && pip install -r requirements.txt)   # Python 3.10+
   (cd ts && npm install)                           # Node 22.18+
   ```

   On Windows (PowerShell):

   ```powershell
   # Python 3.10+
   Push-Location python
   pip install -r requirements.txt
   Pop-Location
   # Node 22.18+
   Push-Location ts
   npm install
   Pop-Location
   ```

   In Windows PowerShell, if `npm` or `npx` says running scripts is disabled, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` first (it lasts for this window only).

3. **Redact `sample.wav`:**

   ```bash
   bash curl/redact.sh            # curl
   python python/redact.py        # Python (run from this folder or python/)
   cd ts && npm start             # TypeScript
   ```

   On Windows (PowerShell):

   ```powershell
   & "$env:ProgramFiles\Git\bin\bash.exe" curl/redact.sh   # curl, with the bash that comes with Git for Windows
   python python\redact.py        # Python (run from this folder or python\)
   Push-Location ts               # TypeScript
   npm start
   Pop-Location
   ```

   Run `python make_sample.py` to rebuild `sample.wav`. Pass your own file as the first argument to any of them.

## The lines that add Autessa

**curl** ([`curl/redact.sh`](curl/redact.sh)):

```diff
+curl -sS "https://api.autessa.com/clients/call-redaction/redact" \
+  -H "Authorization: $AUTESSA_API_KEY" \
+  -F "file=@sample.wav" \
+  -F 'options={"types":["CARD_NUMBER"],"waitSeconds":120};type=application/json'
```

The key goes in `Authorization` as is, with no `Bearer` prefix. A long recording may come back
before it is done (`"status": "TRANSCRIBING"`); then poll `GET /clients/call-redaction/items/{itemId}`.

**Python** ([`python/redact.py`](python/redact.py)):

```diff
+from autessa.redact import Redact
+
+item = Redact().redact_file("sample.wav", types=["CARD_NUMBER"])
 for span in item.redactions:
     print(span.type, span.start_ms, span.end_ms)
```

**TypeScript** ([`ts/redact.ts`](ts/redact.ts)):

```diff
+import { Redact } from '@autessa/redact';
+
+const item = await new Redact().redactFile('sample.wav', { types: ['CARD_NUMBER'] });
 for (const span of item.redactions ?? []) console.log(span.type, span.startMs, span.endMs);
```

The Python and TypeScript clients wait for the result and poll for you.
`item.redactedAudioUrl` (`redacted_audio_url` in Python) and the transcript URL are short-lived download links.

**Java:** see [`java/README.md`](java/README.md).

**Out of credit:** when the account has no credit left, the API answers 402 and the clients raise a
budget error instead of retrying: `BudgetError` in Python (`from autessa.core import BudgetError`) and
TypeScript (`import { BudgetError } from '@autessa/core'`), `BudgetExceededException` in Java. Its `hint`
says what to do ("This account is out of credit. Add credit to the account, then try again."), so you
can show it as is:

```python
from autessa.core import BudgetError

try:
    item = Redact().redact_file("sample.wav", types=["CARD_NUMBER"])
except BudgetError as err:
    raise SystemExit(err.hint)
```

## Expected output

curl prints the finished item (trimmed):

```json
{"itemId": "itm_c2e4f01d7c", "status": "COMPLETED", "durationSeconds": 6.0, "channels": 1,
 "redactedAudioUrl": "https://...", "transcriptUrl": "https://...",
 "redactions": [{"type": "CARD_NUMBER", "startMs": 2000, "endMs": 4000, "channel": 0}]}
```

Python and TypeScript print the lines shown in "What you'll see". Times come from the mock run below;
a real run reports where the digits really are.

## Mock mode (no key, nothing leaves your machine)

The stub in [`../_stub`](../_stub) answers like the real API: it pretends the middle third of the
recording held a card number and silences it.

```bash
python ../_stub/mockrun.py --expect "POST /clients/call-redaction/redact" -- bash curl/redact.sh
(cd python && python ../../_stub/mockrun.py --expect-output "redacted CARD_NUMBER" -- python redact.py)
(cd ts && npm run mock)
```

On Windows (PowerShell):

```powershell
python ..\_stub\mockrun.py --expect "POST /clients/call-redaction/redact" -- "$env:ProgramFiles\Git\bin\bash.exe" curl/redact.sh
Push-Location python
python ..\..\_stub\mockrun.py --expect-output "redacted CARD_NUMBER" -- python redact.py
Pop-Location
Push-Location ts
npm run mock
Pop-Location
```

Each prints `[mockrun] PASS`. Put `STUB_BUDGET=exhausted` in front of any of them to see the 402 an
out-of-credit account gets (the run then fails with the budget error). In PowerShell, run
`$env:STUB_BUDGET = "exhausted"` first instead, and `Remove-Item Env:STUB_BUDGET` after. The real API needs
`AUTESSA_API_KEY` to find and redact the real digits.

## Library versions

The Autessa libraries are not on PyPI or npm yet. Python installs them from GitHub, pinned to a commit
(`../../deps/python/`); TypeScript uses packed tarballs (`../../deps/js/`). See [`../../deps/README.md`](../../deps/README.md)
to switch to registry versions.
