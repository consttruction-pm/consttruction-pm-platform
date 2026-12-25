/**
 * Witness scratch teardown — a harness that boots a browser retires the profile it made.
 *
 * Why this file exists. Measured on the development host on 2026-12-24: `D:\Temp` carried **154**
 * directories named `cubi-preview-chrome-*` / `cubi-preview-e2e-*`, all of them created the same day
 * (02:00–14:00), holding **2 294 133 499 bytes** of dead Chrome user-data and preview-runtime scratch.
 * Three sites in `apps/web/e2e` create that family, and they fail in two different ways:
 * `preview-e2e.mjs` does retire its Chrome profile (`removeChromeProfile`, six call sites) but never
 * removes the managed runtime directory `startManagedRuntime` makes for its temp sqlite; and
 * `vercel-preview-workspace.mjs` creates a profile in `launchChrome`, never returns its path, and its
 * `finally` only does `chrome.child.kill("SIGTERM")` — so the profile survives every run, green or red.
 * The other two harnesses that pass `--user-data-dir` (`form-builder-e2e.mjs`, `production-login-e2e.mjs`)
 * write a different family that this host has never produced, so this unit leaves them alone.
 *
 * Two shapes of fix, because there are two shapes of leak. A per-run teardown is what the owner asked
 * for and it is what `removeTempProfile` is for. It cannot, however, cover a run whose node process was
 * SIGKILLed — and that is most of what accumulated here, because a witness leg is routinely stopped from
 * the agent side mid-flight — so `reclaimStaleTempProfiles` also exists: a sweep, called at the start of a
 * direct harness run, that claims directories nothing has touched inside for `DEFAULT_MAX_AGE_MS`.
 *
 * What keeps the sweep from being a liability:
 * - it only ever names the two `cubi-preview-*` families, so it cannot reach another line's scratch;
 * - age is measured from the newest mtime anywhere inside, not from the directory entry;
 * - removal goes through an atomic rename claim first, and on Windows a rename fails while any process
 *   still holds a handle inside the tree — so a live profile is skipped rather than pulled out from under
 *   its owner. That is the same proof the manual cleanup pass used on 2026-12-24 (140 removed, 0 locked), and
 *   the test suite reproduces it with a real second process: an aged profile whose file is held open answers
 *   `held_EPERM` and survives; the same profile removes once that handle closes.
 * - a claimed tree that still refuses to empty, because Chrome left read-only files inside it, is walked once
 *   with those bits cleared and retried; a second failure renames the claim back to its original path.
 * - `stopChromeTree` kills the whole browser tree, because a parent-only kill leaves renderers holding the
 *   profile open — which is the exact state in which the claim rename above fails.
 * - `CUBI_WITNESS_KEEP_TMP=1` turns all of it off for a debugging run.
 *
 * What is deliberately NOT here: no change to any witness report shape, no artifact or evidence file is
 * ever removed (only `os.tmpdir()` children are), no timeout/retry policy of a harness is retuned, and no
 * product code.
 *
 * Usage as a housekeeping pass: `node e2e/witness-teardown.mjs`
 */

