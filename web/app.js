const $ = (s) => document.querySelector(s);
const el = (tag, text, cls = "") => {
  const n = document.createElement(tag);
  n.textContent = text;
  n.className = cls;
  return n;
};
let current = null,
  busy = false;
async function api(path, method = "GET", body) {
  const r = await fetch("/api" + path, {
    method,
    headers: { "Content-Type": "application/json" },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
  const data = await r.json();
  if (!r.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Invalid request. Check the fields.",
    );
  return data;
}
async function action(text, fn) {
  if (busy) return;
  busy = true;
  $("#notice").textContent = text;
  document.querySelectorAll("button").forEach((b) => (b.disabled = true));
  try {
    await fn();
    $("#notice").textContent = "";
  } catch (e) {
    $("#notice").textContent = e.message;
  } finally {
    busy = false;
    document.querySelectorAll("button").forEach((b) => (b.disabled = false));
  }
}
async function refresh() {
  const rows = await api(
    "/tickets?" +
      new URLSearchParams(
        Object.fromEntries(
          [
            ["status", $("#status").value],
            ["priority", $("#priority").value],
          ].filter(([, v]) => v),
        ),
      ),
  );
  const metrics = await api("/dashboard");
  $("#metrics").replaceChildren(
    ...["new", "review", "approved", "closed"].map((status) => {
      const m = el("div", "", "metric");
      m.append(
        el("span", status),
        el(
          "strong",
          metrics.status.find((r) => r.status === status)?.count ?? 0,
        ),
      );
      return m;
    }),
  );
  $("#tickets").replaceChildren(
    ...rows.map((row) => {
      const button = el(
        "button",
        "",
        "ticket" + (row.id === current?.id ? " selected" : ""),
      );
      button.append(
        el("strong", row.title),
        el("small", `${row.customer} / ${row.priority} / ${row.status}`),
      );
      button.onclick = () => action("Opening ticket...", () => open(row.id));
      return button;
    }),
  );
  if (!rows.length)
    $("#tickets").append(el("p", "No tickets in this view.", "empty"));
}
async function open(id) {
  current = await api("/tickets/" + id);
  render();
  await refresh();
}
function render() {
  const t = current;
  const target = $("#detail");
  const top = el("div", "", "heading");
  top.append(el("h2", t.title), el("span", t.status.toUpperCase(), "badge"));
  target.replaceChildren(
    top,
    el("p", t.customer, "muted"),
    el("p", t.description, "description"),
  );
  const tags = el("div", "", "classifications");
  tags.append(
    el("span", t.category, "tag"),
    el("span", t.priority, "tag " + t.priority),
  );
  if (t.analysis)
    tags.append(el("span", "Urgency: " + t.analysis.urgency, "tag"));
  target.append(tags);
  if (!["approved", "closed"].includes(t.status)) {
    const analyze = el(
      "button",
      t.analysis ? "Analyze again" : "Analyze with local AI",
      "primary",
    );
    analyze.onclick = () =>
      action("Classifying ticket and retrieving knowledge...", async () => {
        current = await api(`/tickets/${t.id}/analyze`, "POST");
        render();
        await refresh();
      });
    target.append(analyze);
  }
  if (t.analysis) {
    target.append(el("h3", "Detected intent"), el("p", t.analysis.intent));
    const sources = el("div");
    sources.append(el("h3", "Sources used"));
    t.analysis.sources.forEach((a) => {
      const d = el("details");
      d.append(el("summary", a.title), el("p", a.content));
      sources.append(d);
    });
    target.append(sources);
    const form = el("form", "", "suggestion");
    const label = el("label", "Customer response");
    const reply = el("textarea");
    reply.id = "reply";
    reply.value = t.reply;
    reply.required = true;
    reply.minLength = 10;
    reply.maxLength = 5000;
    reply.readOnly = t.status !== "review";
    label.append(reply);
    form.append(label);
    if (t.status === "review") {
      form.append(el("button", "Approve response", "primary"));
      form.onsubmit = (e) => {
        e.preventDefault();
        action("Saving reviewed response...", async () => {
          current = await api(`/tickets/${t.id}/approve`, "POST", {
            reply: reply.value,
          });
          render();
          await refresh();
        });
      };
    } else if (t.status === "approved")
      form.append(
        el("p", "Approved locally. No message has been sent.", "approval"),
      );
    target.append(form);
  }
  const actions = el("div", "", "actions");
  for (const [status, label] of [
    ["new", "Reopen ticket"],
    ["closed", "Close ticket"],
  ]) {
    if (t.status === status) continue;
    const b = el("button", label);
    b.onclick = () =>
      action("Updating status...", async () => {
        current = await api(`/tickets/${t.id}/status`, "PATCH", { status });
        render();
        await refresh();
      });
    actions.append(b);
  }
  target.append(actions);
  const history = el("div", "", "history");
  history.append(el("h3", "Ticket history"));
  t.history.forEach((event) => {
    const row = el("div", "", "event");
    row.append(
      el("time", new Date(event.created_at).toLocaleString()),
      el("strong", event.kind),
    );
    if (event.kind !== "analyzed") row.append(el("p", event.detail));
    history.append(row);
  });
  target.append(history);
}
$("#new").onclick = () => {
  $("#createForm").reset();
  $("#create .form-error").textContent = "";
  $("#create").showModal();
};
$("#close").onclick = () => $("#create").close();
$("#createForm").onsubmit = async (e) => {
  e.preventDefault();
  if (busy) return;
  const form = e.target;
  const submit =
    form.querySelector("[type=submit]") || form.querySelector(".primary");
  submit.disabled = true;
  try {
    const data = Object.fromEntries(new FormData(form));
    const ticket = await api("/tickets", "POST", data);
    $("#create").close();
    await action("Opening ticket...", () => open(ticket.id));
  } catch (err) {
    $("#create .form-error").textContent = err.message;
  } finally {
    submit.disabled = false;
  }
};
$("#sample").onclick = () =>
  action("Loading fictional ticket...", async () => {
    const t = await api("/samples", "POST");
    await open(t.id);
  });
for (const selector of ["#status", "#priority"])
  $(selector).onchange = () => action("Filtering tickets...", refresh);
action("Loading inbox...", async () => {
  await refresh();
  const articles = await api("/articles");
  $("#articles").replaceChildren(
    ...articles.map((a) => {
      const d = el("details");
      d.append(el("summary", a.title), el("p", a.content));
      return d;
    }),
  );
});
