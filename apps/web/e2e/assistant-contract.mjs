#!/usr/bin/env node
/**
 * The assistant command contract, read off the server source rather than assumed.
 *
 * A browser witness run costs a RAM window, a preview server and minutes of Chrome; the first
 * Persian scenario of this instrument lost all three because it typed
 * `/team.briefing_prepare {"audience": "standup"}` while the tool declares `required: ["mode"]`
 * and `additionalProperties: false`. The server answered correctly - HTTP 400
 * `TEAM_BRIEF_PAYLOAD_INVALID:audience`, no fabricated brief - and the driver was wrong.
 *
 * Both users of this file are cheap: `harness-selectors.test.mjs` checks every command the witness
 * intends to send during `npm test`, and `assistant-native-witness.mjs` refuses to type a command
 * that the shipped schema would reject. Nothing here loosens a product rule; it holds the driver
 * to the contract the server already publishes.
 */
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

/** The span of one balanced `{...}` / `[...]` whose opening brace is at or after `from`. */
function balanced(text, from, open = "{", close = "}") {
  const start = text.indexOf(open, from);
  if (start < 0) return null;
  let depth = 0;
  let i = start;
  while (i < text.length) {
    const ch = text[i];
    if (ch === '"' || ch === "'") {
      i = skipString(text, i);
      continue;
    }
    if (ch === open) depth += 1;
    else if (ch === close) {
      depth -= 1;
      if (depth === 0) return { start, end: i };
    }
    i += 1;
  }
  return null;
}

/** Index just past the string literal that starts at `at`. */
function skipString(text, at) {
  const quote = text[at];
  let i = at + 1;
  while (i < text.length) {
    if (text[i] === "\\") { i += 2; continue; }
    if (text[i] === quote) return i + 1;
    i += 1;
  }
  return i;
}

/**
 * Direct `"key": value` members of a balanced object body, at its own nesting level only, so a
 * `required` list buried inside an `items` schema is never mistaken for the schema's own.
 */
function topLevelEntries(body) {
  const entries = [];
  let depth = 0;
  let i = 0;
  while (i < body.length) {
    const ch = body[i];
    if (ch === '"' || ch === "'") {
      const end = skipString(body, i);
      const key = body.slice(i + 1, end - 1);
      let k = end;
      while (k < body.length && /\s/.test(body[k])) k += 1;
      if (depth === 0 && body[k] === ":") entries.push({ key, valueAt: k + 1 });
      i = k;
      continue;
    }
    if (/[A-Za-z_]/.test(ch)) {
      let k = i;
      while (k < body.length && /[A-Za-z0-9_]/.test(body[k])) k += 1;
      let probe = k;
      while (probe < body.length && /\s/.test(body[probe])) probe += 1;
      if (depth === 0 && body[probe] === ":") entries.push({ key: body.slice(i, k), valueAt: probe + 1 });
      i = k;
      continue;
    }
    if (ch === "{" || ch === "[") depth += 1;
    else if (ch === "}" || ch === "]") depth -= 1;
    i += 1;
  }
  return entries;
}

const stringItems = (text) => [...text.matchAll(/"([^"]+)"/g)].map((m) => m[1]);

/**
 * Every `tool_name="..."` the assistant tool modules declare, with the field names its own
 * `input_schema` allows and requires. A tool that declares no schema reports `properties: null`,
 * which the caller reads as "the schema does not constrain the payload", not as "any payload fails".
 */
export function sourceToolContract(repoRoot) {
  const dir = join(repoRoot, "src", "construction_pm");
  const tools = new Map();
  for (const entry of readdirSync(dir)) {
    if (!/^ai_action_.*\.py$/.test(entry)) continue;
    const text = readFileSync(join(dir, entry), "utf8");
    for (const call of text.matchAll(/tool_name\s*=\s*"([a-z][a-z0-9._]*)"/g)) {
      const record = tools.get(call[1]) ?? { file: entry, required: null, properties: null };
      const schemaAt = text.indexOf("input_schema", call.index);
      const block = schemaAt >= 0 && schemaAt - call.index < 6000
        ? balanced(text, schemaAt)
        : null;
      if (!block) {
        tools.set(call[1], record);
        continue;
      }
      const body = text.slice(block.start + 1, block.end);
      for (const item of topLevelEntries(body)) {
        if (item.key === "required") {
          const list = balanced(text, block.start + 1 + item.valueAt, "[", "]");
          if (list) record.required = stringItems(text.slice(list.start + 1, list.end));
        } else if (item.key === "properties") {
          const props = balanced(text, block.start + 1 + item.valueAt);
          if (props) {
            record.properties = topLevelEntries(text.slice(props.start + 1, props.end)).map((e) => e.key);
          }
        }
      }
      tools.set(call[1], record);
    }
  }
  return tools;
}

