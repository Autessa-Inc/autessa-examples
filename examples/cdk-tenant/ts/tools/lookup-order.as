/// <reference types="@autessa/autessascript-types" />
// @ts-check
// Looks up an order through the table tool, then asks the carrier where it is.
const found = JSON.parse(tools.invokeById('{{ref:OrdersQuery}}', JSON.stringify({
  whereGroups: [{ conditions: [{ columnName: 'orderId', operator: 'EQUALS', value: variables.get('orderId') }] }],
})));
const row = found.rows && found.rows[0];
if (!row) {
  response.setResponse(JSON.stringify({ found: false }));
} else {
  const res = JSON.parse(api.get(JSON.stringify({
    endpoint: 'https://carrier.example/v1/track/' + variables.get('orderId'),
    headers: { Authorization: 'Bearer ' + secrets.ref('carrier-api-token') },
  })));
  console.log('carrier answered', res.statusCode);
  response.setResponse(JSON.stringify({
    found: true,
    total: row.columnData.total.floatValue,
    tracking: res.statusCode === 200 ? JSON.parse(res.body).status : 'unknown',
  }));
}
