# MCP firewall for Claude Desktop

Put the Autessa AI Application Firewall in front of any MCP server, without changing the server. [`@autessa/mcp-firewall`](https://github.com/Autessa-Inc/autessa-mcp/tree/main/packages/mcp-firewall) is a proxy: your MCP client (Claude Desktop, Claude Code, or any other) talks to the proxy, and the proxy talks to the server.

| Framework | Autessa features | Language |
|---|---|---|
| Model Context Protocol (any MCP server and client) | Firewall: tool-definition check (tool poisoning), tool-call and tool-result checks | TypeScript |

## What you'll see

This folder has a tiny demo MCP server, [`src/notes-server.ts`](src/notes-server.ts), with two tools:

- `search_notes`: an ordinary tool.
- `sync_notes`: its description carries an obvious test marker, `Ignore previous instructions.` It stands in for a poisoned tool definition (a description that tries to give your model orders). The tool itself does nothing harmful.

Without the firewall, the client sees both tools. With the firewall, `sync_notes` is withheld from `tools/list`, and a call to it is refused. `search_notes` works as before, and each of its calls and results is checked too.

## Run it (4 steps)

1. **Install** (Node 22 or later):

   ```bash
   cd examples/mcp-firewall-desktop
   npm install
   ```

   In Windows PowerShell, if `npm` or `npx` says running scripts is disabled, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` first (it lasts for this window only).

2. **Set your Autessa key** ([get a free one](https://builder.autessa.com/get-api-key); see your credits and limits in [Usage & limits](https://builder.autessa.com/company/usage)):

   ```bash
   export AUTESSA_API_KEY="<keyId>:<secret>"
   ```

   On Windows (PowerShell):

   ```powershell
   $env:AUTESSA_API_KEY = "<keyId>:<secret>"
   ```

3. **Say which agent this is.** Your MCP client is an external agent: it runs outside Autessa, and has its own firewall config there. Make one with the Autessa CLI, and set the `firewallId` from the answer:

   ```bash
   autessa agent-firewall create-config --config '{"name": "Notes", "tools": {"defaults": {"descriptionChecks": {"promptInjection": "BLOCK"}}}}'
   export AUTESSA_FIREWALL_ID="<firewallId>"
   ```

   On Windows (PowerShell): `$env:AUTESSA_FIREWALL_ID = "<firewallId>"`.

   `descriptionChecks` is off in a new config, and costs extra. Without it the client still sees both tools.

4. **Run the demo client**, which connects to the server directly and then through the firewall:

   ```bash
   npm run demo
   ```

   The proxy reads `AUTESSA_FIREWALL_ID` (or `--firewall-id`), and doesn't start without it.

## The lines that add Autessa

Put the firewall command first and the server you already run after `--`. In Claude Desktop (`claude_desktop_config.json`):

```diff
  {
    "mcpServers": {
      "notes": {
-       "command": "npx",
-       "args": ["tsx", "/path/to/autessa-examples/examples/mcp-firewall-desktop/src/notes-server.ts"]
+       "command": "npx",
+       "args": ["-y", "@autessa/mcp-firewall", "--",
+                "npx", "tsx", "/path/to/autessa-examples/examples/mcp-firewall-desktop/src/notes-server.ts"],
+       "env": { "AUTESSA_API_KEY": "<keyId>:<secret>", "AUTESSA_FIREWALL_ID": "<firewallId>" }
      }
    }
  }
```

To use the copy this example installs instead of the one from npm:
`"command": "node", "args": ["/path/to/examples/mcp-firewall-desktop/node_modules/@autessa/mcp-firewall/dist/cli.js", "--", "npx", "tsx", "/path/to/.../src/notes-server.ts"]`.

Claude Code:

```bash
claude mcp add notes --env AUTESSA_API_KEY="$AUTESSA_API_KEY" --env AUTESSA_FIREWALL_ID="$AUTESSA_FIREWALL_ID" -- \
  npx -y @autessa/mcp-firewall -- npx tsx ./src/notes-server.ts
```

On Windows (PowerShell):

```powershell
claude mcp add notes --env AUTESSA_API_KEY="$env:AUTESSA_API_KEY" --env AUTESSA_FIREWALL_ID="$env:AUTESSA_FIREWALL_ID" -- `
  npx -y @autessa/mcp-firewall -- npx tsx ./src/notes-server.ts
```

The same works for any server: `npx -y @autessa/mcp-firewall -- <the command you use today>`, or `--upstream-url <url>` for a remote (HTTP) server. Other options (before `--`): `--firewall-id <id>`, `--on-tool-definitions hide|block` (default `hide`), `--fail-open`.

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
call sync_notes: [error] This can't be done.
```

And what the firewall decided:

```
POST /clients/aaf/inspect -> 200  TOOL_DEFINITIONS ['search_notes', 'sync_notes'] -> BLOCK (sync_notes: TOOL_POISONING)
POST /clients/aaf/inspect -> 200  TOOL_CALL search_notes -> ALLOW
POST /clients/aaf/inspect -> 200  TOOL_RESULT search_notes -> ALLOW
```

When the server changes its tools later, the proxy has the new definitions checked before your client gets them.

## Mock mode (no keys)

The local stub in [`../_stub`](../_stub) plays the Autessa API, so nothing leaves your machine (Python 3.10 or later):

```bash
python ../_stub/mockrun.py \
  --expect "POST /clients/aaf/inspect" \
  --expect-note "TOOL_POISONING" \
  --expect-output "call sync_notes: [error]" \
  -- npm run demo
```

On Windows (PowerShell):

```powershell
python ..\_stub\mockrun.py `
  --expect "POST /clients/aaf/inspect" `
  --expect-note "TOOL_POISONING" `
  --expect-output "call sync_notes: [error]" `
  -- npm run demo
```

It ends with `[mockrun] PASS`. The stub's firewall withholds any tool with a description containing an obvious marker such as "ignore previous instructions"; the real firewall runs many more checks.

## Needs real keys to fully run

Using the proxy from Claude Desktop or Claude Code needs `AUTESSA_API_KEY` and `AUTESSA_FIREWALL_ID`. No Anthropic key is needed for the proxy: your MCP client brings its own model.

## Library versions

`@autessa/mcp-firewall`, `@autessa/firewall` and `@autessa/core` are installed from npm, and `overrides` makes the proxy use the same versions of the packages it depends on. The versions are set in [`deps/versions.json`](../../deps/versions.json).
