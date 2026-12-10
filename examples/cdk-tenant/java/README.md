# Autessa CDK: a member-services tenant (Java)

> Uses early releases (0.x) of the Autessa libraries; APIs may change before 1.0.

A whole Autessa tenant in one Java class: two tables, a shared AutessaScript type, a tool, an agent with a firewall policy and its own phone line, a secret referenced by name, a small React app, roles, grants, row-level security and an API key scope. The same project deploys to two stages, `dev` and `prod`, each its own tenant. Every diff marks changes that give someone more access with `WIDENS`, and changes that cost money with `WILL PURCHASE`.


## Test it first (no account)

```bash
mvn autessa-cdk:test                                # tests/cases.test.yaml, against a local fake Autessa
mvn autessa-cdk:test -Dautessa.beforeDeploy=true    # what a deploy would refuse, offline
mvn autessa-cdk:dev                                 # the portal on http://localhost:5400/
```

On Windows (PowerShell):

```powershell
mvn autessa-cdk:test
mvn autessa-cdk:test "-Dautessa.beforeDeploy=true"
mvn autessa-cdk:dev
```

PowerShell splits an unquoted Maven option such as `-Dautessa.stage=dev` at the first dot, so quote each `-D` option that has a dot in it, as above.

## What you'll see

- `autessa-cdk:diff` lists what would be created in `dev`, with the new role and the three new grants marked `WIDENS` and the phone line marked `WILL PURCHASE`: the company has no 425 number yet, so deploy would buy one.
- `autessa-cdk:deploy` refuses that purchase until you add `-Dautessa.allowPurchase=true`, and the stage must also set `allowPhonePurchase: true` (only `dev` does).
- With both allows, `autessa-cdk:deploy` uploads the type and tool sources and the app bundle, applies the change, and waits for it.
- A second `autessa-cdk:diff` finds nothing to change: deploys are matched on logical ids, so they are safe to repeat.

## Run it (3 steps)

1. Install the Autessa Java libraries once (not on Maven Central yet; see [deps/java/pom.xml](../../../deps/java/pom.xml)):
   ```bash
   git clone https://github.com/Autessa-Inc/autessa-java && (cd autessa-java && ./mvnw install -DskipTests)
   ```

   On Windows (PowerShell):

   ```powershell
   git clone https://github.com/Autessa-Inc/autessa-java
   Push-Location autessa-java
   .\mvnw.cmd install -DskipTests
   Pop-Location
   ```
2. Put your company ids in [autessa.stages.yaml](autessa.stages.yaml) and export one deploy key per stage (a company admin creates them in Autessa):
   ```bash
   export AUTESSA_DEPLOY_KEY_DEV=...  AUTESSA_DEPLOY_KEY_PROD=...
   ```

   On Windows (PowerShell):

   ```powershell
   $env:AUTESSA_DEPLOY_KEY_DEV = "..."
   $env:AUTESSA_DEPLOY_KEY_PROD = "..."
   ```
3. Preview, then deploy:
   ```bash
   mvn autessa-cdk:diff   -Dautessa.stage=dev
   mvn autessa-cdk:deploy -Dautessa.stage=dev -Dautessa.allowWiden=true -Dautessa.allowPurchase=true
   ```

   On Windows (PowerShell):

   ```powershell
   mvn autessa-cdk:diff   "-Dautessa.stage=dev"
   mvn autessa-cdk:deploy "-Dautessa.stage=dev" "-Dautessa.allowWiden=true" "-Dautessa.allowPurchase=true"
   ```
   Set the `member-crm-token` secret in each tenant (Autessa > Secrets) first: deploy checks it exists, and never reads or creates it.
   `mvn autessa-cdk:build` writes `.autessa/manifest.json` without any key.

## The lines that are Autessa

