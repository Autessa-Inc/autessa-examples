// Looks up a bike repair ticket. The sample tickets keep the example self-contained;
// swap them for a table query when you add a Repairs table.
const tickets = {
  R1001: { status: 'READY', bike: 'blue city hybrid', readyOn: '2026-03-02' },
  R1002: { status: 'IN_PROGRESS', bike: 'green gravel bike', readyOn: '2026-03-06' },
};
const ticketId = String(variables.get('ticketId') || '').trim().toUpperCase();
const ticket = tickets[ticketId];
response.setResponse(JSON.stringify(ticket
  ? { found: true, ticketId: ticketId, status: ticket.status, bike: ticket.bike, readyOn: ticket.readyOn }
  : { found: false, ticketId: ticketId }));
