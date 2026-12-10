# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""A LangChain shopping agent on Claude that pays with an Autessa Agent Card.

    python agent.py                                              # buy printer paper at Staples
    python agent.py 'Request a purchase of pens at Office Depot, $18.40.'  # or your own order

What Autessa adds (look for "Autessa" below):
  * AutessaCardTools let the agent ask to pay. Autessa checks the request against the card's limits and your
    rules, and asks a person to approve it by push notification when it needs one.
  * Your code, not the model, waits for the decision, reads the approved card and fills the checkout.
    The model only ever sees short summaries such as "Approved: purchase of $42.50 at Staples. card ready
    ••••4242 ...": never the card number.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from langchain.agents import create_agent
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import ToolMessage

from autessa.cards import AutessaCards, is_pending  # Autessa
from langchain_autessa import AutessaCardTools  # Autessa

HERE = Path(__file__).resolve().parent
DEMO = "Please request a purchase of 5 reams of printer paper at Staples, $42.50 total, for the office printer."

cards = AutessaCards()  # Autessa: AUTESSA_API_KEY, a key with "Pay with Agent Cards" and a card bound to it
card_tools = AutessaCardTools.from_api(cards=cards, only=["request_purchase", "check_payment_request"])  # Autessa

agent = create_agent(
    ChatAnthropic(model="claude-opus-5-5", max_tokens=4096),
    tools=card_tools.get_tools(),
    system_prompt=(
        "You buy office supplies. Use request_purchase with the store, the total in cents and why. "
        "You never see card numbers; once a purchase is approved, the checkout code pays."
    ),
)


def payment_request(messages) -> dict | None:
    """The payment request from the agent's tool calls (the tool's artifact, which the model never sees)."""
    found = [m.artifact for m in messages if isinstance(m, ToolMessage) and m.artifact]
    return found[-1] if found else None


def checkout(request_id: str) -> None:
    """Read the approved card and fill a checkout page. This is code: the card never goes to the model."""
    details = cards.card_details(request_id)  # Autessa: handed out once per request
    print(f"  [checkout] {details}")  # prints "Card •••• 4242 exp 12/30, ...": never the number
    try:
        from playwright.sync_api import sync_playwright

        from autessa.cards.playwright import fill_checkout  # Autessa
    except ImportError:
        print("  [checkout] Playwright isn't installed: pip install playwright && playwright install chromium")
        return
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception:  # noqa: BLE001 - the browser isn't downloaded
            print("  [checkout] No browser for Playwright yet: run `playwright install chromium`")
            return
        page = browser.new_page()
        page.set_content((HERE / "checkout.html").read_text("utf-8"))  # stands in for the store's checkout
        filled = fill_checkout(page, details)  # Autessa: card fields, in the page and its payment iframe
        print(f"  [checkout] filled {', '.join(filled)}")
        # A real store: page.click("button[type=submit]") and read the order confirmation.
        browser.close()


def shop(order: str) -> None:
    print(f"\nYou: {order}")
    result = agent.invoke({"messages": [{"role": "user", "content": order}]})
    answer = result["messages"][-1].content
    if isinstance(answer, list):
        answer = " ".join(b.get("text", "") for b in answer if isinstance(b, dict))
    print(f"Agent: {answer}")

    found = payment_request(result["messages"])
    if found is None:
        print("  [cards] the agent didn't ask to pay")
        return
    request_id, status = found["id"], found["status"]
    print(f"  [cards] request {request_id}: {status}")
    if is_pending(found):
        print("  [cards] waiting for a person to approve it on their phone ...")
        decided = cards.wait_for_decision(request_id, timeout_seconds=900)  # Autessa
        status = decided.status
        print(f"  [cards] {cards.model_summary(decided)}")
    if status == "APPROVED":
        checkout(request_id)
    else:
        print(f"  [cards] not paying: the request is {status}")


if __name__ == "__main__":
    if os.environ.get("AUTESSA_MOCK") == "1":
        print("(mock mode: Autessa and the model are the local stub)")
    shop(" ".join(sys.argv[1:]) or DEMO)