The project is [MemberServices.java](src/main/java/com/example/members/MemberServices.java). It is listed in [META-INF/services/com.autessa.cdk.AutessaProject](src/main/resources/META-INF/services/com.autessa.cdk.AutessaProject) so the plugin finds it. The heart of it:

```diff
+    p.secret("crm-token", "member-crm-token");                 // a name only, never a value
+    p.type("member-tier").name("MemberTier").source("types/member_tier.as");
+    Tool openCase = p.tool("open-case").source("tools/open_case.as").inputSchema(...);
+    Agent helper = p.agent("member-helper")
+        .instructions("You help members with their accounts. ...")
+        .model(model.ref()).tools(openCase).knowledge(cases).firewallPolicy(policy);
+    p.phoneNumber("member-line").country("US").areaCode("425").routeTo(helper).greeting(greeting.ref());
+    p.app("member-portal").dir("apps/member-portal").entry("index.html").agents(helper);
+
+    p.role("support-staff").name("Support staff").permissions("CASES_READ");
+    p.grant("staff-use-helper").companyRole("Developer").on(helper).level(Grant.Level.USE);
+    p.grant("leads-edit-members").companyRole("Manager").on(members).level(Grant.Level.EDIT);
```

[pom.xml](pom.xml) adds the Autessa CDK and its Maven plugin:

```diff
+    <dependency>
+      <groupId>com.autessa</groupId>
+      <artifactId>autessa-cdk</artifactId>
+    </dependency>
 ...
+      <plugin>
+        <groupId>com.autessa</groupId>
+        <artifactId>autessa-cdk-maven-plugin</artifactId>
+      </plugin>
```

Files:

| Path | What it is |
|---|---|
| `types/member_tier.as` | A shared AutessaScript type, saved in the company's script library |
| `tools/open_case.as` | The AutessaScript tool source |
| `apps/member-portal/` | The React app (no build step; React from a pinned CDN build) |
| `autessa.stages.yaml` | The `dev` and `prod` stages, their tenants, deploy-key env names, variables and `allowPhonePurchase` |
| `mock-run.sh` | The mock run below |
| `mock-adopt.sh` | The mock run for a tenant that already has resources |
| `deploy.yml.example` | A GitHub workflow: diff on every pull request with preview-only keys, deploy dev then prod on merge with deploy keys kept in GitHub environments |

## Expected output

From the mock run below (`bash mock-run.sh`):

```
== autessa-cdk:diff (dev)
Built 8 resource(s) and 4 file(s) to .autessa/manifest.json
!! WILL PURCHASE: this deploy would buy a phone number (costs money) on dev (YOUR_DEV_COMPANY_ID) !!
Stage dev (YOUR_DEV_COMPANY_ID): 15 to create, 0 to update, 0 to delete, 0 unchanged
  + Table            members                schema
  + Table            cases                  schema
  + SecretRef        crm-token              description, name
  + Type             member-tier            description, name, source
  + Tool             open-case              inputSchema, source, tool
  + Agent            member-helper          agent, autessaDbTableRef, toolRefs
  + PhoneNumber      member-line            WILL PURCHASE a US number in area code 425 (monthly charge applies)
  + role             support-staff          role support-staff level none -> CASES_READ   WIDENS
  + Grant            grant:ROLE:Developer->member-helper ROLE:Developer level none -> USE   WIDENS
  + Grant            grant:ROLE:Developer->cases ROLE:Developer level none -> VIEW   WIDENS
  + Grant            grant:ROLE:Manager->members ROLE:Manager level none -> EDIT   WIDENS
  + RowLevelSecurity f2b49985               role, rowPredicate, table, writeCheck
  + ApiKeyScope      portal-key             keyName, resources
  + App              member-portal          files, name
  + FirewallPolicy   member-policy          agent, setting
4 changes widen access (marked WIDENS). Review before you deploy.
1 change WILL PURCHASE (costs money). deploy refuses it unless allowPurchase is set, and the stage must set allowPhonePurchase: true.
== autessa-cdk:deploy (dev) without allowWiden or allowPurchase
Refused: a change widens access. Not deploying to dev (YOUR_DEV_COMPANY_ID): 4 change(s) widen access (marked WIDENS above). Review them, then deploy with allowWiden. To deploy it anyway, rerun with -Dautessa.allowWiden=true.
maven exit 1 (CLIs and the deploy action: exit 3) : refused, new grants widen access (checked before the purchase)
== autessa-cdk:deploy (dev) with allowWiden, without allowPurchase
Refused: a change costs money (WILL PURCHASE). Not deploying to dev (YOUR_DEV_COMPANY_ID): 1 change(s) cost money (marked WILL PURCHASE above). Review them, then deploy with allowPurchase. To deploy it anyway, rerun with -Dautessa.allowPurchase=true.
maven exit 1 (CLIs and the deploy action: exit 4) : refused, the member-line number costs money
== autessa-cdk:deploy (dev) with allowWiden and allowPurchase
Deployment dep_4c8e8a418f started on dev (YOUR_DEV_COMPANY_ID)
Deployment dep_4c8e8a418f on dev (YOUR_DEV_COMPANY_ID) SUCCEEDED
== autessa-cdk:diff (dev, again)
Stage dev (YOUR_DEV_COMPANY_ID): no changes (15 unchanged)
```

