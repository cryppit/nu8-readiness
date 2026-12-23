// NU8 readiness page. Everything is built with text nodes (el), never innerHTML: row data stays text.
"use strict";
const STALE_MS = 8 * 60 * 60 * 1000;
const LABEL = { ready: "NU8 compatible", "in-review": "In review", "not-ready": "Not ready", watch: "Watch", unknown: "Unknown" };
const CSS = { ready: "fixed", "in-review": "in-review", "not-ready": "broken", watch: "watch", unknown: "unknown" };
const GLYPH = { ready: "✓", "in-review": "◐", "not-ready": "✗", watch: "!", unknown: "?" };
const MEANS = {
  ready: "The current source names NU8's branch ID 0x42E13092, or an NU8 change is merged or released, so it can build transactions for NU8. This says nothing about post-quantum addresses, which have their own column. On Mainnet it also needs a release that carries the Mainnet height, 3,685,000.",
  "in-review": "An NU8 change is open and not merged yet.",
  "not-ready": "The source names only earlier branch IDs, or an open issue shows the problem, and no fix is open.",
  watch: "No branch ID in the source either way: it comes from a node or the caller, or only a dated note exists.",
  unknown: "A lookup failed in the last check. A failed lookup never counts as ready or not ready.",
};
const ORDER = ["not-ready", "in-review", "watch", "unknown", "ready"];
const KIND = { blocker: "Issue", fix: "Fix", release: "Release", code: "Code", branch: "Branch ID", context: "Related", manual: "Note" };
const STATE = {
  open: "open", merged: "merged", closed: "closed, not merged", completed: "closed as done", not_planned: "closed as not planned",
  released: "published", absent: "not published", found: "found", not_found: "not found", error: "lookup failed", noted: "noted",
  nu8: "names NU8's 0x42E13092", none: "names no branch ID",
};
const SAPLING = {
  "adds-sapling": "Still adds Sapling",
  refuses: "Refuses Sapling deposits",
  enforces: "Enforces the rule",
};
// Post-quantum transparent addresses (ZIP 273), read by hand. A separate level from NU8 compatibility: a project
// without them still works after NU8 activates.
const PQ = { supports: "Supports", sends: "Pays only", testing: "In testing", validates: "Validates", "not-yet": "Not yet", "n/a": "Not applicable" };
const PQ_CSS = { supports: "fixed", sends: "in-review", testing: "in-review", validates: "fixed", "not-yet": "unknown", "n/a": "unknown" };
const PQ_GLYPH = { supports: "✓", sends: "◑", testing: "◐", validates: "✓", "not-yet": "–", "n/a": "–" };
const PQ_MEANS = {
  supports: "A stable release can create or derive, show, receive to and send from post-quantum transparent addresses.",
  sends: "It can pay a post-quantum address, but it cannot receive, hold or spend post-quantum coins yet.",
  testing: "The support is in a pre-release or a Testnet build, not in a stable release yet.",
  validates: "A node that checks and relays post-quantum transactions. It holds no keys, so it has no addresses.",
  "not-yet": "We read the source and found no post-quantum address support. It still works at NU8 if it is NU8 compatible.",
  "n/a": "The project has no transparent addresses at all, so post-quantum transparent addresses don't apply.",
  none: "Nobody has read this project's source for post-quantum addresses yet.",
};
const TALLY = { ready: "NU8 compatible", "in-review": "in review", "not-ready": "not ready", watch: "watch", unknown: "unknown" };
const DEADLINE_CSS = { scheduled: "scheduled", "not-set": "not-set", upcoming: "upcoming", passed: "passed" };
const DEADLINE_LABEL = { scheduled: "Scheduled", "not-set": "Not set", upcoming: "Upcoming", passed: "Passed" };
const DEADLINE_GLYPH = { scheduled: "✓", "not-set": "?", upcoming: "!", passed: "✓" };
let data = null;
let filter = "all";
let query = "";

function $(id) { return document.getElementById(id); }
function el(tag, attrs, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) n.setAttribute(k, v);
  for (const k of kids) if (k != null) n.append(k);
  return n;
}
function cell(status) {
  return el("span", { class: `cell c-${CSS[status] || status}`, title: `${LABEL[status] || status}: ${MEANS[status] || ""}`, "aria-hidden": "true" }, GLYPH[status] || "?");
}
function fmt(n) { return n == null ? "unavailable" : Number(n).toLocaleString("en-US"); }
function day(s) { return s ? s.slice(0, 10) : ""; }
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function short(d) { const m = /^(\d{4})-(\d\d)-(\d\d)/.exec(d || ""); return m ? `${+m[3]} ${MON[+m[2] - 1]}${m[1] === "2026" ? "" : ` ${m[1]}`}` : d || ""; }
function when(iso) { return iso.replace("T", " ").replace(/:\d\d(\.\d+)?Z$/, " UTC").replace("Z", " UTC"); }
function stale() { return !(Date.now() - Date.parse(data.checked_at) < STALE_MS); }

