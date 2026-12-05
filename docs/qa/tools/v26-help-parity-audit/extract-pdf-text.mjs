/* Minimal PDF text extractor for the committed P6 Help PDFs.
   Help PDFs draw text as CID hex strings through Identity-H fonts, so the
   extractor resolves each font's ToUnicode CMap and decodes <...> operands.
   Writes [{ page, text }] JSON. No dependencies; not a general PDF reader. */
import fs from "node:fs";
import zlib from "node:zlib";

const SRC = process.argv[2];
const OUT = process.argv[3] || "/tmp/pdf-pages.json";
const buf = fs.readFileSync(SRC);
const raw = buf.toString("latin1");

const objs = new Map();
const objRe = /(\d+)\s+(\d+)\s+obj\b/g;
let m;
while ((m = objRe.exec(raw))) {
  const start = m.index + m[0].length;
  const end = raw.indexOf("endobj", start);
  if (end === -1) continue;
  objs.set(Number(m[1]), { dict: raw.slice(start, Math.min(end, start + 20000)), start, end });
}

/* Object streams: most Help PDF objects live inside /Type /ObjStm payloads, so the
   font dictionaries (and their /ToUnicode refs) are invisible until those are expanded. */
for (const [num, o] of [...objs.entries()]) {
  if (!/\/Type\s*\/ObjStm/.test(o.dict)) continue;
  const data = streamText(num);
  if (!data) continue;
  const n = Number((o.dict.match(/\/N\s+(\d+)/) || [])[1] || 0);
  const first = Number((o.dict.match(/\/First\s+(\d+)/) || [])[1] || 0);
  const pairs = data.slice(0, first).match(/\d+\s+\d+/g) || [];
  for (let i = 0; i < n && i * 2 + 1 < pairs.length; i += 1) {
    const onum = Number(pairs[i].split(/\s+/)[0]);
    const off = Number(pairs[i].split(/\s+/)[1]);
    if (objs.has(onum)) continue;
    const next = i * 2 + 2 < pairs.length ? Number(pairs[i * 2 + 2].split(/\s+/)[1]) : data.length - first;
    objs.set(onum, { dict: data.slice(first + off, first + Math.max(next, off + 1)), start: first + off, end: first + next });
  }
}

function streamText(num, seen = new Set()) {
  const o = objs.get(num);
  if (!o || seen.has(num)) return null;
  seen.add(num);
  const s = raw.indexOf("stream", o.start);
  if (s === -1 || s > o.end) {
    /* filters array, e.g. /Filter [/FlateDecode] */
    return null;
  }
  let p = s + 6;
  if (raw[p] === "\r") p += 1;
  if (raw[p] === "\n") p += 1;
  const e = raw.indexOf("endstream", p);
  if (e === -1) return null;
  const bytes = buf.subarray(p, e);
  if (/FlateDecode/.test(o.dict)) {
    try { return zlib.inflateSync(bytes).toString("latin1"); } catch { return null; }
  }
  return bytes.toString("latin1");
}

/* ToUnicode CMap -> Map(code -> string) */
function toUnicode(fontObjNum) {
  const o = objs.get(fontObjNum);
  if (!o) return null;
  const ref = o.dict.match(/\/ToUnicode\s+(\d+)\s+0\s+R/);
  if (!ref) return null;
  const cm = streamText(Number(ref[1]));
  if (!cm) return null;
  const map = new Map();
  for (const block of cm.matchAll(/beginbfchar([\s\S]*?)endbfchar/g)) {
    for (const pair of block[1].matchAll(/<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>/g)) {
      map.set(parseInt(pair[1], 16), decodeUtf16Hex(pair[2]));
    }
  }
  for (const block of cm.matchAll(/beginbfrange([\s\S]*?)endbfrange/g)) {
    for (const line of block[1].matchAll(/<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(<([0-9A-Fa-f]+)>|\[([^\]]*)\])/g)) {
      const lo = parseInt(line[1], 16), hi = parseInt(line[2], 16);
      if (line[4]) { const base = parseInt(line[4], 16); for (let c = lo; c <= hi; c += 1) map.set(c, String.fromCodePoint(base + (c - lo))); }
      else { const items = [...line[5].matchAll(/<([0-9A-Fa-f]+)>/g)]; for (let i = 0; i < items.length; i += 1) map.set(lo + i, decodeUtf16Hex(items[i][1])); }
    }
  }
  return map.size ? map : null;
}
function decodeUtf16Hex(h) {
  let s = "";
  for (let i = 0; i + 4 <= h.length + 1 && i < h.length; i += 4) s += String.fromCharCode(parseInt(h.slice(i, i + 4), 16));
  return s;
}

