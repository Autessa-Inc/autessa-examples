# Autessa CDK: a whole tenant

Describe an Autessa tenant in code with the Autessa CDK: tables, AutessaScript types and tools, agents,
phone numbers, secrets by name, React apps, and permissions. Preview each change with `diff` (anything that gives
someone more access is marked **WIDENS**, anything that costs money **WILL PURCHASE**), then deploy the
same project to a dev and a prod tenant, by hand or from CI.

> Uses early releases (0.x) of the Autessa libraries; APIs may change before 1.0.

Want a complete app to start from instead? [autessa-cdk-sample](https://github.com/Autessa-Inc/autessa-cdk-sample)
is a small help desk built with the Autessa CDK (tables, tools, an agent, a staff app and a customer portal) that
you clone, run on your laptop with no account, then deploy to your own tenant.

Pick your language. Both variants describe the same idea and use the same commands, stages file and
CI pattern:

| Variant | Project file | Run it with |
|---|---|---|
| [TypeScript](ts/) | `autessa.config.ts` with `@autessa/cdk` | `npx autessa-cdk diff --stage dev` |
| [Java](java/) | a class using `com.autessa:autessa-cdk` | `mvn autessa-cdk:diff -Dautessa.stage=dev` (see [`java/README.md`](java/README.md)) |

Commands, the same everywhere: `build`, `diff --stage X`, `deploy --stage X [--prune]`,
`rollback --stage X [--to <id>]`, `deployments --stage X`, `pull --stage X`.

Test either variant with no account: `tests/*.test.yaml` runs the real tools against a local fake Autessa,
and the same test format works in every language. In TypeScript: `npm test`, `npm run check` (what a deploy
would refuse, offline) and `npm run dev` (the app, on sample data). In Java: `mvn autessa-cdk:test`,
`mvn autessa-cdk:test -Dautessa.beforeDeploy=true` and `mvn autessa-cdk:dev`. In PowerShell, quote each `-D`
option that has a dot in it (`"-Dautessa.beforeDeploy=true"`), or PowerShell splits it at the dot.

Each variant runs in mock mode against the local stub in [`../_stub`](../_stub), so you can see the
diff, a deploy refused until it is allowed to buy the agent's phone number, the deploy, and the second
(empty) diff without any keys.

Each variant's `deploy.yml.example` splits the keys: pull requests run `diff` with preview-only keys
(`AUTESSA_PREVIEW_KEY_<STAGE>`), and merges to `main` deploy each stage from its own job behind a GitHub
`environment:` that holds the deploy key, with a per-stage `concurrency` group.
