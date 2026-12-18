// Auscult evidence figure. Exports renderEvidence(host, verdict, plan): appends one <figure> to host.
const NS = "http://www.w3.org/2000/svg";
const C = { ink: "#1a201f", or: "#eb4c16", gr: "#146954", ln: "#cfd1cb", paper: "#f8f8f5" };
const H = 178;

function mk(parent, tag, attrs, text) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (text != null) e.textContent = String(text); // textContent only: strings are never parsed as HTML
  parent.appendChild(e);
  return e;
}
const T = (p, x, y, s, a) => mk(p, "text", { x, y, fill: C.ink, ...a }, s);
const L = (p, x1, y1, x2, y2, a) => mk(p, "line", { x1, y1, x2, y2, stroke: C.ln, "stroke-width": 1, ...a });
const title = (id) => String(id || "").replace(/^([a-z]+)(\d+)$/, (_, a, n) => a[0].toUpperCase() + a.slice(1) + " " + n);
const mkTitle = (s) => { const e = document.createElementNS(NS, "title"); e.textContent = s; return e; };
const med = (a) => { const s = [...a].sort((u, w) => u - w), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };

// "Nice" axis ticks covering [lo, hi].
function nice(lo, hi, n = 4) {
  const raw = (hi - lo || 1) / n, p = 10 ** Math.floor(Math.log10(raw)), m = raw / p;
  const s = (m <= 1 ? 1 : m <= 2 ? 2 : m <= 5 ? 5 : 10) * p, out = [];
  for (let q = Math.floor(lo / s) * s; q <= Math.ceil(hi / s) * s + s / 2; q += s) out.push(+q.toFixed(6));
  return out;
}

// Field recordings: one bar per fresh window, threshold = reference limit in robust z units.
function field(svg, W, v) {
  const d = v.chart.map(Number), thr = Number(v.threshold), n = d.length;
  const l = 44, r = 10, t = 24, b = 34, pw = W - l - r, ph = H - t - b;
  const tk = nice(0, Math.max(thr, ...d) * 1.08), max = tk[tk.length - 1];
  const y = (q) => t + ph * (1 - q / max), bw = pw / n;
  const hits = d.filter((q) => q > thr).length;
  T(svg, 0, 13, `${hits} of ${n} unseen seconds above the limit`, { "font-weight": 600, "font-size": 13 });
  tk.forEach((q) => { L(svg, l, y(q), W - r, y(q)); T(svg, l - 5, y(q) + 4, q, { "text-anchor": "end" }); });
  T(svg, 9, t + ph / 2, "robust z", { "text-anchor": "middle", transform: `rotate(-90 9 ${t + ph / 2})` });
  d.forEach((q, i) => mk(svg, "rect", { x: l + i * bw + bw * 0.15, y: y(q), width: bw * 0.7, height: y(0) - y(q), fill: q > thr ? C.or : C.gr }));
  L(svg, l, y(0), W - r, y(0), { stroke: C.ink });
  L(svg, l, y(thr), W - r, y(thr), { stroke: C.ink, "stroke-dasharray": "4 3" });
  T(svg, W - r, y(thr) - 4, `limit ${thr}`, { "text-anchor": "end" });
  const every = Math.ceil(30 / bw);
  d.forEach((_, i) => {
    if (i % every) return;
    const row = v.rows && v.rows[i], lab = row ? String(row[0]).split("–")[0] : i + 1;
    T(svg, l + (i + 0.5) * bw, H - t + 6 + 0, lab, { "text-anchor": "middle" });
  });
  T(svg, l + pw / 2, H - 4, "window start (s)", { "text-anchor": "middle" });
}

