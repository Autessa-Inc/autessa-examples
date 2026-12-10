# LangChain shopping agent

A shopping agent built with LangChain v1 `create_agent` on Claude that pays with an **Autessa Agent Card**.
The agent asks to pay; Autessa checks the request against the card's limits and your rules and, for larger
amounts, asks a person to approve it by push notification. Your code, not the model, waits for the decision,
reads the approved single-use card and fills the store's checkout. The card number never reaches the model.

> Uses early releases (0.x) of the Autessa libraries; APIs may change before 1.0.

## What you'll see

1. You ask for 5 reams of printer paper at Staples, $42.50. The agent calls `request_purchase`.
2. Autessa answers `PENDING_APPROVAL`: the amount is over the card's approval threshold, so a person is asked.
3. Your code waits with `wait_for_decision` until the person approves it on their phone.
4. Your code reads the card with `card_details` (it prints only `•••• 4242`) and fills a checkout page,
   including the card fields inside its payment iframe, with Playwright.

## Run it

1. **Install** (Python 3.10 or newer):

   ```bash
   python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   playwright install chromium
   ```

   On Windows (PowerShell):

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   playwright install chromium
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

3. **Run:**

   ```bash
   python agent.py                                                       # printer paper at Staples
   python agent.py 'Request a purchase of pens at Office Depot, $18.40.'  # or your own order
   ```

The checkout is [`checkout.html`](checkout.html), a stand-in page loaded into the browser, so nothing is bought.
To pay a real store, open its checkout with `page.goto(...)` instead and submit the form after `fill_checkout`.

## The lines that add Autessa

Everything else in [`agent.py`](agent.py) is a plain LangChain agent and a Playwright script.

```diff
+from autessa.cards import AutessaCards, is_pending
+from autessa.cards.playwright import fill_checkout
+from langchain_autessa import AutessaCardTools
+
+cards = AutessaCards()
+card_tools = AutessaCardTools.from_api(cards=cards, only=["request_purchase", "check_payment_request"])

 agent = create_agent(
     ChatAnthropic(model="claude-opus-5-5"),
+    tools=card_tools.get_tools(),
 )

 result = agent.invoke({"messages": [{"role": "user", "content": order}]})
+found = [m.artifact for m in result["messages"] if isinstance(m, ToolMessage) and m.artifact][-1]
+status = found["status"]
+if is_pending(found):
+    status = cards.wait_for_decision(found["id"]).status
+if status == "APPROVED":
+    fill_checkout(page, cards.card_details(found["id"]))
```

The tool's artifact (`ToolMessage.artifact`) holds the payment request for your code; the model sees only the
tool's text, such as `Waiting for a person to approve: purchase of $42.50 at Staples. ...`.

## Expected output

From a mock run (see below), so the agent's reply comes from the stub's scripted model. With real keys, Claude
writes the reply and a person approves on their phone; the other lines look the same.

```
You: Please request a purchase of 5 reams of printer paper at Staples, $42.50 total, for the office printer.
Agent: (mock model) Done. The tool returned: Waiting for a person to approve: purchase of $42.50 at Staples. A person was asked to approve it. Request d1a6ba7f-01e8-4781-9eb2-88df26773a78. Call check_payment_request with this request id to wait for the decision.
  [cards] request d1a6ba7f-01e8-4781-9eb2-88df26773a78: PENDING_APPROVAL
  [cards] waiting for a person to approve it on their phone ...
  [cards] Approved: purchase of $42.50 at Staples. card ready ••••4242, $42.50 limit, Staples. Request d1a6ba7f-01e8-4781-9eb2-88df26773a78.
  [checkout] Card •••• 4242 exp 12/30, limit $42.50, Staples
  [checkout] filled number, expiry, cvc, name, postal_code
```

## Mock mode (no keys)

The local stub in [`../_stub`](../_stub) stands in for both Autessa and the Anthropic API, so you can check the
wiring without any key and without any request leaving your machine:

```bash
python ../_stub/mockrun.py \
  --expect "POST /clients/cards/intents" --expect "POST /clients/cards/intents/get" \
  --expect "POST /clients/cards/intents/card" --expect-output "filled number" \
  -- python agent.py
```

On Windows (PowerShell):

```powershell
python ..\_stub\mockrun.py `
  --expect "POST /clients/cards/intents" --expect "POST /clients/cards/intents/get" `
  --expect "POST /clients/cards/intents/card" --expect-output "filled number" `
  -- python agent.py
```

It prints `[mockrun] PASS` and lists every endpoint the agent called. The stub's card is the standard test number,
and it asks a person to approve anything over $25. Set `STUB_CARD_DECISION=DECLINED` to see a refused purchase,
or ask for less than $25 to see one approved at once. Without Playwright or its browser, the demo stops after
reading the card and says how to install them.

**Needs real keys to fully run:** Claude's reply (`ANTHROPIC_API_KEY`) and Agent Cards (`AUTESSA_API_KEY` with
"Pay with Agent Cards", a card bound to it, and a person to approve on their phone).