`autessa-cdk:deploy` refuses changes that widen access unless you add `-Dautessa.allowWiden=true`, and changes that cost money unless you add `-Dautessa.allowPurchase=true`. Add `-Dautessa.failOnWiden` to fail a CI diff whenever access widens. Each refusal fails the build with its own message naming the flag to add (Maven exits 1); the TS and Python CLIs and the deploy action report the same refusals as exit 3 (widens access, which wins when both apply) and exit 4 (costs money).

## Mock mode (no keys, nothing leaves your machine)

The [stub](../../_stub) plays the deploy API and remembers what each stage has for the length of the run. It owns one pretend number, in area code 206, so the 425 line is a purchase:

```bash
python ../../_stub/mockrun.py --expect "POST /clients/deploy/apply" --expect-output "WILL PURCHASE" -- bash mock-run.sh
```

On Windows (PowerShell), with the bash that comes with Git for Windows:

```powershell
python ..\..\_stub\mockrun.py --expect "POST /clients/deploy/apply" --expect-output "WILL PURCHASE" -- "$env:ProgramFiles\Git\bin\bash.exe" mock-run.sh
```

It prints the output above and `[mockrun] PASS`.

A tenant that already has `members`, and a table column the project dropped, shows the other two refusals:

```bash
STUB_EXISTING=members STUB_DROPPED_COLUMNS=cases.legacyCode python ../../_stub/mockrun.py \
  --expect "POST /clients/deploy/apply" --expect-output "DELETES DATA" -- bash mock-adopt.sh
```

On Windows (PowerShell), with the bash that comes with Git for Windows:

```powershell
$env:STUB_EXISTING = "members"
$env:STUB_DROPPED_COLUMNS = "cases.legacyCode"
python ..\..\_stub\mockrun.py `
  --expect "POST /clients/deploy/apply" --expect-output "DELETES DATA" -- "$env:ProgramFiles\Git\bin\bash.exe" mock-adopt.sh
Remove-Item Env:STUB_EXISTING, Env:STUB_DROPPED_COLUMNS
```

The diff marks `ADOPT` and `DELETES DATA`. `autessa-cdk:deploy` is refused until you add `-Dautessa.adopt=true` and `-Dautessa.allowDestructive=true`.

## What needs real keys

A real diff or deploy needs a deploy key per stage (`AUTESSA_DEPLOY_KEY_DEV`, `AUTESSA_DEPLOY_KEY_PROD`), your company ids in `autessa.stages.yaml`, and the `member-crm-token` secret in each tenant. `autessa-cdk:build` needs nothing.
