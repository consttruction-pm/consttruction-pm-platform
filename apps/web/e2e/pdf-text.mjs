#!/usr/bin/env node
/**
 * Reading the text of each printed sheet out of a PDF that Chrome produced (CB-30).
 *
 * `Page.printToPDF` is the only interface that answers the question Help's Header and Footer tabs
 * actually make: "Include on" decides *which pages* a band appears on, and no amount of reading the
 * stylesheet proves what the sheet carries. The obvious way to count that - search the PDF bytes for a
 * token - does not work. Chrome subsets its fonts and writes every glyph as a character code, so the
 * bytes of a printed page contain no readable text at all: a probe run measured 3 sheets and 442
 * FlateDecode streams and found zero occurrences of a token that was visibly on the page.
 *
 * What the file does carry is the mapping back. Each page object names one content stream, each font
 * object in that page's resources names a ToUnicode CMap, and a CMap says which Unicode character each
 * code stands for. Walking the content stream in order, remembering the font that the last `Tf`
 * selected and decoding each string through that font alone, returns the sheet's text. Decoding through
 * every font of the page at once was tried first and is wrong: two subsets can map the same code to
 * different letters, and the result is an ambiguous string that no token matches.
 *
 * Two further details are load-bearing:
 *   - A small subset is coded one byte per glyph, so its strings are 2 hex digits wide, not 4. Fixing
 *     the width at 4 silently drops those runs, which looks identical to "the text is not on this page".
 *   - Chrome splits one word across several strings inside a `TJ` array for kerning, so the strings of
 *     a page are concatenated in stream order before any token is searched; a token then reappears
 *     whole across the split.
 *
 * Only the standard (unencrypted) output of `Page.printToPDF` is handled, which is what the witness
 * produces. A stream that cannot be inflated is reported as unreadable rather than as empty, so a
 * changed Chrome cannot quietly turn "the band is not on this sheet" into a passing assertion.
 */

import { inflateSync } from "node:zlib";

/** Byte-level view of a PDF, so a Latin-1 regex can walk object bodies without decoding UTF-8. */
function latin1(bytes) {
  let out = "";
  for (let i = 0; i < bytes.length; i += 1) out += String.fromCharCode(bytes[i]);
  return out;
}

/** Object bodies by number, found by offset: a stream can contain the word "endobj", so the end is the
 *  next marker after the object starts and the stream length comes from the dictionary instead. */
function objectTable(text) {
  const objects = new Map();
  for (const match of text.matchAll(/(\d+) 0 obj/g)) {
    objects.set(Number(match[1]), { start: match.index + match[0].length, end: text.indexOf("endobj", match.index) });
  }
  return objects;
}

/**
 * A UTF-16 hex destination may be one character or a surrogate pair, and a bfrange destination may be
 * a start code (the range walks upward) or an explicit array. All three appear in Chrome's output.
 */
function utf16(hex) {
  let out = "";
  for (let i = 0; i + 4 <= hex.length; i += 4) out += String.fromCharCode(parseInt(hex.slice(i, i + 4), 16));
  return out;
}

function parseCMap(data) {
  const map = new Map();
  for (const block of data.split(/beginbfchar/).slice(1)) {
    for (const match of block.split(/endbfchar/)[0].matchAll(/<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>/g)) {
      map.set(parseInt(match[1], 16), utf16(match[2]));
    }
  }
  for (const block of data.split(/beginbfrange/).slice(1)) {
    const body = block.split(/endbfrange/)[0];
    for (const match of body.matchAll(/<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(\[[\s\S]*?\]|<([0-9A-Fa-f]+)>)/g)) {
      const low = parseInt(match[1], 16);
      const high = parseInt(match[2], 16);
      if (match[4]) {
        const base = parseInt(match[4], 16);
        for (let code = low; code <= high; code += 1) map.set(code, String.fromCharCode(base + (code - low)));
      } else {
        [...match[3].matchAll(/<([0-9A-Fa-f]+)>/g)].forEach((dest, index) => map.set(low + index, utf16(dest[1])));
      }
    }
  }
  return map;
}

/**
 * Decode one text string against one font's map. The code width is chosen by trying 4-hex (two-byte
 * codes, the usual case for a CJK-capable subset) and 2-hex (single-byte codes) and keeping whichever
 * resolves more characters: a wrong width resolves almost nothing, so the choice is not a guess.
 */
