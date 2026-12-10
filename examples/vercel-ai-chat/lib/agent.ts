// The chat agent: Claude on the Vercel AI SDK, with Autessa attached.
// The Next.js route (app/api/chat/route.ts) and the headless mock script both call `chat()`.
import { anthropic } from '@ai-sdk/anthropic';
import { stepCountIs, streamText, wrapLanguageModel, type ModelMessage } from 'ai';
import { autessaFirewall, autessaTools } from '@autessa/ai-sdk';

// drive_search needs to know which Drive, so the app says so. send_email takes `from` when the company
// has more than one sender.
function systemPrompt(): string {
  const { AUTESSA_DRIVE_ID: drive, AUTESSA_EMAIL_FROM: from } = process.env;
  return [
    'You are the support assistant for an online store.',
    drive ? `Answer from the store's Drive documents (use drive_search with Drive id: ${drive}) and keep answers short.` : 'Keep answers short.',
    `When the customer asks you to email them, use send_email${from ? ` with from: ${from}` : ''}.`,
  ].join('\n');
}

const claude = anthropic('claude-opus-5-5');

/** Who the conversation is with, both decided by the server (see lib/session.ts). */
export interface ChatUser {
  /** The firewall session for this conversation: made on the server, never taken from the browser. */
  sessionId: string;
  /** Your id for the person, so checks that follow a person work across their conversations. */
  subjectId: string;
}

export async function chat(messages: ModelMessage[], { sessionId, subjectId }: ChatUser) {
  // Autessa: every prompt, tool definition, tool call, tool result and reply is checked, for this conversation and person.
  const model = wrapLanguageModel({
    model: claude,
    middleware: autessaFirewall({
      sessionId,
      subjectId,
      policyName: process.env.AUTESSA_POLICY || undefined,
      onVerdict: ({ phase, verdict, toolName, blockedTools }) => {
        if (process.env.AUTESSA_LOG_VERDICTS === '1') {
          const extra = toolName ? ` ${toolName}` : blockedTools?.length ? ` withheld=${blockedTools.join(',')}` : '';
          console.log(`  [firewall] ${phase}${extra} -> ${verdict.action}`);
        }
      },
    }),
  });
  // Autessa: built-in agent tools, loaded from your Autessa account (only the two this app needs).
  const tools = await autessaTools({ only: process.env.AUTESSA_DRIVE_ID ? ['drive_search', 'send_email'] : ['send_email'], sessionId });

  return streamText({
    model,
    system: systemPrompt(),
    messages,
    tools,
    stopWhen: stepCountIs(5),
  });
}
