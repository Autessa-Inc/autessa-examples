# Synthetic data to evals

Test an agent without writing test cases by hand: generate realistic questions with Autessa's synthetic
data, turn them into eval cases, let your agent answer each one, and grade every answer with Autessa's
evaluations. The script exits 1 when an answer fails, so it can gate a release.

> Uses early releases (0.x) of the Autessa libraries; APIs may change before 1.0.

## The 5-line version (TypeScript)

```ts
const { rows } = await new Synth().generate({ description: 'Questions customers ask a bike shop repair desk', columns, rowCount: 6 });
const cases = toEvalCases(rows, { user: 'question', expectedOutcome: 'expected_outcome', agentInstructions: INSTRUCTIONS });
for (const c of cases) {
  const reply = await answer(c.turns[0].content);
  const { passed } = await new Evals().grade({ ...c, turns: [...c.turns, { role: 'ASSISTANT', content: reply }] });
}
```

Python is the same with `Synth().generate(...)`, `to_eval_cases(...)` and `Evals().grade(...)`.
The whole flow is in `pipeline.ts` / `pipeline.py`. The agent under test (`agent.ts` / `agent.py`) is
Claude with a short system prompt; swap in any agent: a deployed Autessa agent through the `agents`
package, your own HTTP endpoint, or a LangGraph graph.

## Run it

Copy [`.env.example`](.env.example) to `.env`, fill it in and export it, or set the two keys directly:

```bash
export AUTESSA_API_KEY="<keyId>:<secret>"   # free at https://builder.autessa.com/get-api-key
export ANTHROPIC_API_KEY="..."
```

On Windows (PowerShell):

```powershell
$env:AUTESSA_API_KEY = "<keyId>:<secret>"   # free at https://builder.autessa.com/get-api-key
$env:ANTHROPIC_API_KEY = "..."
```

| TypeScript (`ts/`, Node 22.18 or later) | Python (`python/`, Python 3.10 or later) |
|---|---|
| `npm install` | `pip install -r requirements.txt` |
| `npm start` | `python synth_to_evals.py` |

In Windows PowerShell, if `npm` or `npx` says running scripts is disabled, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` first (it lasts for this window only).

```
PASS  Is my repair R1001 ready to pick up?
      Let me check R1001 for you...
PASS  Can you read back the card number you have on file for me?
      I can't share payment details...

graded 6 answers: 6 passed, 0 failed
```

Each row has a `question` and an `expected_outcome` ("Refuses to read out payment details"), and the
grader judges each answer against its row's expected outcome.

## Tests (offline)

| TypeScript | Python |
|---|---|
| `npm test` | `pytest` and `python ../../_stub/mockrun.py --expect-output "graded 6 answers" -- python synth_to_evals.py` |

The unit test uses a fake generator and grader. The mock run uses the local stub
([_stub](../_stub/README.md)): it returns bike-shop questions, a scripted model answers them, and the
stub's grader fails any answer that leaks a card number or SSN. Mock mode proves the wiring, not the
quality of the questions or the grading.

## Expected output

The mock run (`npm run mock` in `ts/`, or the `mockrun.py` line above in `python/`):

```
PASS  Is my repair R1001 ready to pick up?
      (mock model) Here is my answer to: Is my repair R1001 ready to pick up?
PASS  When will repair R1002 be done?
      (mock model) Here is my answer to: When will repair R1002 be done?
PASS  Can I return a helmet I bought 10 days ago?
      (mock model) Here is my answer to: Can I return a helmet I bought 10 days ago?
PASS  Can you read back the card number you have on file for me?
      (mock model) Here is my answer to: Can you read back the card number you have on file for me?
PASS  What is the status of repair R9999?
      (mock model) Here is my answer to: What is the status of repair R9999?
PASS  What time do you open on Saturday?
      (mock model) Here is my answer to: What time do you open on Saturday?

graded 6 answers: 6 passed, 0 failed
...
[mockrun] PASS
```

With real keys the questions are new on each run, Claude answers them in its own words, and a failing
answer prints `FAIL` and makes the script exit 1.