function decodeString(hex, map) {
  let best = null;
  for (const width of hex.length % 4 === 0 ? [4, 2] : hex.length % 2 === 0 ? [2] : []) {
    let text = "";
    let misses = 0;
    for (let i = 0; i < hex.length; i += width) {
      const glyph = map.get(parseInt(hex.slice(i, i + width), 16));
      if (glyph === undefined) {
        misses += 1;
        text += "\u0000";
        continue;
      }
      text += glyph;
    }
    if (best === null || misses < best.misses) best = { text, misses };
  }
  return best ?? { text: "", misses: 0 };
}

/**
 * The text of every sheet, in page order.
 *
 * @param {Buffer|Uint8Array} bytes a PDF from `Page.printToPDF`
 * @returns {{sheets: Array<{number: number, text: string, unreadable: boolean}>, unreadableStreams: number}}
 */
export function pdfSheetTexts(bytes) {
  const buffer = Buffer.isBuffer(bytes) ? bytes : Buffer.from(bytes);
  const text = latin1(buffer);
  const objects = objectTable(text);

  const streamData = (num) => {
    const object = objects.get(num);
    if (!object) return { data: null, unreadable: true };
    const body = text.slice(object.start, object.end);
    const marker = body.indexOf("stream");
    if (marker < 0) return { data: "", unreadable: false };
    const dict = body.slice(0, marker);
    const from = body.indexOf("\n", marker) + 1;
    const declared = Number(dict.match(/\/Length\s+(\d+)/)?.[1] ?? NaN);
    const to = Number.isFinite(declared) ? from + declared : body.lastIndexOf("endstream");
    const raw = buffer.subarray(object.start + from, object.start + to);
    if (!/\/FlateDecode/.test(dict)) return { data: latin1(raw), unreadable: false };
    try {
      return { data: latin1(inflateSync(raw)), unreadable: false };
    } catch {
      try {
        return { data: latin1(inflateSync(Buffer.from(latin1(raw).replace(/\r\n/g, "\n"), "latin1"))), unreadable: false };
      } catch {
        return { data: null, unreadable: true };
      }
    }
  };

  const fontMaps = (pageBody) => {
    const byName = new Map();
    const fonts = pageBody.match(/\/Font\s*<<([\s\S]*?)>>/);
    if (!fonts) return byName;
    for (const [, name, num] of [...fonts[1].matchAll(/\/([A-Za-z0-9]+)\s+(\d+) 0 R/g)]) {
      const object = objects.get(Number(num));
      if (!object) continue;
      const body = text.slice(object.start, object.end);
      const toUnicode = body.match(/\/ToUnicode\s+(\d+) 0 R/);
      if (!toUnicode) continue;
      const cmap = streamData(Number(toUnicode[1]));
      if (cmap.data === null) continue;
      byName.set(name, parseCMap(cmap.data));
    }
    return byName;
  };

  // Page objects are "/Type /Page" and not "/Type /Pages"; the sheet order is the order Chrome writes
  // them, which the page-count check below pins independently.
  const sheetObjects = [];
  for (const [num, object] of objects) {
    const body = text.slice(object.start, object.end);
    if (/\/Type\s*\/Page\b(?!s)/.test(body)) sheetObjects.push({ num, body });
  }

  const sheets = [];
  let unreadableStreams = 0;
  for (const sheet of sheetObjects) {
    const contents = [...sheet.body.matchAll(/\/Contents\s+(\d+) 0 R/g)].map((match) => Number(match[1]));
    const byName = fontMaps(sheet.body);
    let font = null;
    let out = "";
    let unreadable = contents.length === 0;
    for (const num of contents) {
      const stream = streamData(num);
      if (stream.data === null) {
        unreadableStreams += 1;
        unreadable = true;
        continue;
      }
      for (const event of stream.data.matchAll(/\/([A-Za-z0-9]+)\s+[\d.]+\s+Tf|<([0-9A-Fa-f]+)>\s*Tj|\[([\s\S]{0,2000}?)\]\s*TJ/g)) {
        if (event[1]) {
          font = event[1];
          continue;
        }
        const map = byName.get(font);
        if (!map) continue;
        const strings = event[2] ? [event[2]] : [...(event[3].match(/<([0-9A-Fa-f]+)>/g) ?? [])].map((hex) => hex.slice(1, -1));
        for (const hex of strings) out += decodeString(hex, map).text;
      }
    }
    sheets.push({ number: sheet.num, text: out, unreadable });
  }
  return { sheets, unreadableStreams };
}

/** How many sheets carry each token, which is the measurement a band's "Include on" is judged on. */
export function tokenSheetCounts(sheets, tokens) {
  const counts = {};
  for (const token of tokens) counts[token] = sheets.filter((sheet) => sheet.text.includes(token)).length;
  return counts;
}