function stateText(s) {
  if (s.state === "older-only") return `names only earlier IDs (${(s.older || []).join(", ") || "older"})`;
  if (s.kind === "context" && (s.state === "completed" || s.state === "not_planned")) return "closed";
  return STATE[s.state] || s.state;
}

function signalItem(s) {
  const text = s.kind === "manual" ? s.label : (s.label || s.title);
  const linkText = s.ref || text;
  const what = el("span", { class: "what" }, stateText(s));
  if (text && text !== linkText) what.append(` · ${text}`);
  const d = s.kind === "manual" ? `checked ${short(s.checked)}` : short(day(s.updated_at));
  return el("li", {}, el("span", { class: "kind" }, KIND[s.kind] || s.kind),
    el("span", {}, el("a", { href: s.url, rel: "noopener" }, linkText), what), el("span", { class: "d" }, d));
}
function pqCell(r) {
  const k = r.pq ? r.pq.kind : "none";
  const label = r.pq ? PQ[k] || k : "Not checked";
  return el("span", { class: "pq", title: `Post-quantum addresses: ${label}. ${PQ_MEANS[k] || ""}` },
    el("span", { class: `cell c-${PQ_CSS[k] || "unknown"}`, "aria-hidden": "true" }, PQ_GLYPH[k] || "?"),
    el("span", { class: "pq-l" }, el("span", { class: "pq-k" }, "PQ addresses: "), label));
}
function pqItem(p) {
  return el("li", {}, el("span", { class: "kind" }, "PQ"),
    el("span", {}, el("a", { href: p.source, rel: "noopener" }, PQ[p.kind] || p.kind), el("span", { class: "what" }, p.text)),
    el("span", { class: "d" }, `checked ${short(p.checked)}`));
}
function evidenceItem(e) {
  return el("li", {}, el("span", { class: "kind" }, "Read"),
    el("span", {}, el("a", { href: e.url, rel: "noopener" }, e.label), el("span", { class: "what pin" }, "pinned commit or tag")),
    el("span", { class: "d" }, `checked ${short(e.checked)}`));
}

function render() {
  const q = query.trim().toLowerCase();
  const list = data.rows
    .filter((r) => filter === "all" || r.status === filter)
    .filter((r) => !q || `${r.name} ${r.category} ${r.note} ${r.pq ? r.pq.text : ""}`.toLowerCase().includes(q))
    .sort((a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status) || a.name.localeCompare(b.name));
  $("rows").replaceChildren(...list.map((r) => {
    const n = r.signals.length + (r.evidence || []).length + (r.pq ? 1 : 0);
    return el("details", { class: "r", id: r.id },
      el("summary", {},
        el("span", { class: "name" }, r.name, el("small", {}, r.category)),
        el("span", { class: "st" }, cell(r.status), LABEL[r.status]),
        pqCell(r),
        el("span", { class: "note" }, r.note),
        el("span", { class: "when" }, el("span", { class: "more" }, `${n} source${n === 1 ? "" : "s"}`))),
      el("ul", { class: "ev" }, ...(r.pq ? [pqItem(r.pq)] : []), ...r.signals.map(signalItem), ...(r.evidence || []).map(evidenceItem)));
  }));
  if (!list.length) $("rows").append(el("p", { class: "empty" }, q ? `Nothing matches "${query.trim()}".` : "Nothing in this group right now."));
  for (const b of document.querySelectorAll("#filters button")) b.setAttribute("aria-pressed", String(b.dataset.f === filter));
}

function filters() {
  $("legend").replaceChildren(...ORDER.map((s) => el("span", { title: MEANS[s] }, cell(s), `${LABEL[s]}: ${MEANS[s]}`)));
  $("pq-legend").replaceChildren(...[...Object.keys(PQ), "none"].map((k) => el("span", { title: PQ_MEANS[k] },
    el("span", { class: `cell c-${PQ_CSS[k] || "unknown"}`, "aria-hidden": "true" }, PQ_GLYPH[k] || "?"), `${PQ[k] || "Not checked"}: ${PQ_MEANS[k]}`)));
  const all = el("button", { type: "button", class: "chip all", "data-f": "all", "aria-pressed": "true" }, `All ${data.rows.length}`);
  const chips = ORDER.filter((s) => s !== "unknown" || data.counts.unknown)
    .map((s) => el("button", { type: "button", class: "chip", "data-f": s, "aria-pressed": "false" }, cell(s), `${LABEL[s]} ${data.counts[s] || 0}`));
  for (const b of [all, ...chips]) b.addEventListener("click", () => { filter = b.dataset.f; render(); });
  $("filters").replaceChildren(all, ...chips);
  $("q").addEventListener("input", (e) => { query = e.target.value; render(); });
}

