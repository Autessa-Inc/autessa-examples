import { chat } from '../../../lib/agent';
import { conversation, currentUser } from '../../../lib/session';

export const maxDuration = 60;

/** The new message's text. Nothing else in it is used, so a browser can't send a message of the assistant or a tool's result. */
function textOf(message: unknown): string {
  const parts = (message as { parts?: unknown } | null)?.parts;
  if (!Array.isArray(parts)) return '';
  return parts.map((p) => (p?.type === 'text' && typeof p.text === 'string' ? p.text : '')).join('');
}

export async function POST(req: Request) {
  const { id, message }: { id?: string; message?: unknown } = await req.json();
  const text = textOf(message);
  if (!text.trim()) return new Response('Send a message with text.', { status: 400 });
  // Autessa: the user, the conversation's session id and what was said before come from the server, not from the request.
  const { userId, setCookie } = currentUser(req);
  const { sessionId, messages } = conversation(userId, id);
  const asked = { role: 'user' as const, content: text };
  const result = await chat([...messages, asked], {
    sessionId,
    subjectId: userId,
    onAnswer: (answer) => void messages.push(asked, ...answer),
  });
  void result.consumeStream(); // the answer is kept also when the browser goes away
  return result.toUIMessageStreamResponse(setCookie ? { headers: { 'set-cookie': setCookie } } : undefined);
}
