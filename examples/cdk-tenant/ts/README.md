# Autessa CDK: a returns-desk tenant (TypeScript)

A whole Autessa tenant in one TypeScript file: two tables, a shared AutessaScript type, a tool that
reads a secret by name, an agent with its own phone line, a React app, and who may use what. Preview every change (access changes are flagged), then deploy to a dev
and a prod tenant from your laptop or from CI.

> Uses early releases (0.x) of the Autessa libraries; APIs may change before 1.0.

## What you'll see

`diff` lists what a deploy would create, and marks every change that gives someone more access with
**WIDENS ACCESS**. A change that costs money, here buying a 425 phone number for the agent because the
company has none, is marked **WILL PURCHASE**, and `deploy` refuses it unless you pass `--allow-purchase`
and the stage sets `allowPhonePurchase: true` (only dev does). After `deploy`, a second `diff` shows
nothing left to do. In CI, `--fail-on-widen` turns an access change into a failing check you have to look at.

## Test it first (no account)

```bash
npm install
npm test          # tests/returns.test.yaml, against a local fake Autessa
npm run check     # what a deploy would refuse, offline
npm run dev       # the portal on http://localhost:5400/, with sample data from autessa.dev.yaml
```

In Windows PowerShell, if `npm` or `npx` says running scripts is disabled, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` first (it lasts for this window only).

`tests/returns.test.yaml` covers the refund rule, a lookup with row access, a stubbed carrier call and a
secret from `.env.test`. Nothing here contacts a tenant or the network.

## Run it (3 steps)

1. **Install** (Node 20+):

   ```bash
   npm install
   ```

2. **Set a deploy key per stage** (a company admin creates them in Autessa settings, one per tenant),
   and put your tenant ids in [`autessa.stages.yaml`](autessa.stages.yaml):

   ```bash
   export AUTESSA_DEPLOY_KEY_DEV="<deploy key>" AUTESSA_DEPLOY_KEY_PROD="<deploy key>"
   ```

   On Windows (PowerShell):

   ```powershell
   $env:AUTESSA_DEPLOY_KEY_DEV = "<deploy key>"
   $env:AUTESSA_DEPLOY_KEY_PROD = "<deploy key>"
   ```

   Set the `carrier-api-token` secret in each tenant (Autessa > Secrets) first: deploy checks it exists, and never reads or creates it.

3. **Preview, then deploy:**

   ```bash
   npx autessa-cdk diff --stage dev
   npx autessa-cdk deploy --stage dev --allow-widen --allow-purchase   # new grants widen access; the phone line buys a number
   npx autessa-cdk diff --stage prod
   ```

   `diff` and `deploy` upload the source of `apps/portal`, and Autessa builds the app when it publishes it. For CI, copy
   [`deploy.yml.example`](deploy.yml.example) to `.github/workflows/autessa-deploy.yml`: pull requests get
   the diff as a comment (with preview-only keys), merges to `main` deploy dev, then prod.

## The lines that add Autessa

The project ([`autessa.config.ts`](autessa.config.ts)), shortened:

```diff
+import { Agent, App, Grant, PhoneNumber, Project, Role, SecretRef, Table, Tool, Type } from '@autessa/cdk';
+
+const project = new Project({ name: 'returns-desk' });
+const greeting = project.variable('greeting');
+
+const policies = new Table(project, 'ReturnPolicies', {
+  columns: [{ name: 'title', type: 'SHORT_TEXT' }, { name: 'body', type: 'LONG_TEXT' }],
+  vectorize: ['body'], knowledgeBase: true,
+});
+const carrierToken = new SecretRef(project, 'CarrierApiToken', { name: 'carrier-api-token' });   // a name only, never a value
+new Type(project, 'ReturnWindow', { source: 'types/return-window.as' });
+const checkRefund = new Tool(project, 'CheckRefundEligibility', { source: 'tools/check-refund-eligibility.as', inputSchema: { /* ... */ }, secrets: [carrierToken] });
+const agent = new Agent(project, 'ReturnsAgent', { agent: { instructions: `Start with: "${greeting}". ...` }, tools: [checkRefund], table: policies });
+new PhoneNumber(project, 'ReturnsLine', { requirement: { country: 'US', areaCode: '425', capabilities: ['VOICE'] }, routing: { agent }, greeting: greeting.token });
+const portal = new App(project, 'StaffPortal', { dir: 'apps/portal', agents: [agent], auth: { mode: 'COMPANY_MEMBERS' } });
+
+new Role(project, 'SupportStaff', { name: 'Support staff', permissions: ['ORDERS_READ'] });
+new Grant(project, 'SupportUsesAgent', { principal: { companyRole: 'Developer' }, resource: agent, level: 'USE' });
+new Grant(project, 'SupportEditsPolicies', { principal: { companyRole: 'Developer' }, resource: policies, level: 'EDIT' });
+new Grant(project, 'SupportOpensPortal', { principal: { companyRole: 'Developer' }, resource: portal, level: 'VIEW' });
+
+export default project;
```

The stages ([`autessa.stages.yaml`](autessa.stages.yaml)): each names a tenant, the env variable that
holds its deploy key, values for the project's variables, and whether deploy may buy a phone number there.

```diff
+stages:
+  - name: dev
+    tenant: <dev tenant id>
+    deployKeyEnv: AUTESSA_DEPLOY_KEY_DEV
+    variables: { greeting: "Hi, this is the returns desk (dev)." }
+    allowPhonePurchase: true
+  - name: prod
+    tenant: <prod tenant id>
+    deployKeyEnv: AUTESSA_DEPLOY_KEY_PROD
+    variables: { greeting: "Hi! I can help you return an order." }
+    permissions: { drift: report }
+    allowPhonePurchase: false
```

The CI workflow ([`deploy.yml.example`](deploy.yml.example)) uses `Autessa-Inc/autessa-deploy-action` and
splits the keys. Pull requests run `command: diff` for `dev,prod` with preview-only keys
(`AUTESSA_PREVIEW_KEY_DEV`, `AUTESSA_PREVIEW_KEY_PROD`, repository secrets with only "Preview changes"),
because pull request jobs run branch code. Merges to `main` run `command: deploy` in one job per stage,
each behind a GitHub `environment:` that holds that stage's deploy key (`AUTESSA_DEPLOY_KEY_DEV`,
`AUTESSA_DEPLOY_KEY_PROD`), with a per-stage `concurrency` group so two merges never deploy at once.
`allow-widen` and `allow-purchase` are set on the deploy jobs because both were reviewed in the pull
request's diff. Other inputs: `deploy-key`, `fanout`, `working-directory`, `prune`, `fail-on-widen`,
`skip-build`, `comment-on-pr`.
The action's `purchases` output is `true` when a change costs money.

## Expected output

From the mock run below:

```
== diff --stage dev
Stage dev (tenant <dev tenant id>)
  + create  SecretRef    CarrierApiToken
  + create  Table        Orders
  + create  Table        ReturnPolicies
  + create  Type         ReturnWindow
  + create  Tool         CheckRefundEligibility
  + create  Tool         OrdersQuery
  + create  Tool         LookupOrder
  + create  Agent        ReturnsAgent
  + create  PhoneNumber  ReturnsLine
      WILL PURCHASE  a US number in area code 425 (monthly charge applies)
  + create  role         SupportStaff
      permission role SupportStaff: none -> ORDERS_READ  WIDENS ACCESS
  + create  Grant        grant:ROLE:Developer->ReturnsAgent
      permission ROLE:Developer: none -> USE  WIDENS ACCESS
  + create  Grant        grant:ROLE:Developer->ReturnPolicies
      permission ROLE:Developer: none -> EDIT  WIDENS ACCESS
  + create  Grant        grant:ROLE:Developer->StaffPortal
      permission ROLE:Developer: none -> VIEW  WIDENS ACCESS
  + create  App          StaffPortal