// Rack: three-row dot plot, one dot per fresh trial, tick = median. The bracket is the checker's own statistic:
// the median of the paired drops.
function rack(svg, W, v, p) {
  const names = ["Running", `${title(p.id) || "Suspect"} off`, `${title(p.control) || "Control"} off`];
  const cols = [1, 2, 3].map((c) => v.rows.map((r) => Number(r[c])));
  const all = cols.flat(), l = 92, r = 14, t = 46, b = 22;
  const tk = nice(Math.min(0, ...all), Math.max(...all)), lo = tk[0], hi = tk[tk.length - 1];
  const x = (q) => l + ((W - l - r) * (q - lo)) / (hi - lo || 1), rh = (H - t - b) / 3, y = (i) => t + rh * (i + 0.5);
  T(svg, 0, 13, "Strength of the bearing line, dB", { "font-weight": 600, "font-size": 13 });
  mk(svg, "circle", { cx: l + 4, cy: 30, r: 4, fill: C.ink });
  T(svg, l + 13, 34, "one trial");
  L(svg, l + 82, 24, l + 82, 36, { stroke: C.ink, "stroke-width": 2 });
  T(svg, l + 90, 34, "median");
  tk.forEach((q) => { L(svg, x(q), t, x(q), H - b); T(svg, x(q), H - b + 15, q, { "text-anchor": "middle" }); });
  const from = x(med(cols[0])), to = x(med(cols[1])), drop = med(cols[0].map((q, i) => q - cols[1][i]));
  if (from - to > 150) {
    const note = `−${drop.toFixed(1)} dB`, mid = (from + to) / 2;
    L(svg, from, y(0) + 11, from, y(1), { stroke: C.or, "stroke-dasharray": "2 3" });
    L(svg, from, y(1), to + 16, y(1), { stroke: C.or, "stroke-width": 2 });
    mk(svg, "path", { d: `M${to + 23} ${y(1) - 4}L${to + 16} ${y(1)}l7 4`, fill: "none", stroke: C.or, "stroke-width": 2 });
    T(svg, mid, y(1) + 6, note, { "text-anchor": "middle", "font-weight": 650, "font-size": 17, stroke: C.paper, "stroke-width": 7, "paint-order": "stroke" });
  }
  cols.forEach((c, i) => {
    const col = [C.ink, C.or, C.gr][i];
    T(svg, 0, y(i) + 4, names[i], { "font-weight": i === 1 ? 650 : 450 });
    L(svg, x(med(c)), y(i) - 9, x(med(c)), y(i) + 9, { stroke: col, "stroke-width": 2 });
    c.forEach((q, j) => mk(mk(svg, "g", {}), "circle", { cx: x(q), cy: y(i), r: 4.5, fill: col, stroke: C.paper, "stroke-width": 1.5 })
      .append(mkTitle(`${names[i]}, trial ${j + 1}: ${q.toFixed(1)} dB`)));
  });
}

// Railway: train x section residual grid, values printed in each cell.
function rail(svg, W, v) {
  const l = 40, r = 10, t = 34, ch = 24, cw = (W - l - r) / 4;
  const vals = v.rows.map((row) => row.slice(1).map(Number));
  T(svg, 0, 13, "Unexplained sound level by train and track section, dB", { "font-weight": 600, "font-size": 13 });
  (v.columns || []).slice(1, 5).forEach((s, j) => T(svg, l + (j + 0.5) * cw, t - 6, s, { "text-anchor": "middle" }));
  vals.slice(0, 4).forEach((row, i) => {
    T(svg, l - 6, t + i * ch + ch / 2 + 4, v.rows[i][0], { "text-anchor": "end" });
    row.slice(0, 4).forEach((q, j) => {
      mk(svg, "rect", { x: l + j * cw, y: t + i * ch, width: cw, height: ch, fill: q >= 0 ? C.or : C.gr, "fill-opacity": Math.min(0.6, (Math.abs(q) / 10) * 0.6), stroke: C.ln });
      if (q >= 5) mk(svg, "rect", { x: l + j * cw + 1, y: t + i * ch + 1, width: cw - 2, height: ch - 2, fill: "none", stroke: C.or, "stroke-width": 1.5 });
      T(svg, l + (j + 0.5) * cw, t + i * ch + ch / 2 + 4, q.toFixed(2), { "text-anchor": "middle" });
    });
  });
  T(svg, 0, H - 22, "shade ∝ |residual| (full at 10 dB); orange +, green −");
  T(svg, 0, H - 8, "outlined cell: ≥ 5 dB criterion");
}

export function renderEvidence(host, verdict, plan) {
  const v = verdict || {}, p = plan || {};
  const W = Math.max(280, Math.min(600, host.clientWidth || 400));
  const fig = document.createElement("figure");
  fig.setAttribute("role", "figure");
  fig.style.cssText = "margin:0;width:100%;min-width:280px;max-width:600px;color:#1a201f;" +
    "font:12px Inter,Arial,sans-serif;font-variant-numeric:tabular-nums";
  const label = [v.subject, v.detail].filter(Boolean).join(". ") || "Evidence figure";
  fig.setAttribute("aria-label", label);
  const svg = mk(fig, "svg", { viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img", "aria-label": label, style: "display:block;width:100%;height:auto;font:inherit" });
  mk(svg, "title", {}, v.subject || "Evidence");
  const first = v.columns && v.columns[0], rows = Array.isArray(v.rows) && v.rows.length;
  try {
    if (Array.isArray(v.chart) && v.chart.length) field(svg, W, v);
    else if (rows && first === "Pair") rack(svg, W, v, p);
    else if (rows && first === "Train") rail(svg, W, v);
    else T(svg, 0, 14, "No evidence data");
  } catch (e) {
    T(svg, 0, 14, "Evidence data malformed");
  }
  host.appendChild(fig);
  return fig;
}