function resourcesOf(pageDict) {
  const ind = pageDict.match(/\/Resources\s+(\d+)\s+0\s+R/);
  if (ind) {
    const d = (objs.get(Number(ind[1])) || {}).dict || "";
    const nested = d.match(/\/Font\s+(\d+)\s+0\s+R/);
    return d + (nested ? "\n" + ((objs.get(Number(nested[1])) || {}).dict || "") : "");
  }
  return "";
}

/* page content streams -> text */
function pageText(pageDict) {
  let refs = [];
  const single = pageDict.match(/\/Contents\s+(\d+)\s+0\s+R/);
  const arr = pageDict.match(/\/Contents\s*\[([^\]]*)\]/);
  if (arr) refs = [...arr[1].matchAll(/(\d+)\s+0\s+R/g)].map((x) => Number(x[1]));
  else if (single) refs = [Number(single[1])];
  const fonts = {};
  const src = pageDict + "\n" + resourcesOf(pageDict);
  for (const f of src.matchAll(/\/(F\d+)\s+(\d+)\s+0\s+R/g)) fonts[f[1]] = toUnicode(Number(f[2]));
  const cmaps = new Map(Object.entries(fonts).filter(([, v]) => v));
  return refs.map((r) => textFrom(streamText(r), cmaps)).join("\n");
}

function textFrom(content, cmaps) {
  if (!content) return "";
  let out = "", font = null;
  const re = /\/(F\d+)\s+[\d.]+\s+Tf|<([0-9A-Fa-f]+)>\s*(?:TJ|Tj)|\((?:\\.|[^\\()])*\)\s*(?:TJ|Tj)|\bTd\b|\bTD\b|\bT\*\b|\bET\b|\bBT\b/g;
  let t;
  while ((t = re.exec(content))) {
    const tok = t[0];
    if (t[1]) { font = cmaps.get(t[1]) || font; continue; }
    if (t[2] !== undefined) {
      const hex = t[2];
      let s = "";
      for (let i = 0; i + 4 <= hex.length; i += 4) {
        const code = parseInt(hex.slice(i, i + 4), 16);
        s += (font && font.get(code)) || (code >= 32 ? String.fromCharCode(code) : "");
      }
      out += s;
      continue;
    }
    if (tok.startsWith("(")) { out += tok.slice(1, -1).replace(/\\([0-7]{1,3})/g, (_, d) => String.fromCharCode(Number.parseInt(d, 8))).replace(/\\([()\\])/g, "$1"); continue; }
    if (/^(Td|TD|T\*|ET)$/.test(tok)) out += "\n";
  }
  return out.replace(/[ \t]+\n/g, "\n").replace(/\n{3,}/g, "\n\n");
}

const pages = [];
for (const [num, o] of [...objs.entries()].sort((a, b) => a[0] - b[0])) {
  if (/\/Type\s*\/Page\b(?!s)/.test(o.dict)) pages.push({ page: pages.length + 1, obj: num, text: pageText(o.dict) });
}
fs.writeFileSync(OUT, JSON.stringify(pages), "utf8");
console.log(JSON.stringify({ src: SRC, out: OUT, pages: pages.length, withText: pages.filter((p) => (p.text || "").trim().length > 40).length }));
