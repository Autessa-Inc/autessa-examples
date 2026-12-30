// A bike shop's repair desk agent, in code: one agent, the tool it calls, and its firewall.
//   npm test              run tests/ offline (the model is stubbed)
//   npm run chat          talk to it here, on Autessa's models (tools run on your machine)
//   npm run diff          see what a deploy would change
//   npm run deploy
import { Agent, Project, Tool } from '@autessa/cdk';

const project = new Project({ name: 'repair-desk' });

const lookupRepair = new Tool(project, 'LookupRepair', {
  source: 'tools/lookup-repair.as',
  description: 'Look up a bike repair ticket by its id. Returns its status, the bike and the day it is ready.',
  inputSchema: {
    type: 'object',
    properties: { ticketId: { type: 'string', description: 'The repair ticket id, for example R1001' } },
    required: ['ticketId'],
  },
});

new Agent(project, 'RepairDesk', {
  instructions:
    'You answer questions about bike repairs. Look the ticket up before you answer, keep replies to one or two sentences, and never read out payment details.',
  model: 'small',
  tools: [lookupRepair],
  // The agent's own firewall config: stop prompt injection, and stop the step when a check can't run.
  firewall: { ifACheckCantRun: 'BLOCK', userInputs: { promptInjection: 'BLOCK' } },
});

export default project;
