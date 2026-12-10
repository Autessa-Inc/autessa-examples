/// <reference types="@autessa/autessascript-types" />
// @ts-check
// Refunds are allowed within 30 days of delivery; over $100 a manager must approve.
const total = Number(variables.get('total'));
const days = Number(variables.get('daysSinceDelivery'));
if (!Number.isFinite(total) || !Number.isFinite(days)) {
  response.setResponse(JSON.stringify({ error: 'total and daysSinceDelivery are required' }));
} else {
  const eligible = days <= 30;
  response.setResponse(JSON.stringify({
    eligible,
    needsApproval: eligible && total > 100,
    reason: eligible ? 'Within the 30-day window.' : 'More than 30 days since delivery.',
  }));
}
