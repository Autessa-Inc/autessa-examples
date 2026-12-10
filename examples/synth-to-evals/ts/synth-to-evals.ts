// Generate test questions with Autessa's synthetic data, have the agent answer them, and grade each
// answer with Autessa's evaluations. Exits 1 when any answer fails, so it can gate a release.
//   AUTESSA_API_KEY=... ANTHROPIC_API_KEY=... node synth-to-evals.ts
import { Evals } from '@autessa/evals';
import { Synth } from '@autessa/synth';
import { answer } from './agent.ts';
import { run } from './pipeline.ts';

const results = await run({ synth: new Synth(), evals: new Evals(), answer });

for (const r of results) {
  console.log(`${r.passed ? 'PASS' : 'FAIL'}  ${r.question}`);
  console.log(`      ${r.answer.slice(0, 160)}`);
}
const passed = results.filter((r) => r.passed).length;
console.log(`\ngraded ${results.length} answers: ${passed} passed, ${results.length - passed} failed`);
process.exitCode = passed === results.length ? 0 : 1;
