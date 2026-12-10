// The whole "returns desk" tenant, built with the Autessa CDK: tables, a shared AutessaScript type and
// tool, an agent, a phone line, a React app, and who may use what. Preview: `npx autessa-cdk diff --stage dev`.
import { Agent, App, Grant, PhoneNumber, Project, Role, SecretRef, Table, Tool, Type } from '@autessa/cdk';

const project = new Project({ name: 'returns-desk', description: 'A returns agent with a policy knowledge base and a staff portal' });
const greeting = project.variable('greeting', { description: 'How the agent opens each chat' });

// Tables
const orders = new Table(project, 'Orders', {
  columns: [
    { name: 'orderId', type: 'SHORT_TEXT', indexed: true },
    { name: 'customerEmail', type: 'SHORT_TEXT' },
    { name: 'total', type: 'FLOAT' },
    { name: 'deliveredOn', type: 'SHORT_TEXT' },
  ],
});
const policies = new Table(project, 'ReturnPolicies', {
  columns: [
    { name: 'title', type: 'SHORT_TEXT' },
    { name: 'body', type: 'LONG_TEXT' },
  ],
  vectorize: ['body'],
  knowledgeBase: true,
});

// A secret the tool reads at run time, by name only. The value lives in Autessa Secrets, never in code.
const carrierToken = new SecretRef(project, 'CarrierApiToken', { name: 'carrier-api-token' });

// A shared AutessaScript type (types/), kept in the company's script library
new Type(project, 'ReturnWindow', { source: 'types/return-window.as', description: 'Return-window rules shared by refund tools' });

// An AutessaScript tool (source in tools/)
const checkRefund = new Tool(project, 'CheckRefundEligibility', {
  source: 'tools/check-refund-eligibility.as',
  description: 'Decide whether an order can be refunded, and whether a manager must approve it',
  inputSchema: {
    type: 'object',
    properties: { total: { type: 'number' }, daysSinceDelivery: { type: 'integer' } },
    required: ['total', 'daysSinceDelivery'],
  },
  secrets: [carrierToken],
});

// A table tool, and an AutessaScript tool that calls it by {{ref:...}}
new Tool(project, 'OrdersQuery', {
  description: 'Read orders',
  tool: { toolConfig: { toolType: 'AUTESSADB_QUERY_TABLE', config: { tableId: 'Orders', whereGroups: '@@{whereGroups}', orderBy: '@@{orderBy}', pageSize: '@@{pageSize}' } } },
});
new Tool(project, 'LookupOrder', {
  source: 'tools/lookup-order.as',
  description: 'Find an order and where it is',
  inputSchema: { type: 'object', properties: { orderId: { type: 'string' } }, required: ['orderId'] },
  secrets: [carrierToken],
});

// The agent
const agent = new Agent(project, 'ReturnsAgent', {
  agent: { instructions: `Start with: "${greeting}". Help customers return orders. Check eligibility before promising a refund.` },
  tools: [checkRefund],
  table: policies,
});

// A phone line for the agent. The company has no 425 number yet, so deploy would buy one: the diff
// marks it WILL PURCHASE, and deploy needs --allow-purchase plus allowPhonePurchase: true on the stage.
new PhoneNumber(project, 'ReturnsLine', {
  requirement: { country: 'US', areaCode: '425', capabilities: ['VOICE'] },
  routing: { agent },
  greeting: greeting.token,
});

// A React app for staff (apps/portal: deploy uploads its source, and Autessa builds it when it publishes)
const portal = new App(project, 'StaffPortal', { dir: 'apps/portal', agents: [agent], tables: [orders], auth: { mode: 'COMPANY_MEMBERS' } });

// Permissions
// Which table rows support staff see: ORDERS_READ is every row of Orders, read-only.
new Role(project, 'SupportStaff', { name: 'Support staff', permissions: ['ORDERS_READ'] });
new Grant(project, 'SupportUsesAgent', { principal: { companyRole: 'Developer' }, resource: agent, level: 'USE' });
new Grant(project, 'SupportEditsPolicies', { principal: { companyRole: 'Developer' }, resource: policies, level: 'EDIT' });
new Grant(project, 'SupportOpensPortal', { principal: { companyRole: 'Developer' }, resource: portal, level: 'VIEW' });

export default project;
