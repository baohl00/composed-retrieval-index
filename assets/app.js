"use strict";
const $ = id => document.getElementById(id);
const el = (tag, props = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k in n && k !== "style") n[k] = v; else n.setAttribute(k, v);
  }
  n.append(...kids.filter(k => k != null && k !== ""));
  return n;
};
const F = { q: "", task: "", domain: "", order: "type", open: false, top: false, training: "", method: "", year: "" };
let D, shown = [];
const isTop = p => p.rank.ccf === "A" || p.rank.icore === "A*";
const plural = n => `${n} paper${n === 1 ? "" : "s"}`;
const fold = s => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/gi, "d").toLowerCase();
const day = s => new Date(s.length > 10 ? s : s + "T00:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
// Only web addresses become links, whatever the data holds.
const safe = u => /^https?:\/\//.test(u);

function toast(msg) {
  const t = $("toast"); t.textContent = msg; t.classList.add("on");
  clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove("on"), 2200);
}
async function copy(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch {
    const a = el("textarea", { value: text }); document.body.append(a); a.select();
    let ok = false; try { ok = document.execCommand("copy"); } catch { /* reported by the caller */ }
    a.remove(); return ok;
  }
}

/* Years before the cut-off share one column. */
const cut = () => D.last - 6;
const col = y => y <= cut() ? "early" : String(y);

function match(p, skipMap) {
  if (F.task && p.task !== F.task && p.task !== "both") return false;
  if (F.domain && !p.domains.includes(F.domain)) return false;
  if (F.open && !p.links.pdf) return false;
  if (F.top && !isTop(p)) return false;
  if (F.q && !fold(F.q).split(/\s+/).every(w => p.hay.includes(w))) return false;
  if (skipMap) return true;
  return (!F.training || p.training === F.training) && (!F.method || p.method === F.method) && (!F.year || col(p.year) === F.year);
}

function drawMap() {
  const cols = ["early", ...Array.from({ length: 6 }, (_, i) => String(cut() + 1 + i))];
  const pool = D.papers.filter(p => match(p, true));
  const n = (t, m, c) => pool.filter(p => p.training === t && (!m || p.method === m) && (!c || col(p.year) === c)).length;
  const table = $("map");
  const press = (t, m, y) => {
    const same = F.training === t && F.method === m && F.year === y;
    Object.assign(F, same ? { training: "", method: "", year: "" } : { training: t, method: m, year: y });
    draw(); if (!same) $("bar").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion:reduce)").matches ? "auto" : "smooth" });
  };
  const btn = (t, m, y, text, label, cls = "") => {
    const b = el("button", { type: "button", textContent: text, className: cls });
    b.setAttribute("aria-pressed", String(F.training === t && F.method === m && F.year === y));
    if (label) b.setAttribute("aria-label", label);
    b.onclick = () => press(t, m, y);
    return b;
  };
  const colName = c => c === "early" ? `≤${cut()}` : c;
  const body = el("tbody");
  let max = 1;
  for (const [t, T] of Object.entries(D.training)) for (const m of T.methods) for (const c of cols) max = Math.max(max, n(t, m, c));
  for (const [t, T] of Object.entries(D.training)) {
    if (!D.papers.some(p => p.training === t)) continue;
    const row = (m, cls) => {
      const name = m ? D.methods[m] : T.name;
      const tr = el("tr", { className: cls, style: `--c:var(--${t})` }, el("th", { scope: "row" }, btn(t, m, "", name)));
      for (const c of cols) {
        const k = m ? n(t, m, c) : 0, td = el("td");
        if (k) {
          const a = Math.round(14 + 78 * Math.sqrt(k / max));
          const b = btn(t, m, c, k, `${name}, ${c === "early" ? "up to " + cut() : c}: ${plural(k)}`, a > 78 ? "deep" : "");
          b.style.setProperty("--a", a + "%"); td.append(b);
        }
        tr.append(td);
      }
      tr.append(el("td", { className: "sum" }, String(n(t, m, ""))));
      return tr;
    };
    body.append(row("", "group"));
    if (T.methods.length > 1) for (const m of T.methods) if (D.papers.some(p => p.training === t && p.method === m)) body.append(row(m, ""));
  }
  table.replaceChildren(
    el("caption", { className: "vh" }, "Number of papers by training type, method and year"),
    el("thead", {}, el("tr", {}, el("th", {}, el("span", { className: "vh" }, "Method")), ...cols.map(c => el("th", { scope: "col" }, colName(c))), el("th", { scope: "col" }, "All"))), body);
}

