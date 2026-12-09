// BenchmarkMonitor local prototype UI. Display + forms only: all state comes from /api/state (a replay of the
// append-only event log over the read-only reference); all verdicts/groups/ranks come from the IndustryOR evaluator.
(function () {
  const $ = s => document.querySelector(s);
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const cap = s => s ? s.charAt(0).toUpperCase() + s.slice(1) : s;
  const FRAME = ["problem_set", "n_problems", "answer_key", "tolerance", "grading_overrides", "sampling_protocol", "test_contact"];
  const VERDICT = { no: "Not comparable", uncertain: "Cannot be confirmed", yes: "Comparable", yes_with_inferred: "Comparable only under assumptions" };
  const VIEW_LABEL = { strict: "strict view: stated evidence only", inclusive: "assumption-inclusive view: stated evidence plus named assumptions" };
  const S = { tab: "board", view: "inclusive", sel: null, cmpArmed: false, cmpB: null, form: null, D: null, cmp: null };
  const statusKind = st => st === "stated" ? "stated" : (st || "").endsWith("inferred") ? "inferred" : st === "conflicting" ? "conflicting" : "unknown";

  async function api(path, body) {
    const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.statusText);
    return j;
  }
  function toast(msg, err) { const t = $("#toast"); t.textContent = msg; t.className = "toast" + (err ? " err" : ""); t.hidden = false; setTimeout(() => t.hidden = true, err ? 5000 : 2500); }
  const actor = () => $("#actor").value.trim();
  async function act(path, body, ok) {
    try { const r = await api(path, Object.assign({ actor: actor() }, body)); if (ok) toast(ok); await load(); return r; }
    catch (e) { toast(e.message, true); return null; }
  }

  async function load() {
    try { S.D = await api("/api/state"); }
    catch (e) {
      $("#benchMeta").textContent = "not connected";
      $("#board").innerHTML = `<div class="state err"><b>Could not load the monitor state.</b><br>${esc(e.message)}<br><br>
        Start the local server from the repository root, then reload this page:<br><code>python3 -m monitor.server --demo-seed</code></div>`;
      return;
    }
    render();
  }
  const rec = id => S.D.records.find(r => r.id === id);
  function placementOf(id, view) {
    const V = S.D.views[view || S.view];
    for (const g of V.groups) { const row = g.rows.find(x => x.id === id); if (row) return { rank: row.rank, size: g.rows.length, setting: g.setting }; }
    return null;
  }
  const pendingCorr = () => S.D.corrections.filter(c => c.status === "pending" || c.status === "needs_evidence");

  // ------------------------------------------------------------ leaderboard
  function renderBoard() {
    const rows = S.D.records.filter(r => (r.settings.find(s => s.field === "metric") || {}).value?.startsWith("accuracy"));
    $("#board").innerHTML = `<h2>All reported accuracy results</h2>
      <p class="note"><b>Not a ranking.</b> This list is sorted by the printed number alone, across papers that use different answer keys, tolerances and problem sets. Valid rankings exist only inside <b>Comparable groups</b>.</p>
      <div class="legend"><b>Settings evidence</b>
        <span><span class="dots"><i class="stated"></i></span>stated in the paper</span>
        <span><span class="dots"><i class="inferred"></i></span>inferred</span>
        <span><span class="dots"><i class="unknown"></i></span>unknown</span>
        <span><span class="dots"><i class="conflicting"></i></span>conflicting</span>
        <span>· Select a row to inspect its provenance, flag it or propose a correction.</span></div>
      <table class="lb"><thead><tr><th>#</th><th>Method · base model</th><th>Reported in</th><th>Settings evidence</th><th>Status</th><th style="text-align:right">Score</th></tr></thead><tbody>
      ${rows.map((r, i) => {
        const sets = r.settings.filter(s => FRAME.includes(s.field));
        const pend = r.corrections.filter(c => c.status === "pending" || c.status === "needs_evidence").length;
        const tags = [r.open_flags.length ? `<span class="tag flag">${r.open_flags.length} flag</span>` : "",
          pend ? `<span class="tag pend">${pend} pending</span>` : "",
          r.operational_status === "seeded_test_error" ? `<span class="tag seed">seeded test error</span>` : "",
          r.operational_status === "corrected_in_operational_db" ? `<span class="tag corr">corrected</span>` : ""].join("");
        return `<tr class="row ${S.sel === r.id ? "sel" : ""} ${S.cmpB === r.id ? "cmpB" : ""}" data-id="${r.id}" tabindex="0" aria-selected="${S.sel === r.id}"><td class="rank">${i + 1}</td>
          <td class="meth"><b>${esc(r.method)}</b><span class="bm">${esc(r.base_model || "")}</span></td><td>${esc(r.paper)} · ${esc(r.table)}</td>
          <td><span class="dots">${sets.map(s => `<i class="${statusKind(s.status)}"></i>`).join("")}</span></td><td>${tags}</td><td class="score">${esc(r.score)}</td></tr>`;
      }).join("")}</tbody></table>`;
    document.querySelectorAll("#board tr.row").forEach(tr => {
      tr.addEventListener("click", () => onRow(tr.dataset.id));
      tr.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onRow(tr.dataset.id); } });
    });
  }
  async function onRow(id) {
    if (S.cmpArmed && S.sel && id !== S.sel) { S.cmpB = id; S.cmpArmed = false; S.cmp = await api(`/api/compare?a=${S.sel}&b=${id}&view=${S.view}`); }
    else { S.sel = id; S.cmpB = null; S.cmpArmed = false; S.form = null; S.cmp = null; }
    render();
    revealInspector();
  }
  // On narrow screens the inspector is stacked below the list: bring it into view after a selection.
  const stacked = () => window.matchMedia("(max-width: 1100px)").matches;
  function revealInspector() { if (stacked()) $("#inspector").scrollIntoView({ block: "start" }); }

  // ------------------------------------------------------------ inspector
  function renderInspector() {
    const el = $("#inspector");
    if (!S.sel) { el.hidden = true; return; }
    el.hidden = false;
    const r = rec(S.sel);
    if (S.cmpB) { el.innerHTML = compareHtml(r, rec(S.cmpB)); bind(); return; }
    const pl = placementOf(r.id);
    const ref = Object.fromEntries(r.reference_settings.map(s => [s.field, s]));
    el.innerHTML = `<div class="kicker">Operational record · ${esc(r.id)}</div>
      <h3>${esc(r.method)} <span>${esc(r.score)}%</span></h3>
      <div class="srcline">arXiv ${esc(r.arxiv)} · ${esc(r.table)} · column “${esc(r.column)}” · runner ${esc(r.runner)} · origin ${esc(r.origin)}</div>
      ${r.differs_from_reference.length ? `<div class="place" style="background:#FFFBEF">Differs from the reference dataset in: <b>${esc(r.differs_from_reference.join(", "))}</b> (reference unchanged; see history)</div>` : ""}
      <div class="place">${pl ? `Rank <b>${pl.rank}</b> of ${pl.size} in “${esc(pl.setting)}”` : "Not placed in any comparable group"} <span class="bm">(${VIEW_LABEL[S.view]})</span></div>
      ${r.settings.map(s => { const changed = r.differs_from_reference.includes(s.field); return `<div class="set ${changed ? "changed" : ""}"><div class="k">${esc(cap(s.label))}</div>
        <div class="v">${esc(s.value)}${s.quote ? `<span class="q">“${esc(s.quote)}”${s.location ? " · " + esc(s.location) : ""}</span>` : ""}${!s.quote && s.inference ? `<span class="inf">${esc(s.inference)}</span>` : ""}
        ${changed ? `<span class="refv">reference: ${esc(ref[s.field].value)} (${esc(ref[s.field].status_label)})</span>` : ""}</div>
        <span class="badge ${s.status}">${esc(s.status_label)}</span></div>`; }).join("")}
      <div class="actions">
        <button class="btn" id="bFlag">Flag a problem</button>
        <button class="btn primary" id="bProp">Propose correction</button>
        <button class="btn ${S.cmpArmed ? "armed" : ""}" id="bCmp">${S.cmpArmed ? "Click another row…" : "Compare with…"}</button>
      </div>
      ${S.form === "flag" ? flagForm(r) : ""}${S.form === "prop" ? propForm(r) : ""}
      ${r.open_flags.length ? `<div class="sec"><h4>Open flags</h4>${r.open_flags.map(f => `<div class="hist"><b>${esc(f.field || "record")}</b>: ${esc(f.reason)} <span class="bm">— ${esc(f.raised_by)}, ${esc(f.flag_id)}</span></div>`).join("")}</div>` : ""}
      ${r.corrections.length ? `<div class="sec"><h4>Corrections</h4>${r.corrections.map(c => `<div class="hist ${c.status === "accepted" ? "correction" : ""}"><b>${esc(c.field)}</b> · ${esc(c.status)} · proposed by ${esc(c.proposed_by)} <span class="bm">${esc(c.correction_id)}</span></div>`).join("")}</div>` : ""}
      <div class="sec"><h4>Revision history (${r.history.length})</h4>${r.history.length ? r.history.map(h => `<div class="hist ${h.kind}">
        <b>rev ${h.rev}</b> · ${h.kind === "seeded" ? "<span class='tag seed'>seeded test error</span>" : "accepted correction"} · ${esc(h.field)} · by ${esc(h.actor)} · event #${h.seq}
        <div class="mono">old: ${esc(JSON.stringify(h.old?.value ?? h.old))}<br>new: ${esc(JSON.stringify(h.new?.value ?? h.new))}<br>reference: ${esc(JSON.stringify(h.reference_value?.value ?? h.reference_value))}</div></div>`).join("") : '<div class="bm">No changes. The operational record equals the reference record.</div>'}</div>`;
    bind();
  }
  function flagForm(r) {
    return `<form class="f" id="fFlag"><label>Field (optional)<select name="field"><option value="">whole record</option>${S.D.editable_fields.map(f => `<option>${f}</option>`).join("")}</select></label>
      <label>What looks wrong?<textarea name="reason" required></textarea></label><div><button class="btn primary">Raise flag</button></div></form>`;
  }
  function propForm(r) {
    const flags = r.open_flags;
    return `<form class="f" id="fProp">
      <label>Field<select name="field">${S.D.editable_fields.map(f => `<option ${f === "tolerance" ? "selected" : ""}>${f}</option>`).join("")}</select></label>
      <label>New value (JSON) — prefilled with the current operational field<textarea name="value"></textarea></label>
      <label>New status<select name="status">${["stated", "strongly_inferred", "weakly_inferred", "unknown", "conflicting"].map(s => `<option>${s}</option>`).join("")}</select></label>
      <label>Evidence: paper<input name="paper" value="${esc("arXiv:" + r.arxiv.replace(/v\d+$/, ""))}"></label>
      <label>Evidence: location (section / table / equation)<input name="location"></label>
      <label>Evidence: verbatim quote<input name="quote"></label>
      <label>Rationale<input name="rationale"></label>
      ${flags.length ? `<label>Resolves flag<select name="flag_id"><option value="">—</option>${flags.map(f => `<option value="${f.flag_id}" selected>${esc(f.flag_id)}: ${esc(f.reason.slice(0, 50))}</option>`).join("")}</select></label>` : ""}
      <div><button class="btn primary">Submit correction for review</button></div></form>`;
  }
  function prefill() {
    const f = $("#fProp"); if (!f) return;
    const set = () => { const cur = rec(S.sel).raw[f.field.value]; f.value.value = JSON.stringify(cur && "value" in cur ? cur.value : cur, null, 0);
      if (cur && cur.status) f.status.value = cur.status; };
    f.field.addEventListener("change", set); set();
  }
  function compareHtml(a, b) {
    const p = S.cmp || { verdict: "uncertain", reasons: [] };
    return `<div class="kicker">Comparability check · ${esc(VIEW_LABEL[S.view])}</div><h3>${esc(a.method)} ${esc(a.score)} vs ${esc(b.method)} ${esc(b.score)}</h3>
      <div class="verdict ${p.verdict}">${VERDICT[p.verdict]}</div>
      ${p.reasons.map(x => `<div class="set"><div class="k">${esc(x.field)}</div><div class="v">${esc(x.text)}</div><span class="badge ${x.verdict === "no" ? "conflicting" : "unknown"}">${esc(x.verdict)}</span></div>`).join("") || '<div class="bm">All settings compatible.</div>'}
      <div class="actions"><button class="btn" id="bBack">Back to record</button></div>`;
  }
  function bind() {
    const on = (id, fn) => { const e = $(id); if (e) e.addEventListener("click", fn); };
    on("#bFlag", () => { S.form = S.form === "flag" ? null : "flag"; render(); });
    on("#bProp", () => { S.form = S.form === "prop" ? null : "prop"; render(); });
    on("#bCmp", () => { S.cmpArmed = !S.cmpArmed; render(); });
    on("#bBack", () => { S.cmpB = null; S.cmp = null; render(); });
    const ff = $("#fFlag");
    if (ff) ff.addEventListener("submit", async e => { e.preventDefault();
      if (await act("/api/flag", { record_id: S.sel, field: ff.field.value, reason: ff.reason.value }, "Flag raised")) { S.form = null; render(); } });
    const fp = $("#fProp");
    if (fp) { prefill(); fp.addEventListener("submit", async e => { e.preventDefault();
      let v; try { v = JSON.parse(fp.value.value || "null"); } catch (err) { return toast("New value is not valid JSON", true); }
      const nv = { value: v, status: fp.status.value };
      if (fp.quote.value) nv.quote = fp.quote.value; if (fp.location.value) nv.location = fp.location.value;
      const ev = { paper: fp.paper.value, location: fp.location.value, quote: fp.quote.value };
      if (await act("/api/propose", { record_id: S.sel, field: fp.field.value, new_value: nv, evidence: ev, rationale: fp.rationale.value,
        flag_id: fp.flag_id ? fp.flag_id.value : null }, "Correction submitted for review")) { S.form = null; render(); } }); }
  }

  // ------------------------------------------------------------ groups
  function renderGroups() {
    const V = S.D.views[S.view];
    const n = V.groups.reduce((a, g) => a + g.rows.length, 0);
    $("#pane-groups").innerHTML = `<h2>Comparable groups: ${n} of ${S.D.records.length} results rankable</h2>
      <p class="sub">${S.view === "strict" ? "<b>Strict view.</b> Results are ranked together only when every relevant setting is stated and compatible." : "<b>Assumption-inclusive view.</b> Unstated settings may be filled by a named presumption; each chip names the assumption a result depends on."} Groups and ranks are recomputed by the evaluator after every accepted change. Switch views with <b>Ranking view</b> above.</p>
      <div class="groups">${V.groups.map((g, i) => `<div class="group"><div class="gh">Comparable group ${i + 1} · ${g.rows.length} results</div><div class="gs">${esc(g.setting)}</div>
        ${g.rows.map(x => { const r = rec(x.id); return `<div class="grow ${r.operational_status ? "hl" : ""}"><span class="r">${x.rank}</span><span><b>${esc(r.method)}</b> <span class="bm">${esc(r.base_model || "as reported in " + r.paper)}</span>
          ${r.operational_status === "seeded_test_error" ? '<span class="tag seed">seeded</span>' : r.operational_status ? '<span class="tag corr">corrected</span>' : ""}</span>
          <span>${x.inferred.map(f => `<span class="chip">${esc(f.replace("_", " "))}</span>`).join("")}</span><span class="s">${esc(r.score)}</span></div>`; }).join("")}</div>`).join("")
        || '<div class="card">No two results share fully compatible settings in this view.</div>'}</div>
      <div class="card"><b>Cannot be placed: ${V.unplaced.length} results</b><div class="meta">${V.unplaced.slice(0, 60).map(u => esc(u.id)).join(" · ")}</div></div>`;
  }

  // ------------------------------------------------------------ review queue
  function renderReview() {
    const list = S.D.corrections.slice().sort((a, b) => b.seq - a.seq);
    $("#pane-review").innerHTML = `<h2>Corrections</h2><p class="sub">Accepting applies the change to the operational record only, recomputes groups and rankings, and shows the difference. The proposer cannot accept their own correction. Evidence needs a paper, a location and a verbatim quote.</p>
      ${list.map(c => { const r = rec(c.record_id); const open = c.status === "pending" || c.status === "needs_evidence"; const last = c.evidence[c.evidence.length - 1] || {};
        return `<div class="card rc" data-c="${c.correction_id}">
        <div class="rc-head"><div><div class="kicker">Correction · ${esc(c.record_id)}</div>
          <div class="rc-title">${esc(r.method)} <span class="rc-score">${esc(r.score)}%</span></div></div>
          <div class="rc-tags">${r.operational_status === "seeded_test_error" ? '<span class="tag seed">seeded test error</span>' : ""}<span class="tag ${c.status === "accepted" ? "corr" : c.status === "rejected" ? "flag" : "pend"}">${esc(c.status)}</span></div></div>
        <div class="rc-diff"><span class="rc-k">${esc(cap(c.field.replace(/_/g, " ")))}</span><span class="val old">${esc(c.current_text)}</span><span class="arr">→</span><span class="val new">${esc(c.proposed_text)}</span></div>
        <div class="rc-ev">${c.evidence.map(e => `<div class="ev-loc">Evidence · ${esc(e.paper)} · ${esc(e.location || "no location")}</div><div class="ev-q">“${esc(e.quote || "no quote")}”</div>`).join("") || '<div class="ev-loc">No evidence</div>'}</div>
        <div class="meta rc-meta">Proposed by ${esc(c.proposed_by)} · ${esc(c.correction_id)}</div>
        <div class="meta rc-rat">Rationale: ${esc(c.rationale || "—")}</div>
        <details class="raw"><summary>Raw values</summary><div class="pre">current: ${esc(JSON.stringify(c.expected_current?.value ?? c.expected_current))}\nproposed: ${esc(JSON.stringify(c.new_value.value))} (${esc(c.new_value.status)})</div></details>
        ${c.reviews.map(v => `<div class="meta">→ ${esc(v.decision)} by ${esc(v.by)}: ${esc(v.note || "")}${v.quote_precheck ? " · quote pre-check: " + esc(v.quote_precheck.result) : ""}</div>`).join("")}
        ${open ? `<form class="f"><label>Note / rationale<input name="note"></label>
          ${c.status === "needs_evidence" ? `<label>Location<input name="location" value="${esc(last.location || "")}"></label><label>Quote<input name="quote" value="${esc(last.quote || "")}"></label>` : ""}
          <div class="actions">${c.status === "pending" ? `<button type="button" class="btn ok" data-a="accept">Accept</button><button type="button" class="btn" data-a="request">Request evidence</button>` : `<button type="button" class="btn primary" data-a="evidence">Add evidence</button>`}
          <button type="button" class="btn bad" data-a="reject">Reject</button></div></form>` : ""}</div>`; }).join("") || '<div class="card">No corrections yet. Select a record on the leaderboard to flag it or propose a correction.</div>'}`;
    document.querySelectorAll("#pane-review .card[data-c]").forEach(card => card.querySelectorAll("button[data-a]").forEach(b => b.addEventListener("click", async () => {
      const cid = card.dataset.c, f = card.querySelector("form"), note = f.note.value, c = S.D.corrections.find(x => x.correction_id === cid);
      if (b.dataset.a === "accept") { const d = await act("/api/accept", { correction_id: cid, rationale: note }, "Accepted; rankings recomputed"); if (d) showDiff(d); }
      if (b.dataset.a === "reject") await act("/api/reject", { correction_id: cid, rationale: note }, "Rejected");
      if (b.dataset.a === "request") await act("/api/request_evidence", { correction_id: cid, note }, "Evidence requested");
      if (b.dataset.a === "evidence") await act("/api/add_evidence", { correction_id: cid, evidence: { paper: (c.evidence[0] || {}).paper, location: f.location.value, quote: f.quote.value } }, "Evidence added");
    })));
  }
  const fmtP = p => !p || !p.group ? "not placed" : `rank ${p.rank}/${p.group_size} · ${p.setting}`;
  function showDiff(d) {
    const views = Object.keys(d.rankings);
    $("#diff").innerHTML = `<div class="kicker">Accepted correction · ${esc(d.correction_id)}</div><h2>${esc(d.record_id)} · ${esc(d.field)}</h2>
      <div class="pre">before: ${esc(JSON.stringify(d.old.value))}\nafter:  ${esc(JSON.stringify(d.new.value))}\nquote pre-check: ${esc(d.quote_precheck.result)}</div>
      ${views.map(v => `<h3>${v === "strict" ? "Strict view (stated evidence only)" : "Assumption-inclusive view"}: ${d.rankings[v].changed.length} placements changed · ${d.pairs[v].length} pairwise verdicts changed</h3>
        ${d.rankings[v].changed.length ? `<table><tr><th>Record</th><th>Before</th><th>After</th></tr>${d.rankings[v].changed.map(c => `<tr class="${c.id === d.record_id ? "focus" : ""}"><td>${esc(c.id)}${c.moved_group ? ' <span class="moved">moved group</span>' : ""}</td><td>${esc(fmtP(c.before))}</td><td>${esc(fmtP(c.after))}</td></tr>`).join("")}</table>` : '<div class="bm">No ranking changes.</div>'}`).join("")}
      <div class="actions"><button class="btn primary" id="bCloseDiff">Close</button></div>`;
    $("#diffwrap").hidden = false; $("#bCloseDiff").addEventListener("click", () => $("#diffwrap").hidden = true);
  }

  // ------------------------------------------------------------ missing papers
  function renderPapers() {
    const subs = S.D.submissions.slice().sort((a, b) => b.seq - a.seq);
    $("#pane-papers").innerHTML = `<h2>Missing-paper queue</h2><p class="sub">A submission creates a task only. Nothing is ingested automatically and no result enters a ranking until it has been annotated and reviewed.</p>
      <form class="f" id="fSub" style="max-width:640px"><label>arXiv id or URL<input name="paper_id"></label><label>Title<input name="title"></label><label>Why it belongs<input name="reason"></label><div><button class="btn primary">Submit paper</button></div></form>
      ${subs.map(s => `<div class="card" data-s="${s.submission_id}"><b>${esc(s.paper_key || s.title)}</b> · <span class="tag ${s.status === "queued" ? "pend" : "corr"}">${esc(s.status)}</span> · results: ${esc(s.results_status)}
        <div class="meta">${esc(s.title || "")} · ${esc(s.reason || "")} · submitted by ${esc(s.submitted_by)}${s.triaged_by ? " · triaged by " + esc(s.triaged_by) : ""}</div>
        ${s.status === "queued" ? `<div class="actions"><button class="btn ok" data-d="accepted_for_annotation">Accept for annotation</button><button class="btn" data-d="out_of_scope">Out of scope</button><button class="btn bad" data-d="rejected">Reject</button></div>` : ""}</div>`).join("") || '<div class="card">No submissions yet.</div>'}`;
    const f = $("#fSub");
    f.addEventListener("submit", async e => { e.preventDefault(); const r = await act("/api/submit_paper", { paper_id: f.paper_id.value, title: f.title.value, reason: f.reason.value }); if (r) toast("Submitted: " + r.status); });
    document.querySelectorAll("#pane-papers .card[data-s] button").forEach(b => b.addEventListener("click", () => act("/api/triage", { submission_id: b.closest(".card").dataset.s, decision: b.dataset.d }, "Triaged")));
  }

  // ------------------------------------------------------------ audit log
  async function renderLog() {
    const L = await api("/api/events");
    $("#pane-log").innerHTML = `<h2>Append-only event log (${L.events.length} events)</h2>
      <p class="sub">Hash chain: ${L.chain_problems.length ? "<b style='color:var(--red)'>" + esc(L.chain_problems.join("; ")) + "</b>" : "verified"} · reference SHA-256 at creation: <code>${esc(S.D.reference.reference_sha256)}</code></p>
      <table class="log"><tr><th>#</th><th>time</th><th>actor</th><th>type</th><th>payload</th><th>hash</th></tr>
      ${L.events.slice().reverse().map(e => `<tr><td>${e.seq}</td><td>${esc(e.ts)}</td><td>${esc(e.actor)}</td><td>${esc(e.type)}</td><td class="mono">${esc(JSON.stringify(e.payload).slice(0, 260))}</td><td class="mono">${esc(e.hash.slice(0, 12))}</td></tr>`).join("")}</table>`;
  }

  // ------------------------------------------------------------ shell
  function render() {
    const D = S.D;
    $("#benchMeta").textContent = `${D.records.length} results · ${D.n_events} events`;
    $("#nReview").textContent = pendingCorr().length || "";
    const sb = $("#seedbar");
    sb.hidden = !D.seeded.length;
    sb.innerHTML = D.seeded.length ? `<span class="lbl">Seeded-error demonstration</span>
      <span>${D.seeded.length} deliberately injected error(s) in the operational copy (${esc(D.seeded.map(s => s.record_id + " · " + s.field).join(", "))}). Not a research finding; the reference dataset is unchanged.</span>
      <button class="btn" id="bSeed" type="button">Inspect seeded record</button>` : "";
    const bs = $("#bSeed");
    if (bs) bs.addEventListener("click", () => { S.tab = "board"; S.sel = D.seeded[0].record_id; S.cmpB = null; S.cmpArmed = false; S.form = null; render();
      if (stacked()) { revealInspector(); return; }
      const tr = document.querySelector(`#board tr.row[data-id="${S.sel}"]`); if (tr) tr.scrollIntoView({ block: "center" }); });
    document.querySelectorAll("#tabs button").forEach(b => { b.classList.toggle("on", b.dataset.tab === S.tab); b.setAttribute("aria-selected", b.dataset.tab === S.tab); });
    document.querySelectorAll("#viewSeg button").forEach(b => { b.classList.toggle("on", b.dataset.view === S.view); b.setAttribute("aria-pressed", b.dataset.view === S.view); });
    document.querySelectorAll(".pane").forEach(p => p.classList.toggle("on", p.id === "pane-" + S.tab));
    $("#hint").textContent = S.tab === "board" && !S.sel ? "Select a result to inspect, flag or correct it" : "";
    if (S.tab === "board") { renderBoard(); renderInspector(); }
    if (S.tab === "groups") renderGroups();
    if (S.tab === "review") renderReview();
    if (S.tab === "papers") renderPapers();
    if (S.tab === "log") renderLog();
  }
  document.querySelectorAll("#tabs button").forEach(b => b.addEventListener("click", () => { S.tab = b.dataset.tab; render(); }));
  document.querySelectorAll("#viewSeg button").forEach(b => b.addEventListener("click", () => { S.view = b.dataset.view; S.cmpB = null; render(); }));
  window.__monitor = S;
  load();
})();
