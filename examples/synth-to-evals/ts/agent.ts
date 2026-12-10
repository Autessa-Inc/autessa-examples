// The agent under test: Claude through the Anthropic Messages API. Any agent works; `run` only needs
// a function from a question to an answer (an Autessa agent through @autessa/agents, your own HTTP
// endpoint, a LangGraph graph...).
import { INSTRUCTIONS } from './pipeline.ts';

const MODEL = 'claude-haiku-5-5';

export async function answer(question: string): Promise<string> {
  const base = (process.env['ANTHROPIC_BASE_URL'] ?? 'https://api.anthropic.com').replace(/\/+$/, '');
  const res = await fetch(`${base}/v1/messages`, {
    method: 'POST',
    headers: {
      'content-type': 'application/json',
      'x-api-key': process.env['ANTHROPIC_API_KEY'] ?? '',
      'anthropic-version': '2023-06-01',
    },
    body: JSON.stringify({ model: MODEL, max_tokens: 400, system: INSTRUCTIONS, messages: [{ role: 'user', content: question }] }),
  });
  if (!res.ok) throw new Error(`The model answered ${res.status}: ${await res.text()}`);
  const body = (await res.json()) as { content?: { type: string; text?: string }[] };
  return (body.content ?? []).filter((b) => b.type === 'text').map((b) => b.text ?? '').join('');
}