const LINKS = [["pdf", "PDF"], ["arxiv", "arXiv"], ["doi", "Publisher"], ["page", "Paper page"], ["code", "Code"], ["scholar", "Google Scholar"]];
const RANKS = [["ccf", "CCF", "China Computer Federation list, 2026"], ["icore", "ICORE", "ICORE conference ranking, 2026"]];
function paper(p) {
  const main = LINKS.map(([k]) => p.links[k]).find(Boolean);
  const venue = el("p", { className: "venue" + (p.published ? "" : " pre") }, el("strong", {}, p.venue));
  for (const [k, n, t] of RANKS) if (p.rank[k]) venue.append(el("span", { className: "rank" + (/^A/.test(p.rank[k]) ? " high" : "") + (isTop(p) && /^(A\*|A)$/.test(p.rank[k]) && (k === "ccf" || p.rank[k] === "A*") ? " best" : ""), title: t }, `${n} ${p.rank[k]}`));
  if (p.venue_name) venue.append(el("span", { className: "full" }, p.venue_name));

  const T = D.training[p.training], tags = el("p", { className: "tags" });
  if (F.order !== "type") tags.append(el("b", {}, T.name), p.method !== "other" ? `: ${D.methods[p.method]}. ` : ". ");
  tags.append({ image: "Image", video: "Video", both: "Image and video" }[p.task], p.domains.length ? `; ${p.domains.join(", ").toLowerCase()}` : "",
    `. First online ${day(p.date)}.`);
  const who = p.authors.length > 8 ? p.authors.slice(0, 7).join(", ") + ` and ${p.authors.length - 7} more` : p.authors.join(", ");

  const pre = el("pre", { tabIndex: 0 }, p.bibtex);
  const cp = el("button", { type: "button", className: "copy", "aria-label": `Copy BibTeX: ${p.title}` }, "Copy BibTeX");
  cp.onclick = async () => {
    if (await copy(p.bibtex)) return toast("BibTeX copied");
    getSelection().selectAllChildren(pre); toast("The browser blocked copying. The BibTeX is selected, so copy it yourself.");
  };
  const acts = el("div", { className: "acts" }, ...LINKS.filter(([k]) => p.links[k] && safe(p.links[k])).map(([k, n]) => el("a", { href: p.links[k], rel: "noopener", "aria-label": `${n}: ${p.title}` }, n)));
  const more = el("p", { className: "more", hidden: true, id: "m-" + p.id }, p.abstract);
  if (p.abstract) {
    const toggle = el("button", { type: "button" }, "Abstract");
    toggle.setAttribute("aria-expanded", "false"); toggle.setAttribute("aria-controls", more.id);
    toggle.onclick = () => { more.hidden = !more.hidden; toggle.setAttribute("aria-expanded", String(!more.hidden)); };
    acts.append(toggle);
  }
  return el("article", { className: "paper", style: `--c:var(--${p.training})` },
    el("h5", {}, safe(main) ? el("a", { href: main, rel: "noopener" }, p.title) : p.title),
    venue, el("p", { className: "who" }, who), el("div", { className: "bib" }, pre, cp), tags, acts, more);
}

function drawList() {
  shown = D.papers.filter(p => match(p));
  const out = [];
  if (!shown.length) out.push(el("p", { className: "empty" }, "No papers match these filters. Remove one, or search for a shorter phrase."));
  else if (F.order === "type") {
    for (const [t, T] of Object.entries(D.training)) {
      const g = shown.filter(p => p.training === t);
      if (!g.length) continue;
      out.push(el("div", { className: "kind", style: `--c:var(--${t})` }, el("h3", {}, T.name), el("p", {}, T.about)));
      for (const m of T.methods) {
        const mg = g.filter(p => p.method === m);
        if (mg.length) out.push(el("h4", {}, T.methods.length > 1 ? D.methods[m] + " " : "", el("small", {}, plural(mg.length))), ...mg.map(paper));
      }
    }
  } else {
    let head = "";
    for (const p of shown) {
      const h = new Date(p.date + "T00:00Z").toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" });
      if (h !== head) out.push(el("h4", {}, head = h));
      out.push(paper(p));
    }
  }
  $("list").replaceChildren(...out);
  $("count").textContent = shown.length === D.papers.length ? `All ${plural(shown.length)}` : `${shown.length} of ${plural(D.papers.length)}`;
  const chips = [F.training && D.training[F.training].name, F.method && D.methods[F.method], F.year && (F.year === "early" ? `Up to ${cut()}` : F.year)].filter(Boolean);
  $("chips").replaceChildren(...chips.map(c => el("span", {}, c)));
  $("clear").hidden = !(chips.length || F.q || F.task || F.domain || F.open || F.top);
  $("bibs").hidden = !shown.length;
}

