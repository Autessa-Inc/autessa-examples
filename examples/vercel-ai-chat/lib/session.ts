// Who is chatting, and which conversation it is. Both are decided here on the server: the firewall's
// session id is never taken from the browser, so a user can't pick one, reuse one, or share someone else's.
// A new chat still gets a new session, with fresh verification tries and no pending approval: locks and
// approvals belong to one conversation. To stop someone starting over, limit new conversations per user.
import { randomUUID } from 'node:crypto';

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

// One firewall session per conversation, made here. In memory for the demo; in your app, store it with the
// conversation (and drop it when the conversation ends).
const sessions = new Map<string, string>();

/**
 * The firewall session id for one of this user's conversations. The browser's chat id only says which of the
 * user's own conversations a message belongs to; it is never sent to Autessa.
 */
export function conversationSession(userId: string, chatId: unknown): string {
  if (typeof chatId !== 'string' || !chatId) return randomUUID();
  const key = `${userId}:${chatId}`;
  let sessionId = sessions.get(key);
  if (!sessionId) {
    sessionId = randomUUID();
    sessions.set(key, sessionId);
  }
  return sessionId;
}
