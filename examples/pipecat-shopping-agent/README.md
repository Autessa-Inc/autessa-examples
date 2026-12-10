# Pipecat shopping agent

A Pipecat voice bot that orders office supplies and pays with an **Autessa Agent Card**. The bot asks to pay;
Autessa checks the request against the card's limits and your rules and, for larger amounts, asks a person to
approve it by push notification. While the person decides, the bot tells the caller and checks again. Once it
is approved, your code (never the LLM) reads the single-use card to pay with it.

> Uses early releases (0.x) of the Autessa libraries; APIs may change before 1.0.

## What you'll see

1. The caller asks for 5 reams of printer paper at Staples, $42.50. The bot calls `request_purchase`.
2. Autessa answers `PENDING_APPROVAL`: over the card's approval threshold, so a person is asked on their phone.
   The bot tells the caller it is waiting.
3. The caller asks again. The bot calls `check_payment_request`, which holds for up to 20 seconds for the
   person's answer, and says it was approved.
4. Your code reads the approved card (it prints only `•••• 4242`), ready to pay the store.

The caller is a short script of typed lines and the bot's replies are printed, so the demo needs no microphone or
speech keys. In a real call, put your transport, speech-to-text and text-to-speech where the comments say.

## Run it

1. **Install** (Python 3.10 or newer):

   ```bash
   python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```

   On Windows (PowerShell):

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

   If PowerShell says running scripts is disabled, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` first (it lasts for this window only).

2. **Set your keys.** Copy `.env.example` and fill it in, or export the values. The Autessa key must be one a
   company admin created in Settings > API keys with "Pay with Agent Cards" turned on, with an Agent Card bound
   to it.

   ```bash
   export AUTESSA_API_KEY="<your Autessa key>"
   export ANTHROPIC_API_KEY="<your Anthropic key>"
   ```

   On Windows (PowerShell):

   ```powershell
   $env:AUTESSA_API_KEY = "<keyId>:<secret>"
   $env:ANTHROPIC_API_KEY = "<your key>"
   ```

3. **Run:** `python bot.py`

## The lines that add Autessa

Everything else in [`bot.py`](bot.py) is a plain Pipecat pipeline.

```diff
+from pipecat_autessa_cards import AutessaCardFunctions
+
+cards = AutessaCardFunctions(only=["request_purchase", "check_payment_request"], on_request=on_request)
+cards.register(llm)
-aggregators = LLMContextAggregatorPair(LLMContext())
+aggregators = LLMContextAggregatorPair(LLMContext(tools=cards.tools_schema()))
 ...
+for request_id in approved:                       # filled in by on_request
+    details = await cards.cards.card_details(request_id)
+    # pay the store with details.number, details.cvc and details.expiry
```

## Expected output

From a mock run (see below), so the bot's words come from the stub's scripted model, which reads back what each
function returned. With real keys, Claude speaks for itself and a person approves on their phone; the
`[cards]` and `[checkout]` lines look the same.

```
Caller: Hi, please request a purchase of 5 reams of printer paper at Staples, $42.50 total, for the office printer.
  [cards] PENDING_APPROVAL: Staples, 4250 cents
Bot: (mock model) Done. The tool returned: "Waiting for a person to approve: purchase of $42.50 at Staples. A person was asked to approve it. Request a289091f-c8fc-49db-96b2-09c092792a82. Call check_payment_request with this request id to wait for the decision."

Caller: Great. Can you check whether that payment request is approved now?
  [cards] APPROVED: Staples, 4250 cents
Bot: (mock model) Done. The tool returned: "Approved: purchase of $42.50 at Staples. card ready ••••4242, $42.50 limit, Staples. Request a289091f-c8fc-49db-96b2-09c092792a82. The card is ready for checkout. You never see the card number: approved card details go straight to the checkout code."

[checkout] Card •••• 4242 exp 12/30, limit $42.50, Staples
```

## Mock mode (no keys)

The local stub in [`../_stub`](../_stub) stands in for both Autessa and the Anthropic API:

```bash
python ../_stub/mockrun.py \
  --expect "POST /clients/cards/intents" --expect "POST /clients/cards/intents/get" \
  --expect "POST /clients/cards/intents/card" --expect-output "[checkout] Card" \
  -- python bot.py
```

On Windows (PowerShell):

```powershell
python ..\_stub\mockrun.py `
  --expect "POST /clients/cards/intents" --expect "POST /clients/cards/intents/get" `
  --expect "POST /clients/cards/intents/card" --expect-output "[checkout] Card" `
  -- python bot.py
```

It prints `[mockrun] PASS` and lists every request. The stub asks a person to approve anything over $25 and
answers on the second check. Set `STUB_CARD_DECISION=DECLINED` to hear a refusal, or `STUB_CARD_DECISION=PENDING`
to hear the bot told it is still waiting.

**Needs real keys to fully run:** the bot's words (`ANTHROPIC_API_KEY`) and Agent Cards (`AUTESSA_API_KEY` with
"Pay with Agent Cards", a card bound to it, and a person to approve on their phone).