function draw() {
  drawMap(); drawList();
  const u = new URLSearchParams(Object.entries(F).filter(([k, v]) => v && !(k === "order" && v === "type")).map(([k, v]) => [k, v === true ? "1" : v]));
  try { history.replaceState(null, "", u.size ? "?" + u : location.pathname); } catch { /* opened from disk */ }
}
function sync() { for (const k of ["q", "task", "domain", "order"]) $(k).value = F[k]; $("open").checked = F.open; $("top").checked = F.top; }

async function start() {
  try {
    const r = await fetch("data/papers.json", { cache: "no-cache" });
    if (!r.ok) throw new Error(r.status);
    D = await r.json();
  } catch {
    $("state").textContent = "The paper list did not load. Reload the page, or open data/papers.bib directly."; return;
  }
  D.last = Math.max(...D.papers.map(p => p.year));
  for (const p of D.papers) p.hay = fold([p.title, p.authors.join(" "), p.abstract, p.venue, p.venue_name, p.domains.join(" ")].join(" "));
  const doms = [...new Set(D.papers.flatMap(p => p.domains))].sort();
  $("domain").append(...doms.map(d => el("option", { value: d }, d)));
  const week = new Date(Date.parse(D.updated) - 7 * 864e5).toISOString().slice(0, 10);
  const fresh = D.papers.filter(p => p.date >= week).length;
  $("state").textContent = `${plural(D.papers.length)}, ${D.papers.filter(p => p.links.pdf).length} with a free PDF, ${D.papers.filter(isTop).length} at top-ranked venues. ${fresh} from the past week. Last checked ${day(D.updated)}.`;
  const u = new URLSearchParams(location.search);
  for (const k of ["q", "task", "domain", "order", "training", "method", "year"]) if (u.has(k)) F[k] = u.get(k);
  if (!D.training[F.training]) F.training = F.method = "";
  if (!D.methods[F.method]) F.method = "";
  if (!["type", "new"].includes(F.order)) F.order = "type";
  F.open = u.get("open") === "1"; F.top = u.get("top") === "1";
  sync(); draw();
  let t;
  $("q").oninput = () => { clearTimeout(t); t = setTimeout(() => { F.q = $("q").value.trim(); draw(); }, 150); };
  for (const k of ["task", "domain", "order"]) $(k).onchange = () => { F[k] = $(k).value; draw(); };
  $("open").onchange = () => { F.open = $("open").checked; draw(); };
  $("top").onchange = () => { F.top = $("top").checked; draw(); };
  $("bib").onchange = () => $("list").classList.toggle("nobib", !$("bib").checked);
  $("bar").onsubmit = e => e.preventDefault();
  $("clear").onclick = () => { Object.assign(F, { q: "", task: "", domain: "", open: false, top: false, training: "", method: "", year: "" }); sync(); draw(); $("q").focus(); };
  $("bibs").onclick = () => {
    const a = el("a", { href: URL.createObjectURL(new Blob([shown.map(p => p.bibtex).join("\n\n") + "\n"], { type: "text/plain" })), download: "composed-retrieval.bib" });
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000); toast(`${plural(shown.length)} saved as BibTeX`);
  };
  const links = [["feed.xml", "RSS feed of new papers"], ["data/papers.bib", "All BibTeX"], ["data/papers.json", "All data"]];
  const m = location.hostname.match(/^([\w-]+)\.github\.io$/), repo = location.pathname.split("/")[1];
  if (m && repo) links.unshift([`https://github.com/${m[1]}/${repo}/issues/new/choose`, "Suggest a paper or fix a label"]);
  $("links").replaceChildren(...links.flatMap(([h, n], i) => [i ? ", " : "", el("a", { href: h }, n)]), ".");
}
start();
