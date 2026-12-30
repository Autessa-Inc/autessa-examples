# An agent in code

Define an Autessa agent with the Autessa CDK, in a few lines of TypeScript, Python or Java: its instructions, its model, the
tool it calls and its firewall config. Test it offline, chat with it on your machine using Autessa's
models, then deploy the same code to Autessa unchanged.

The agent is a bike shop's repair desk. `RepairDesk` answers questions about repairs with one tool,
`LookupRepair` (`tools/lookup-repair.as`), and its own firewall config:

```ts
new Agent(project, 'RepairDesk', {
  instructions: 'You answer questions about bike repairs. Look the ticket up before you answer...',
  model: 'small',
  tools: [lookupRepair],
  firewall: { ifACheckCantRun: 'BLOCK', userInputs: { promptInjection: 'BLOCK' } },
});
```

It stops prompt injection, and stops a step when one of the firewall's checks can't run. Every other check has its
default: it only records, or is off. Python (`firewall={"userInputs": {...}}`) and Java
(`.firewall(Map.of("userInputs", ...))`) use the same names. Each folder is a complete project: [ts](ts/autessa.config.ts), [python](python/autessa.config.py),
[java](java/src/main/java/com/example/repairdesk/RepairDesk.java). Start your own with
`npx autessa-cdk init agent <name>`, `autessa-cdk init agent <name>` or
`mvn autessa-cdk:init -Dautessa.template=agent -Dautessa.name=<name>`.

## Keys

`test` and `chat --stub` need no key. For the rest, copy [`.env.example`](.env.example) to `.env`, fill it in and
export it: `AUTESSA_API_KEY` for `chat` on Autessa's models, and a deploy key in `AUTESSA_DEPLOY_KEY_DEV`
for `diff` and `deploy`.

## Install

| Language | From its folder |
|---|---|
| TypeScript | `npm install` (Node 20 or later) |
| Python | `pip install -r requirements.txt` (Python 3.10 or later) |
| Java | `mvn` (Java 17 or later) |

In Windows PowerShell, if `npm` or `npx` says running scripts is disabled, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` first (it lasts for this window only).

## 1. Test (offline, no account)

| TypeScript | Python | Java |
|---|---|---|
| `npx autessa-cdk test` | `autessa-cdk test` | `mvn compile autessa-cdk:test` |

`tests/agent.test.yaml` (the same file in every language) runs the real tool and stubs the agent's
model turns, so the replies are fixed:

```
RepairDesk
  ok   the tool finds a ticket
  ok   an unknown ticket is not found
  ok   the agent looks the ticket up, then answers
  ok   the firewall's safe reply comes back when a turn is blocked

4 passed, 0 failed
```

`test --before-deploy` (`-Dautessa.beforeDeploy=true` in Maven) runs the checks a deploy runs first.

## 2. Chat with it, on your machine

```bash
export AUTESSA_API_KEY="<keyId>:<secret>"   # a developer key made by a company admin, or an API key with "Run agents locally"
```

On Windows (PowerShell):

```powershell
$env:AUTESSA_API_KEY = "<keyId>:<secret>"   # a developer key made by a company admin, or an API key with "Run agents locally"
```

| TypeScript | Python | Java |
|---|---|---|
| `npx autessa-cdk chat RepairDesk` | `autessa-cdk chat RepairDesk` | `mvn compile autessa-cdk:chat -Dautessa.agent=RepairDesk` |

The agent thinks with Autessa's models (the same routing as a deployed agent), and its tool
runs here. Each tool call is printed as it runs:

```
> Is repair R1001 ready?
  > LookupRepair {"ticketId":"R1001"}
    = {"found":true,"ticketId":"R1001","status":"READY","bike":"blue city hybrid","readyOn":"2026-03-02"}
Your blue city hybrid is ready to pick up.
```

Add `--stub` (`-Dautessa.models=stub`) to chat with stubbed replies and no key. TypeScript and Python
also take `--message "<text>"` to send one message and exit.

In PowerShell, quote each Maven `-D` option that has a dot in it (`mvn compile autessa-cdk:chat "-Dautessa.agent=RepairDesk"`):
unquoted, PowerShell splits it at the first dot and Maven fails.

## 3. See what a deploy would change

Put your tenant's id in `autessa.stages.yaml`, and a deploy key in `AUTESSA_DEPLOY_KEY_DEV`:

| TypeScript | Python | Java |
|---|---|---|
| `npx autessa-cdk diff --stage dev` | `autessa-cdk diff --stage dev` | `mvn compile autessa-cdk:diff -Dautessa.stage=dev` |

```
Stage dev (tenant your-tenant-id)
  + create  tools   LookupRepair
  + create  agents  RepairDesk

Summary: 2 to create, 0 to update, 0 to delete, 0 permission changes
```

The firewall config is part of the agent. When somebody changes it in the tenant, the next diff shows that, and the
deploy puts the project's version back.

## 4. Deploy

| TypeScript | Python | Java |
|---|---|---|
| `npx autessa-cdk deploy --stage dev` | `autessa-cdk deploy --stage dev` | `mvn compile autessa-cdk:deploy -Dautessa.stage=dev` |

The same code now runs on Autessa. Talk to the deployed agent from your app with the `agents` package
(`@autessa/agents`, `autessa-agents`, `com.autessa:autessa-agents`).

## Mock mode

Without keys, run chat and deploy against the local stub (see [_stub](../_stub/README.md)), from `ts/`:

```bash
npm run mock          # chat: the stub stands in for Autessa's models
npm run mock:deploy   # diff and deploy against the stub's fake tenant
```

or from `python/`:

```bash
python ../../_stub/mockrun.py -- autessa-cdk chat RepairDesk --message "Is repair R1001 ready?"
python ../../_stub/mockrun.py -- autessa-cdk deploy --stage dev --yes
```

## Expected output

`npm run mock` (the stub's scripted model calls the tool, then sums up its result):

```
Chatting with RepairDesk on Autessa's models (key from AUTESSA_API_KEY). Its tools run here.
  > LookupRepair {"ticketId":"R1001"}
    = {"found":true,"ticketId":"R1001","status":"READY","bike":"blue city hybrid","readyOn":"2026-03-02"}
(mock model) The tool returned: {"found":true,"ticketId":"R1001","status":"READY","bike":"blue city hybrid","readyOn":"2026-03-02"}
...
[mockrun] PASS
```

`npm run mock:deploy`:

```
dev: deployment dep_... started
Stage dev (tenant your-tenant-id)
  + create  Tool   LookupRepair
  + create  Agent  RepairDesk

Summary: 2 to create, 0 to update, 0 to delete, 0 permission changes

dev: deployment dep_... SUCCEEDED
...
[mockrun] PASS
```

With real keys, `chat` answers in the model's own words instead of `(mock model) ...`, and `deploy` creates
the tool and the agent, with its firewall config, in your dev tenant.