WILL PURCHASE: this deploy costs money (1 change). deploy needs --allow-purchase.

Summary: 14 to create, 0 to update, 0 to delete, 4 permission changes (4 widen access), 1 WILL PURCHASE
== deploy --stage dev (no allows)
Not deployed: this deploy widens access on dev. Review the diff, then deploy with --allow-widen (allowWiden: true).
exit 3 : refused, new grants widen access (checked before the purchase)
== deploy --stage dev --allow-widen (no --allow-purchase)
Not deployed: this deploy will purchase on dev (marked WILL PURCHASE). Review the diff, then deploy with --allow-purchase (allowPurchase: true).
exit 4 : refused, the ReturnsLine number costs money
== deploy --stage dev --allow-widen --allow-purchase
dev: deployment dep_... started
  (the same change list)
dev: deployment dep_... SUCCEEDED
== diff --stage dev (again)
Stage dev (tenant <dev tenant id>)
  No changes.

Summary: 0 to create, 0 to update, 0 to delete, 0 permission changes
== diff --stage prod --fail-on-widen
  (14 creates, 4 widen access)
Warnings:
  - PhoneNumber ReturnsLine: no company number meets the requirement and the stage does not allow buying one.
exit 3 : refused, prod would widen access
```

Deploys are matched on each resource's `logicalId`, so running `deploy` again is safe. Resources you
remove from the project are deleted only with `--prune`.

## Mock mode (no keys, nothing leaves your machine)

The stub in [`../../_stub`](../../_stub) plays the deploy API and remembers what each stage has, for one run.
It owns one pretend number, in area code 206, so the 425 line is a purchase:

```bash
python ../../_stub/mockrun.py --expect "POST /clients/deploy/apply" --expect-output "WILL PURCHASE" -- bash mock-run.sh
```

On Windows (PowerShell), with the bash that comes with Git for Windows:

```powershell
python ..\..\_stub\mockrun.py --expect "POST /clients/deploy/apply" --expect-output "WILL PURCHASE" -- "$env:ProgramFiles\Git\bin\bash.exe" mock-run.sh
```

It prints the output above and `[mockrun] PASS`. The refusals use the CLI's exit codes: 3 when a change
widens access (it wins when both apply, because access is checked first), 4 when a change costs money.
The deploy action reports the same codes in its `exit-code` and `reason` outputs. The prod diff shows the stage guard: prod sets
`allowPhonePurchase: false`, so it warns that no company number meets the requirement. In a real prod
tenant you would get the number first, and deploy binds it. **Needs real keys to fully run:** a deploy key per
tenant (`AUTESSA_DEPLOY_KEY_DEV`, `AUTESSA_DEPLOY_KEY_PROD`).

A tenant that already has `Orders`, and a table column the project dropped, shows the other two refusals:

```bash
STUB_EXISTING=Orders STUB_DROPPED_COLUMNS=ReturnPolicies.legacyCode python ../../_stub/mockrun.py \
  --expect "POST /clients/deploy/apply" --expect-output "DELETES DATA" -- bash mock-adopt.sh
```

On Windows (PowerShell), with the bash that comes with Git for Windows:

```powershell
$env:STUB_EXISTING = "Orders"
$env:STUB_DROPPED_COLUMNS = "ReturnPolicies.legacyCode"
python ..\..\_stub\mockrun.py `
  --expect "POST /clients/deploy/apply" --expect-output "DELETES DATA" -- "$env:ProgramFiles\Git\bin\bash.exe" mock-adopt.sh
Remove-Item Env:STUB_EXISTING, Env:STUB_DROPPED_COLUMNS
```

The diff marks `ADOPT` and `DELETES DATA`. `deploy` exits 5 until you pass `--adopt`, and 6 until you pass `--allow-destructive`.

## Versions

`@autessa/cdk`, `@autessa/agents` and `@autessa/core` come from packed tarballs in [`../../../deps/js/`](../../../deps/js) until
they are on npm; the app pins `react@19.3.1` and `vite@8.3.5`. See [`../../../deps/README.md`](../../../deps/README.md)
to switch to registry versions. If you copy this project into your own repo, copy those tarballs too
(or wait for the npm release) so `npm ci` works in CI.
