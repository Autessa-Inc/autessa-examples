// A tiny React app: members open a case. Autessa serves it and connects it to the member-helper agent.
const { useState } = React;
const h = React.createElement;

function Portal() {
  const [summary, setSummary] = useState("");
  const [sent, setSent] = useState(false);
  return h("div", { className: "card" },
    h("h1", null, "Member portal"),
    sent
      ? h("p", null, "Thanks. A support specialist will follow up.")
      : h("form", { onSubmit: (e) => { e.preventDefault(); setSent(summary.trim().length > 0); } },
          h("label", null, "What do you need help with? ",
            h("input", { value: summary, onChange: (e) => setSummary(e.target.value) })),
          " ",
          h("button", { type: "submit" }, "Open a case")));
}

ReactDOM.createRoot(document.getElementById("root")).render(h(Portal));