function strip() {
  const c = data.chain || {};
  const total = data.rows.length;
  const ready = data.counts.ready || 0;
  $("checked").textContent = `Last checked: ${when(data.checked_at)}.`;
  $("top-checked").textContent = `checked ${short(day(data.checked_at))}, ${data.checked_at.slice(11, 16)} UTC`;
  $("tip").textContent = fmt(c.tip);
  const pqOn = data.rows.filter((r) => r.pq && (r.pq.kind === "supports" || r.pq.kind === "sends" || r.pq.kind === "testing")).length;
  $("live-text").textContent = `${ready} of ${total} tracked projects are NU8 compatible in their source; ${pqOn} support or pay post-quantum addresses, or are testing them`;
  $("bar").setAttribute("aria-label", ORDER.map((s) => `${LABEL[s]} ${data.counts[s] || 0}`).join(", "));
  $("bar").replaceChildren(...["ready", "in-review", "watch", "unknown", "not-ready"].filter((s) => data.counts[s]).map((s) => {
    const b = el("span", { class: `b-${CSS[s]}`, title: `${LABEL[s]}: ${data.counts[s]}` });
    b.style.width = `${(100 * data.counts[s]) / total}%`;
    return b;
  }));
  $("tally").replaceChildren(...["ready", "in-review", "watch", "not-ready", "unknown"].filter((s) => s !== "unknown" || data.counts.unknown)
    .map((s) => el("span", {}, cell(s), el("b", {}, String(data.counts[s] || 0)), TALLY[s])));
  const banners = $("banners");
  if (stale()) banners.append(el("p", { class: "banner" }, `This data is from ${when(data.checked_at)}, more than 8 hours ago. Statuses may have changed.`));
  if (c.error) banners.append(el("p", { class: "banner" }, "The Mainnet tip could not be read in the last check."));
}

function deadlinesList(chain) {
  $("deadlines").replaceChildren(...NU8.deadlines(chain).map((d) => {
    const links = el("p", { class: "links" });
    d.links.forEach((l, i) => { if (i) links.append(" · "); links.append(el("a", { href: l.href, rel: "noopener" }, l.text)); });
    const glyph = el("span", { class: `cell c-${DEADLINE_CSS[d.status]}`, "aria-hidden": "true" }, DEADLINE_GLYPH[d.status] || "?");
    return el("li", { class: "panel card" }, el("h3", {}, glyph, d.title, el("span", { class: "tag" }, DEADLINE_LABEL[d.status] || d.status)),
      ...d.lines.map((t) => el("p", {}, t)), links);
  }));
}

function saplingList() {
  const rows = data.rows.filter((r) => r.sapling);
  const order = ["adds-sapling", "refuses", "enforces"];
  rows.sort((a, b) => order.indexOf(a.sapling.kind) - order.indexOf(b.sapling.kind) || a.name.localeCompare(b.name));
  $("sapling-list").replaceChildren(...rows.map((r) => el("li", { class: `panel card sap-${r.sapling.kind}` },
    el("h3", {}, r.name, el("span", { class: "tag sap-kind" }, SAPLING[r.sapling.kind] || r.sapling.kind)),
    el("p", {}, r.sapling.text),
    el("p", { class: "links" }, el("a", { href: r.sapling.source, rel: "noopener" }, "Source"), ` · checked ${short(r.sapling.checked)}`))));
}

function errorsList() {
  const items = (data.errors || []).map((e) => el("li", { class: "panel card err-card" },
    el("p", { class: "err mono" }, e.text),
    el("p", {}, el("b", {}, "What it means: "), e.plain),
    el("p", {}, el("b", {}, "Seen: "), e.seen),
    el("p", { class: "links" }, el("a", { href: e.source, rel: "noopener" }, "Where it was reported"), ` · checked ${short(e.checked)}`)));
  $("error-list").replaceChildren(...(items.length ? items : [el("li", { class: "panel card" }, el("p", {}, "No errors reported yet."))]));
}

function uncheckedList() {
  const items = (data.unchecked || []).map((u) => el("li", {}, el("a", { href: u.url, rel: "noopener" }, u.name)));
  $("unchecked-list").replaceChildren(...(items.length ? items : [el("li", {}, "None: every project from the NU7 board now has a row.")]));
}

function openFromHash() {
  const d = location.hash && document.getElementById(decodeURIComponent(location.hash.slice(1)));
  if (d && d.tagName === "DETAILS") { d.open = true; d.scrollIntoView(); }
}

deadlinesList(null);
fetch("data/status.json", { cache: "no-store" })
  .then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
  .then((d) => { data = d; strip(); deadlinesList(d.chain); filters(); render(); errorsList(); saplingList(); uncheckedList(); openFromHash(); })
  .catch((e) => {
    $("live-text").textContent = "The latest check could not be loaded";
    $("rows").replaceChildren(el("p", { class: "empty error" }, `The latest check could not be loaded (${e.message}). Run python3 check.py, then serve this folder.`));
  });
