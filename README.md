# autessa-examples

**Keep the agent you already built. Add Autessa features to it in a few lines.**

> Uses early releases (0.x) of the Autessa libraries; APIs may change before 1.0.

**Docs:** https://docs.autessa.com

Each folder is a small app that runs, built with a framework people already use, with Autessa
features added. The README in each folder highlights the lines that add Autessa. They are usually
fewer than ten.

**Get a free API key → [builder.autessa.com/get-api-key](https://builder.autessa.com/get-api-key)**. See your credits and limits in [Usage & limits](https://builder.autessa.com/company/usage).

Want a complete app built with the Autessa CDK? See [autessa-cdk-sample](https://github.com/Autessa-Inc/autessa-cdk-sample).

## Examples

| Example | Framework | Autessa features used | Language |
|---|---|---|---|
| [langgraph-support-agent](examples/langgraph-support-agent) | LangGraph + Anthropic | Firewall middleware, Drive retriever, approval before a refund | Python |
| [langchain-shopping-agent](examples/langchain-shopping-agent) | LangChain + Anthropic | Agent Cards: the agent asks to pay, a person approves, code fills the checkout with Playwright | Python |
| [pipecat-payment-line](examples/pipecat-payment-line) | Pipecat | Voice firewall, SecurePass call redaction (chunked upload, full-audio redaction), optional Autessa phone number | Python |
| [pipecat-shopping-agent](examples/pipecat-shopping-agent) | Pipecat + Anthropic | Agent Cards from a voice bot: waits for a person's push approval, then code reads the card | Python |
| [livekit-clinic-assistant](examples/livekit-clinic-assistant) | LiveKit Agents | Firewall, call recorder → SecurePass with health-data types | Python |
| [vercel-ai-chat](examples/vercel-ai-chat) | Next.js + AI SDK 7 | `autessaFirewall()` middleware, `autessaTools()` (Drive search, email) | TypeScript |
| [mcp-firewall-desktop](examples/mcp-firewall-desktop) | Any MCP server / client | MCP firewall proxy that withholds poisoned tool definitions | TypeScript |
| [spring-ai-bank-assistant](examples/spring-ai-bank-assistant) | Spring Boot + Spring AI | Firewall advisor, agent tools | Java |
| [litellm-gateway](examples/litellm-gateway) | LiteLLM proxy (Docker Compose) | Firewall as a LiteLLM guardrail | YAML |
| [ci-eval-before-release](examples/ci-eval-before-release) | GitHub Actions | Attack simulator against your own endpoint, release gate | YAML + Python |
| [cdk-tenant](examples/cdk-tenant) | Autessa CDK | Tables, AutessaScript type and tool, agent, phone number, secret by name, React app, permissions, dev and prod stages, deploy action | TypeScript, Java |
| [agent-in-code](examples/agent-in-code) | Autessa CDK | An agent with one tool and its own firewall policy: test offline, chat locally on Autessa's models, diff, deploy | TypeScript, Python, Java |
| [synth-to-evals](examples/synth-to-evals) | None (any agent) | Synthetic data generates test questions, then evaluations grade the agent's answers | TypeScript, Python |
| [redact-a-recording](examples/redact-a-recording) | None (one call) | SecurePass redaction of a recording | curl, Python, TypeScript, Java |

### In one line each

- **langgraph-support-agent:** a support agent that answers from your Drive files, blocks prompt injection, and asks a person before it refunds.
- **langchain-shopping-agent:** an agent that asks to buy office supplies; a person approves it on their phone, and your code (never the model) fills the checkout with the approved single-use card.
- **pipecat-payment-line:** a voice bot that takes a card payment, then removes the card number from the whole recording after the call.
- **pipecat-shopping-agent:** a voice bot that orders supplies, tells the caller while a person approves the payment, then hands the approved card to your code.
- **livekit-clinic-assistant:** a clinic voice assistant whose recordings have health data removed (record numbers, plan IDs, medications).
- **vercel-ai-chat:** a Next.js chat that checks every prompt and reply, and can search Drive and send email.
- **mcp-firewall-desktop:** put a firewall in front of any MCP server, so a tool with hidden instructions never reaches your model.
- **spring-ai-bank-assistant:** a Spring AI banking assistant with a firewall advisor and Autessa tools.
- **litellm-gateway:** every model call through your LiteLLM proxy is checked by the firewall.
- **ci-eval-before-release:** attack-test your agent's endpoint on every pull request, and fail the build when it leaks.
- **cdk-tenant:** define a whole tenant in code with the Autessa CDK, preview the changes (access that widens and anything that costs money, such as buying a phone number, are marked), and deploy to dev and then prod.
- **agent-in-code:** define an agent in a few lines with the Autessa CDK, chat with it on your machine (Autessa's models think, your tools run locally), then deploy the same code.
- **synth-to-evals:** generate test questions instead of writing them, and grade your agent's answers before a release.
- **redact-a-recording:** remove card numbers from a recording with one call.

## Run any example without keys (mock mode)

Every example runs against a local stub that answers like the Autessa and Anthropic APIs, so you can
see the wiring before you have keys. You need Python 3.10 or later for the stub. From an example's folder:

```bash
python ../_stub/mockrun.py -- <the example's run command>
```

See [examples/_stub](examples/_stub) for what the stub does. Each example's README says which parts
need real keys to fully run.

## Install

Nothing is on PyPI, npm or Maven Central yet, so every example gets the Autessa libraries from [`deps/`](deps). You need read access to the private repos: `gh auth login`, then `gh auth setup-git`. Java examples also need `./mvnw install -DskipTests` in a clone of `autessa-java` first.

After release, put the published versions in `deps/versions.json` and run `python scripts/use-registry.py --check`, then `python scripts/use-registry.py`. [`deps/README.md`](deps/README.md) has the steps. Don't run it before release: the registry versions don't exist yet.

## Keys

Each example has a `.env.example`. Copy it to `.env` and fill in:

- `AUTESSA_API_KEY`: create one in Autessa under Settings > API keys, or get a free one at the link above.
- The Autessa CDK examples (`cdk-tenant`, `agent-in-code`) deploy with a deploy key per stage instead
  (`AUTESSA_DEPLOY_KEY_DEV`, ...), which a company admin creates under Settings > Deploy keys.
- `ANTHROPIC_API_KEY`: for the model. The examples use Claude; any model your framework supports works,
  because the Autessa features attach at the framework level.

## Library versions during the preview

The libraries are not on the package registries yet, so the examples get them from [deps/](deps). It
holds pinned git URLs for Python, packed builds for TypeScript, and one parent POM for Java. Changing
[deps/versions.json](deps/versions.json) and running `python scripts/use-registry.py` moves every example to
registry versions at once.

## License

Apache License 2.0. See [LICENSE](LICENSE).
