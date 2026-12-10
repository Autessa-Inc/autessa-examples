import { convertToModelMessages, type UIMessage } from 'ai';
import { chat } from '../../../lib/agent';
import { conversationSession, currentUser } from '../../../lib/session';

export const maxDuration = 60;

export async function POST(req: Request) {
  const { id, messages }: { id?: string; messages: UIMessage[] } = await req.json();
  // Autessa: the user and the conversation's session id come from the server, not from the request body.
  const { userId, setCookie } = currentUser(req);
  const sessionId = conversationSession(userId, id);
  const result = await chat(await convertToModelMessages(messages), { sessionId, subjectId: userId });
  return result.toUIMessageStreamResponse(setCookie ? { headers: { 'set-cookie': setCookie } } : undefined);
}
