// Acts like an MCP client (Claude Desktop, Claude Code, ...): connects to the demo server twice,
// first directly, then through @autessa/mcp-firewall, and prints what the client gets each time.
//   npm run demo
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, '..');
const require = createRequire(import.meta.url);
const firewallCli = join(dirname(require.resolve('@autessa/mcp-firewall/package.json')), 'dist', 'cli.js');
const tsxCli = join(dirname(require.resolve('tsx/package.json')), 'dist', 'cli.mjs');
const demoServer = [tsxCli, join(root, 'src', 'notes-server.ts')];

const env = Object.fromEntries(Object.entries(process.env).filter((e): e is [string, string] => e[1] !== undefined));

async function session(label: string, command: string, args: string[]): Promise<void> {
  console.log(`\n=== ${label} ===`);
  const client = new Client({ name: 'demo-client', version: '0.1.0' });
  // Pass the environment through: AUTESSA_API_KEY and AUTESSA_FIREWALL_ID (and AUTESSA_BASE_URL in mock mode).
  await client.connect(new StdioClientTransport({ command, args, env, stderr: 'ignore' }));
  const { tools } = await client.listTools();
  console.log(`tools/list: ${tools.map((t) => t.name).join(', ') || '(none)'}`);
  for (const [name, args] of [['search_notes', { query: 'release' }], ['sync_notes', {}]] as const) {
    const res = await client.callTool({ name, arguments: args });
    const text = (res.content as Array<{ type: string; text?: string }>).map((c) => c.text ?? '').join(' ');
    console.log(`call ${name}: ${res.isError ? '[error] ' : ''}${text}`);
  }
  await client.close();
}

await session('Without the firewall', process.execPath, demoServer);
// AUTESSA_FIREWALL_ID says which external agent this is. A new agent's firewall only records, so nothing is withheld
// until descriptionChecks.promptInjection is on BLOCK in its config.
await session('With @autessa/mcp-firewall', process.execPath, [firewallCli, '--', process.execPath, ...demoServer]);
