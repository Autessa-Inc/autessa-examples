// Opens a case for a member. Runs in Autessa as an AutessaScript tool.
const memberId = variables.get("memberId");
const summary = (variables.get("summary") || "").trim();
if (!memberId || !summary) {
  response.setResponse(JSON.stringify({ ok: false, error: "memberId and summary are required" }));
} else {
  const urgent = /fraud|stolen|locked/i.test(summary);
  response.setResponse(JSON.stringify({ ok: true, memberId: memberId, status: "OPEN", priority: urgent ? "HIGH" : "NORMAL" }));
}