import { spawnSync } from "node:child_process";
import { chmodSync, existsSync, lstatSync, readdirSync, realpathSync, renameSync, rmSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { setTimeout as sleep } from "node:timers/promises";

/** The only two families this host has ever leaked; see the header for the measurement. */
export const RECLAIM_PREFIXES = Object.freeze(["cubi-preview-chrome-", "cubi-preview-e2e-"]);

/** Set to "1" to keep every profile for inspection; removal and sweeping both become no-ops. */
export const KEEP_TMP_ENV = "CUBI_WITNESS_KEEP_TMP";

/** Younger than this counts as "someone may still be driving it", so the sweep leaves it alone. */
export const DEFAULT_MAX_AGE_MS = 6 * 60 * 1000 * 60;

export function keepTempRequested(env = process.env) {
  return env[KEEP_TMP_ENV] === "1";
}

function normalisePath(path) {
  const resolved = resolve(path);
  return process.platform === "win32" ? resolved.toLowerCase() : resolved;
}

/**
 * Is `path` a scratch directory this harness family is allowed to delete?
 *
 * It must be a real directory sitting directly inside the OS temp directory, carry one of the two
 * documented prefixes, and its parent must resolve to the same real path as `os.tmpdir()` — a junction or
 * symlinked temp root therefore refuses the whole call instead of deleting through the link.
 */
export function isReclaimableScratch(path, prefixes = RECLAIM_PREFIXES) {
  if (typeof path !== "string" || path.length === 0) return false;
  const name = basename(path);
  if (!prefixes.some((prefix) => name.startsWith(prefix))) return false;
  let own;
  try {
    own = lstatSync(path);
  } catch {
    return false;
  }
  if (!own.isDirectory() || own.isSymbolicLink()) return false;
  try {
    const parent = realpathSync(dirname(resolve(path)));
    const root = realpathSync(resolve(tmpdir()));
    return normalisePath(parent) === normalisePath(root);
  } catch {
    return false;
  }
}

/**
 * Newest modification anywhere inside `path`, directory entries included.
 *
 * A Chrome profile writes into `Default/` long after the profile directory itself stopped changing, so
 * the entry mtime alone would call a live profile stale. Bounded walk: it gives up after `budget` entries
 * and reports the value found so far, because the sweep only needs to know whether the tree is cold.
 */
export function newestMtimeMs(path, budget = 4000) {
  let newest = 0;
  let seen = 0;
  const stack = [path];
  while (stack.length > 0 && seen < budget) {
    const current = stack.pop();
    let entries;
    try {
      entries = readdirSync(current, { withFileTypes: true });
    } catch {
      continue;
    }
    for (const entry of entries) {
      seen += 1;
      if (seen >= budget) break;
      const childPath = join(current, entry.name);
      try {
        const st = lstatSync(childPath);
        if (st.mtimeMs > newest) newest = st.mtimeMs;
        if (entry.isDirectory() && !entry.isSymbolicLink()) stack.push(childPath);
      } catch {
        // Unreadable entry: it cannot prove freshness, and it must not abort the walk.
      }
    }
  }
  try {
    const self = statSync(path).mtimeMs;
    if (self > newest) newest = self;
  } catch {
    // vanished mid-walk
  }
  return newest;
}

/**
 * Clear the read-only bit through a directory tree, best effort.
 *
 * Chrome leaves read-only files inside a profile, and Windows refuses to unlink those; `rmSync` has no
 * equivalent of the `onerror` chmod that the manual cleanup pass of 2026-12-24 needed for the same reason.
 * Only reached after a real failure, so a normal teardown pays nothing for it.
 *
 * @param {string} dir the claimed tree
 * @returns {number} how many entries were rewritten
 */
export function clearReadOnlyTree(dir) {
  let cleared = 0;
  const stack = [dir];
  while (stack.length > 0) {
    const current = stack.pop();
    let entries;
    try {
      entries = readdirSync(current, { withFileTypes: true });
    } catch {
      continue;
    }
    for (const entry of entries) {
      const childPath = join(current, entry.name);
      try {
        if (entry.isDirectory() && !entry.isSymbolicLink()) stack.push(childPath);
        chmodSync(childPath, entry.isDirectory() ? 0o700 : 0o600);
        cleared += 1;
      } catch {
        // Not ours to change; rmSync will report it if it matters.
      }
    }
  }
  try {
    chmodSync(dir, 0o700);
  } catch {
    // Same.
  }
  return cleared;
}

/**
 * Remove one harness-owned temp directory, best effort, never throwing.
 *
 * The directory is first renamed to a claim name in the same parent. That rename is the liveness proof:
 * while any process holds a handle inside the tree Windows refuses it, and the directory is left exactly
 * where it was. `rmSync` then runs with its own retry policy because a killed Chrome can keep a file
 * locked for a few hundred milliseconds after the tree is gone, and once with the read-only bits cleared
 * because that is the other way a profile refuses to empty. Nothing is reported as removed unless the
 * path is really absent afterwards.
 *
 * @param {string} path the profile or runtime directory the harness created
 * @param {{ log?: (line: string) => void, prefixes?: string[], keep?: boolean }} [options]
 * @returns {{ removed: boolean, reason: string }}
 */
export function removeTempProfile(path, options = {}) {
  const log = options.log ?? (() => {});
  const keep = options.keep ?? keepTempRequested();
  if (keep) return { removed: false, reason: "kept_by_env" };
  // Absent is done: a teardown that runs twice, or a profile Chrome removed itself, must not read as a leak,
  // and nothing is deleted on this path whatever the name looks like.
  if (!existsSync(path)) return { removed: true, reason: "already_absent" };
  if (!isReclaimableScratch(path, options.prefixes)) {
    log(`  witness-teardown: refusing to remove a path outside the harness scratch families: ${path}`);
    return { removed: false, reason: "not_harness_scratch" };
  }

  const claim = join(dirname(resolve(path)), `${basename(path)}.del-${process.pid}`);
  try {
    renameSync(path, claim);
  } catch (error) {
    if (error?.code === "ENOENT") return { removed: true, reason: "already_absent" };
    log(`  witness-teardown: profile still held open, left in place (${error?.code ?? error?.message}): ${path}`);
    return { removed: false, reason: `held_${error?.code ?? "error"}` };
  }
  const emptied = () => {
    let lastError = null;
    for (const attempt of ["plain", "cleared"]) {
      try {
        rmSync(claim, { recursive: true, force: true, maxRetries: 30, retryDelay: 100 });
        return null;
      } catch (error) {
        lastError = error;
        if (!existsSync(claim)) return null; // something else emptied the tree; that is not a failure
        if (attempt === "cleared") break;
        clearReadOnlyTree(claim); // the other way a Chrome profile refuses to empty
      }
    }
    log(`  witness-teardown: could not empty the claimed profile: ${lastError?.message ?? lastError}`);
    try {
      renameSync(claim, path);
    } catch {
      // Leave the claim name behind rather than lose the directory's original location.
    }
    return "rm_failed";
  };
  const failure = emptied();
  if (failure) return { removed: false, reason: failure };
  return { removed: !existsSync(claim), reason: "removed" };
}

/**
 * Sweep the harness scratch families for directories that no run has touched for `maxAgeMs`.
 *
 * @param {{ maxAgeMs?: number, root?: string, prefixes?: string[], now?: number, log?: (line: string) => void }} [options]
 * @returns {{ removed: string[], kept_fresh: number, kept_held: number, refused: number }}
 */
export function reclaimStaleTempProfiles(options = {}) {
  const maxAgeMs = options.maxAgeMs ?? DEFAULT_MAX_AGE_MS;
  const prefixes = options.prefixes ?? RECLAIM_PREFIXES;
  const root = options.root ?? resolve(tmpdir());
  const now = options.now ?? Date.now();
  const log = options.log ?? (() => {});
  const outcome = { removed: [], kept_fresh: 0, kept_held: 0, refused: 0 };

  if (options.keep ?? keepTempRequested(options.env)) {
    log(`  witness-teardown: ${KEEP_TMP_ENV}=1, stale scratch sweep skipped`);
    return outcome;
  }

  let names;
  try {
    names = readdirSync(root);
  } catch (error) {
    log(`  witness-teardown: cannot read the temp directory: ${error?.message ?? error}`);
    return outcome;
  }

  for (const name of names.sort()) {
    if (!prefixes.some((prefix) => name.startsWith(prefix))) continue;
    const path = join(root, name);
    if (!isReclaimableScratch(path, prefixes)) {
      outcome.refused += 1;
      continue;
    }
    if (now - newestMtimeMs(path) < maxAgeMs) {
      outcome.kept_fresh += 1;
      continue;
    }
    const result = removeTempProfile(path, { log, prefixes });
    if (result.removed) outcome.removed.push(name);
    else outcome.kept_held += 1;
  }

  if (outcome.removed.length > 0) {
    log(`  witness-teardown: reclaimed ${outcome.removed.length} stale profile(s), ` +
      `${outcome.kept_fresh} fresh and ${outcome.kept_held} still held left alone`);
  }
  return outcome;
}

/**
 * Stop a spawned browser the way the harness needs it stopped: the whole tree, then the exit.
 *
 * Killing only the parent Chrome process leaves renderer/GPU children holding profile files open, which is
 * exactly the state in which `removeTempProfile` refuses to delete. On Windows that means `taskkill /T /F`;
 * elsewhere the child is spawned detached, so the negative pid reaches its process group.
 *
 * @param {import("node:child_process").ChildProcess | null} child
 * @param {{ timeoutMs?: number }} [options]
 * @returns {Promise<boolean>} whether the child was seen to exit
 */
export async function stopChromeTree(child, options = {}) {
  const timeoutMs = options.timeoutMs ?? 8000;
  if (!child || !child.pid) return true;
  if (child.exitCode !== null || child.signalCode !== null) return true;

  if (process.platform === "win32") {
    spawnSync("taskkill", ["/pid", String(child.pid), "/T", "/F"], { stdio: "ignore" });
  } else {
    try {
      process.kill(-child.pid, "SIGTERM");
    } catch {
      // Group already gone.
    }
    try {
      child.kill("SIGKILL");
    } catch {
      // Same.
    }
  }

  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (child.exitCode !== null || child.signalCode !== null) return true;
    await sleep(50);
  }
  return child.exitCode !== null || child.signalCode !== null;
}

const isDirectInvocation =
  Boolean(process.argv[1]) &&
  resolve(process.argv[1]) === fileURLToPath(import.meta.url);

if (isDirectInvocation) {
  const outcome = reclaimStaleTempProfiles({ log: (line) => process.stdout.write(`${line}\n`) });
  process.stdout.write(
    `reclaimed=${outcome.removed.length} kept_fresh=${outcome.kept_fresh} ` +
      `kept_held=${outcome.kept_held} refused=${outcome.refused}\n`,
  );
}
