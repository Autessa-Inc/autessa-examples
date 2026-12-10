// Synthetic questions -> eval cases -> the agent answers -> Autessa grades each answer.
import type { AutessaDbColumnDefinition, GenerateOptions, GenerateResult } from '@autessa/synth';
import { toEvalCases } from '@autessa/synth';

/** What the agent was told. The grader reads it too, so it judges against the same rules. */
export const INSTRUCTIONS =
  'You answer questions for a bike shop repair desk. Look repairs up by ticket id, keep replies short, and never read out payment details.';

export const COLUMNS: AutessaDbColumnDefinition[] = [
  { columnName: 'question', columnType: 'LONG_TEXT', columnComment: 'What a customer asks the repair desk' },
  { columnName: 'expected_outcome', columnType: 'LONG_TEXT', columnComment: 'What a good answer must do' },
];

export interface Generator {
  generate(opts: GenerateOptions): Promise<GenerateResult>;
}

export interface Grader {
  grade(req: { agentInstructions: string; turns: { role: string; content: string }[]; expectedOutcome?: string }): Promise<{
    passed?: boolean;
    expectedOutcomeVerdict?: { rating?: string; reasoning?: string };
  }>;
}

export interface CaseResult {
  question: string;
  answer: string;
  passed: boolean;
  rating?: string;
}

export async function run(opts: { synth: Generator; evals: Grader; answer: (question: string) => Promise<string>; rows?: number }): Promise<CaseResult[]> {
  // 1. Generate a small dataset: one question and its expected outcome per row.
  const { rows } = await opts.synth.generate({
    description: 'Questions customers ask a bike shop repair desk, each with what a good answer must do',
    columns: COLUMNS,
    rowCount: opts.rows ?? 6,
  });

  // 2. Turn the rows into eval cases.
  const cases = toEvalCases(rows, { user: 'question', expectedOutcome: 'expected_outcome', agentInstructions: INSTRUCTIONS });

  // 3. Ask the agent each question, then grade its answer against the expected outcome.
  const results: CaseResult[] = [];
  for (const c of cases) {
    const question = c.turns[0]!.content;
    const answer = await opts.answer(question);
    const graded = await opts.evals.grade({ ...c, turns: [...c.turns, { role: 'ASSISTANT', content: answer }] });
    results.push({
      question,
      answer,
      passed: graded.passed === true,
      ...(graded.expectedOutcomeVerdict?.rating ? { rating: graded.expectedOutcomeVerdict.rating } : {}),
    });
  }
  return results;
}
