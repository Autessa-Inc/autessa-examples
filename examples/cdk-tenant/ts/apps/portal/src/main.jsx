import { useState } from 'react';
import { createRoot } from 'react-dom/client';

// A tiny staff screen: check whether a return qualifies before talking to the customer.
// (In Autessa, the app would call the CheckRefundEligibility tool; this demo runs the same rule locally.)
function App() {
  const [total, setTotal] = useState('129.99');
  const [days, setDays] = useState('12');
  const eligible = Number(days) <= 30;
  const needsApproval = eligible && Number(total) > 100;
  return (
    <main style={{ fontFamily: 'system-ui, sans-serif', maxWidth: 420, margin: '2rem auto', padding: '0 16px' }}>
      <h1>Returns Portal</h1>
      <label>Order total ($) <input value={total} onChange={(e) => setTotal(e.target.value)} /></label>
      <br />
      <label>Days since delivery <input value={days} onChange={(e) => setDays(e.target.value)} /></label>
      <p>
        {eligible ? 'Eligible for a refund.' : 'Not eligible: more than 30 days.'}
        {needsApproval ? ' A manager must approve it.' : ''}
      </p>
    </main>
  );
}

createRoot(document.getElementById('root')).render(<App />);
