// Who is chatting, which conversation it is, and what was said in it. All of it is kept here on the server. The firewall's
// session id is never taken from the browser, so a user can't pick one, reuse one, or share someone else's. Nor is the
// history, so nobody can put words in the assistant's mouth.
// What the firewall holds, and a passed verification, belong to one conversation. Wrong answers and a lockout follow
// the person, so they need a real id from your sign-in.
import { randomUUID } from 'node:crypto';
import type { ModelMessage } from 'ai';

const USER_COOKIE = 'demo-user';
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/**
 * The person chatting, sent to the firewall as `subjectId` so checks that follow a person (unusual requests,
 * sensitive-records limits) see the same person in every conversation.
 *
 * This demo has no sign-in, so the server gives each browser a random id in an httpOnly cookie on its first
 * message. In your app, use your signed-in user's id from your own session or token instead.
 */
export function currentUser(req: Request): { userId: string; setCookie?: string } {
  const cookie = req.headers.get('cookie') ?? '';
  const found = cookie.split(/;\s*/).find((c) => c.startsWith(`${USER_COOKIE}=`))?.slice(USER_COOKIE.length + 1);
  if (found && UUID.test(found)) return { userId: found };
  const userId = randomUUID();
  return { userId, setCookie: `${USER_COOKIE}=${userId}; Path=/; HttpOnly; SameSite=Lax` };
}

/** One conversation: its firewall session, and everything said in it. */
export interface Conversation {
  sessionId: string;
  messages: ModelMessage[];
}

// In memory for the demo. In your app, store them in your database (and drop one when the conversation ends).
const conversations = new Map<string, Conversation>();

/**
 * One of this user's conversations. The browser's chat id only says which of the user's own conversations a message
 * belongs to; it is never sent to Autessa.
 */
export function conversation(userId: string, chatId: unknown): Conversation {
  if (typeof chatId !== 'string' || !chatId) return { sessionId: randomUUID(), messages: [] };
  const key = `${userId}:${chatId}`;
  let found = conversations.get(key);
  if (!found) {
    found = { sessionId: randomUUID(), messages: [] };
    conversations.set(key, found);
  }
  return found;
}