/** A driver command line split into the tool it names and the payload it sends. */
export function parseCommand(text) {
  const match = /^\s*\/([a-z][a-z0-9._]*)\s*(\{.*\})?\s*$/s.exec(String(text));
  if (!match) return null;
  if (!match[2]) return { name: match[1], payload: {}, invalid_json: false };
  try {
    const payload = JSON.parse(match[2]);
    return { name: match[1], payload, invalid_json: false };
  } catch {
    return { name: match[1], payload: null, invalid_json: true };
  }
}

/**
 * Why the server would refuse this command, or null when its own schema accepts it.
 * The live registry is checked only when the caller supplies it.
 */
export function commandContractError(contract, text, { available = null, allowUnknown = false } = {}) {
  const parsed = parseCommand(text);
  if (!parsed) return `not a /command {json} line: ${String(text).slice(0, 80)}`;
  if (parsed.invalid_json) return `${parsed.name}: payload is not valid JSON`;
  if (allowUnknown) return null;
  const tool = contract.get(parsed.name);
  if (!tool) return `${parsed.name}: no such tool in src/construction_pm/ai_action_*.py`;
  if (available && !available.includes(parsed.name)) {
    return `${parsed.name}: the running composition does not register this tool`;
  }
  if (!tool.properties) return null;
  const extra = Object.keys(parsed.payload).filter((key) => !tool.properties.includes(key));
  if (extra.length) {
    return `${parsed.name}: refuses unknown field(s) ${extra.join(",")} `
      + `(schema allows ${tool.properties.join(",")})`;
  }
  const missing = (tool.required ?? []).filter((key) => !(key in parsed.payload));
  if (missing.length) return `${parsed.name}: schema requires ${missing.join(",")}`;
  return null;
}

/**
 * Every command string a driver file types or posts, with the line it appears on.
 * A tool name always carries a dot, which is what keeps a page path such as `"/app"` out of the
 * set. The payload is read with the same brace scanner the schema uses, so a JSON body written
 * with double quotes inside a single-quoted literal is still collected; without that, the exact
 * command that broke the first Persian run slips past this scan while the test stays green.
 */
export function driverCommands(source) {
  const found = [];
  const lines = source.split("\n");
  const lineAt = (offset) => source.slice(0, offset).split("\n").length;
  // Documentation quotes a command shape to explain the contract, and a scan that read it as a typed
  // message would report prose the server has never seen. Only whole-line comments are excluded; a
  // command built inside a template literal on a code line stays in scope.
  const isProse = (line) => /^\s*(\*|\/\/|\/\*)/.test(line);
  for (const m of source.matchAll(/(["'`])\s*(\/[a-z][a-z0-9]*(?:\.[a-z0-9_]+)+)/g)) {
    if (isProse(lines[lineAt(m.index) - 1] ?? "")) continue;
    let text = m[2];
    const rest = source.slice(m.index + m[0].length);
    if (/^\s*\{/.test(rest)) {
      const block = balanced(rest, 0, "{", "}");
      if (block && new RegExp(`^\\s*${m[1]}`).test(rest.slice(block.end + 1))) {
        text += rest.slice(0, block.end + 1);
      }
    } else {
      // A payload the driver builds with json({...}) is still a fixed set of field names.
      const built = rest.match(/^\s*\$\{\s*json\(\s*\{/);
      if (built) {
        const block = balanced(rest, built.index + built[0].length - 1, "{", "}");
        if (block) {
          const keys = topLevelEntries(rest.slice(block.start + 1, block.end)).map((e) => e.key);
          text += ` {${keys.map((key) => `"${key}":null`).join(",")}}`;
        }
      }
    }
    found.push({ text, line: lineAt(m.index) });
  }
  return found;
}
