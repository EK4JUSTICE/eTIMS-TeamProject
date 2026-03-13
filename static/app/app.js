const { useEffect, useState } = React;

function Card({ title, children }) {
  return React.createElement(
    "div",
    { className: "card" },
    React.createElement("h2", null, title),
    children
  );
}

function App() {
  const [heartbeat, setHeartbeat] = useState(null);
  const [lowStock, setLowStock] = useState([]);
  const [invoices, setInvoices] = useState([]);

  useEffect(() => {
    fetch("/api/heartbeat/").then((r) => r.json()).then(setHeartbeat);
    fetch("/api/low-stock/").then((r) => r.json()).then((data) => setLowStock(data.low_stock || []));
    fetch("/api/invoices/").then((r) => r.json()).then((data) => setInvoices(data.invoices || []));
  }, []);

  return React.createElement(
    "div",
    { className: "shell" },
    React.createElement("header", { className: "hero" },
      React.createElement("h1", null, "eTIMS Proxy — React Console"),
      React.createElement("p", null, "Auto-sync compliance view for dukas, chemists, wholesalers.")
    ),
    React.createElement("section", { className: "grid" },
      React.createElement(Card, { title: "Heartbeat" },
        heartbeat
          ? React.createElement(
              "ul",
              { className: "list" },
              React.createElement("li", null, `Plan: ${heartbeat.plan}`),
              React.createElement("li", null, `Sent: ${heartbeat.sent}`),
              React.createElement("li", null, `Pending: ${heartbeat.pending}`),
              React.createElement("li", null, `Failed: ${heartbeat.failed}`)
            )
          : React.createElement("p", null, "Loading...")
      ),
      React.createElement(Card, { title: "Low Stock" },
        lowStock.length
          ? React.createElement(
              "ul",
              { className: "list" },
              lowStock.map((row, idx) =>
                React.createElement("li", { key: idx }, `${row.item} @ ${row.branch}: ${row.quantity}`)
              )
            )
          : React.createElement("p", null, "No low stock alerts.")
      ),
      React.createElement(Card, { title: "Recent Invoices" },
        invoices.length
          ? React.createElement(
              "ul",
              { className: "list" },
              invoices.map((inv, idx) =>
                React.createElement("li", { key: idx }, `${inv.number} · KES ${inv.total} · ${inv.payment_status}`)
              )
            )
          : React.createElement("p", null, "No invoices yet.")
      )
    )
  );
}

ReactDOM.createRoot(document.getElementById("root")).render(React.createElement(App));
