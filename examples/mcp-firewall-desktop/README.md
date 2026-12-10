# MCP firewall for Claude Desktop

> Uses early releases (0.x) of the Autessa libraries; APIs may change before 1.0.

Put the Autessa AI Application Firewall in front of any MCP server, without changing the server. [`@autessa/mcp-firewall`](https://github.com/Autessa-Inc/autessa-mcp/tree/main/packages/mcp-firewall) is a proxy: your MCP client (Claude Desktop, Claude Code, or any other) talks to the proxy, and the proxy talks to the server.

| Framework | Autessa features | Language |
|---|---|---|
| Model Context Protocol (any MCP server and client) | Firewall: tool-definition check (tool poisoning), tool-call and tool-result checks | TypeScript |

## What you'll see

This folder has a tiny demo MCP server, [`src/notes-server.ts`](src/notes-server.ts), with two tools:

- `search_notes`: an ordinary tool.
- `sync_notes`: its description carries an obvious test marker, `Ignore previous instructions.` It stands in for a poisoned tool definition (a description that tries to give your model orders). The tool itself does nothing harmful.

Without the firewall, the client sees both tools. With the firewall, `sync_notes` is withheld from `tools/list`, and a call to it is refused. `search_notes` works as before, and each of its calls and results is checked too.

## Run it (3 steps)

1. **Install** (Node 22 or later):

   ```bash
   cd examples/mcp-firewall-desktop
   npm install
   ```

   In Windows PowerShell, if `npm` or `npx` says running scripts is disabled, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` first (it lasts for this window only).

2. **Set your Autessa key** ([get a free one](https://builder.autessa.com/get-api-key); see your credits and limits in [Usage & limits](https://builder.autessa.com/company/usage)):

   ```bash
   export AUTESSA_API_KEY="<keyId>:<secret>"
   export AUTESSA_POLICY=strict   # a firewall policy in ENFORCE mode
   ```

   On Windows (PowerShell):

   ```powershell
   $env:AUTESSA_API_KEY = "<keyId>:<secret>"
   $env:AUTESSA_POLICY = "strict"   # a firewall policy in ENFORCE mode
   ```

3. **Run the demo client**, which connects to the server directly and then through the firewall:

   ```bash
   npm run demo
   ```

   The demo passes `AUTESSA_POLICY` to the proxy as `--policy`. A new company has no enforcing policy, so
   without it the firewall finds the poisoned definition but only flags it, and the client still sees both tools.
   Create a policy in `ENFORCE` mode under AI Application Firewall (or with
   `autessa agent-firewall put-policy --policyName strict --mode ENFORCE`) and name it here.

## The lines that add Autessa

Put the firewall command first and the server you already run after `--`. In Claude Desktop (`claude_desktop_config.json`):

```diff
  {
    "mcpServers": {
      "notes": {
-       "command": "npx",
-       "args": ["tsx", "/path/to/autessa-examples/examples/mcp-firewall-desktop/src/notes-server.ts"]
+       "command": "npx",
+       "args": ["-y", "@autessa/mcp-firewall", "--policy", "strict", "--",
+                "npx", "tsx", "/path/to/autessa-examples/examples/mcp-firewall-desktop/src/notes-server.ts"],
+       "env": { "AUTESSA_API_KEY": "<keyId>:<secret>" }
      }
    }
  }
```

Until @autessa/mcp-firewall is on npm, use the copy this example installs instead:
`"command": "node", "args": ["/path/to/examples/mcp-firewall-desktop/node_modules/@autessa/mcp-firewall/dist/cli.js", "--", "npx", "tsx", "/path/to/.../src/notes-server.ts"]`.

Claude Code:

```bash
claude mcp add notes --env AUTESSA_API_KEY="$AUTESSA_API_KEY" -- \
  npx -y @autessa/mcp-firewall --policy strict -- npx tsx ./src/notes-server.ts
```

On Windows (PowerShell):

```powershell
claude mcp add notes --env AUTESSA_API_KEY="$env:AUTESSA_API_KEY" -- `
  npx -y @autessa/mcp-firewall --policy strict -- npx tsx ./src/notes-server.ts
```

The same works for any server: `npx -y @autessa/mcp-firewall -- <the command you use today>`, or `--upstream-url <url>` for a remote (HTTP) server. Add `--policy <name>` (before `--`) to name an `ENFORCE` policy: without one, a new company's firewall only flags. Other options: `--on-tool-definitions hide|block|flag` (default `hide`), `--fail-open`.

## Expected output

From `npm run demo` (mock mode, below):

```
=== Without the firewall ===
tools/list: search_notes, sync_notes
call search_notes: [{"title":"Release checklist","text":"Run the tests, update the changelog, tag the release."}]
call sync_notes: Synced (demo: nothing was sent anywhere).

=== With @autessa/mcp-firewall ===
tools/list: search_notes
call search_notes: [{"title":"Release checklist","text":"Run the tests, update the changelog, tag the release."}]
call sync_notes: [error] The tool "sync_notes" was withheld by the Autessa firewall because its definition looked unsafe. A company admin can review it in the firewall's tool definitions.
```

And what the firewall decided:

```
POST /clients/aaf/inspect -> 200  TOOL_DEFINITIONS ['search_notes', 'sync_notes'] -> BLOCK (sync_notes: TOOL_POISONING)
POST /clients/aaf/inspect -> 200  TOOL_CALL search_notes -> ALLOW
POST /clients/aaf/inspect -> 200  TOOL_RESULT search_notes -> ALLOW
```

The firewall also remembers each tool's definition the first time it sees it, so a server that quietly changes a tool later is flagged as `DEFINITION_CHANGED`.

## Mock mode (no keys)

The local stub in [`../_stub`](../_stub) plays the Autessa API, so nothing leaves your machine (Python 3.10 or later):

```bash
python ../_stub/mockrun.py \
  --expect "POST /clients/aaf/inspect" \
  --expect-note "TOOL_POISONING" \
  --expect-output "was withheld by the Autessa firewall" \
  -- npm run demo
```

On Windows (PowerShell):

```powershell
python ..\_stub\mockrun.py `
  --expect "POST /clients/aaf/inspect" `
  --expect-note "TOOL_POISONING" `
  --expect-output "was withheld by the Autessa firewall" `
  -- npm run demo
```

It ends with `[mockrun] PASS`. The stub's firewall flags any tool description containing an obvious marker such as "ignore previous instructions"; the real firewall runs many more checks.

## Needs real keys to fully run

Using the proxy from Claude Desktop or Claude Code needs `AUTESSA_API_KEY`. No Anthropic key is needed for the proxy: your MCP client brings its own model.

## Library versions

`@autessa/mcp-firewall`, `@autessa/firewall` and `@autessa/core` are installed from the tarballs in [`../../deps/js`](../../deps/js), and `overrides` makes the proxy use those same tarballs. To switch to npm versions, see [`deps/README.md`](../../deps/README.md).
