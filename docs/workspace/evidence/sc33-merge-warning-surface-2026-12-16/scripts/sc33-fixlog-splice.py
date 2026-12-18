"""SC-33 — splice this unit's fix-log entry after SC-32's, or refuse loudly.

Why an instrument instead of an edit at window time: the ledger is CRLF-only (the static gate counts 2175 CRLF and 0
bare LF), the entry has to land *after* SC-32's and before whatever follows, and the entry's numbers only exist once
the heavy legs have run. A hand edit in that moment is where a placeholder ships or the file's line endings change —
both of which the gate would then report as this unit's doing.

Rules, each of which is proved by `--selftest` against a fabricated ledger before this is ever trusted:
  * the ledger must contain an `### SC-32 ` header, and must not already contain `### SC-33 `;
  * the entry is inserted before the next `### ` header after SC-32's, or at end of file if SC-32 is last;
  * a draft still holding a `TODO` token is refused unless `--allow-todo` says otherwise explicitly;
  * the draft's HTML-comment authoring note is stripped, and the block joins the ledger in LF so that one
    conversion at the write step yields CRLF everywhere (a CRLF block inside LF text ships `\r\r\n` per line);
  * the file is rewritten only if the result still has zero bare LF, zero lone CR, and the entry appears exactly once.

Run: python -B sc33-fixlog-splice.py <checkout-root> [--dry] [--allow-todo]
     python -B sc33-fixlog-splice.py --selftest
"""
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ENTRY_HEADER = "### SC-33 "
PRIOR_HEADER = "### SC-32 "
DRAFT_NAME = "fixlog-sc33-entry.md"


def load_draft(bundle):
    raw = (bundle / DRAFT_NAME).read_bytes()
    text = raw.decode("utf-8")
    stripped = re.sub(r"^<!--.*?-->\s*", "", text, flags=re.S)
    return stripped, raw.count(b"\r"), raw.count(b"\0")


def splice(ledger_text, entry):
    """(new_text, how) or raises ValueError with the reason it refused."""
    if ledger_text.count(PRIOR_HEADER) != 1:
        raise ValueError("the ledger has %d `### SC-32 ` headers; the entry has one known predecessor"
                         % ledger_text.count(PRIOR_HEADER))
    if ENTRY_HEADER in ledger_text:
        raise ValueError("an `### SC-33 ` entry is already in the ledger")
    start = ledger_text.index(PRIOR_HEADER)
    nxt = ledger_text.find("\n### ", start + len(PRIOR_HEADER))
    body = ledger_text[:nxt] if nxt > 0 else ledger_text
    tail = ledger_text[nxt:] if nxt > 0 else ""
    if not body.endswith("\n"):
        body += "\n"
    # splice() works in LF: main() converts the finished file to CRLF exactly once. Converting the block here as
    # well is how a first draft shipped `\r\r\n` on every entry line — invisible to a bare-LF guard, and it would
    # have committed a lone CR into the ledger's blob.
    block = entry.replace("\r\n", "\n")
    if not block.endswith("\n"):
        block += "\n"
    if nxt > 0:
        new = body + block + tail
        how = "before the header %r" % tail.splitlines()[1][:60] if len(tail.splitlines()) > 1 else "before the next header"
    else:
        new = body + block
        how = "appended: SC-32 is the last entry"
    return new, how


def check_ledger(text_bytes):
    crlf = text_bytes.count(b"\r\n")
    bare = text_bytes.count(b"\n") - crlf
    # A lone CR is what a double conversion leaves behind, and `bare` cannot see it: every line still ends CRLF.
    lone = len(re.findall(rb"\r(?!\n)", text_bytes))
    return crlf, bare, lone


def selftest():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="cubi-sc33-splice-"))
    drafts = {
        "clean": ("<!-- authoring note\n     with a second line -->\n\n" + ENTRY_HEADER
                  + "— the warnings get ids (surface, 2026-12-16)\r\n\r\nbody line\r\n"),
        "todo": ENTRY_HEADER + "…\r\n\r\n**The gate.** TODO — fill from the logs.\r\n",
    }
    bad = 0
    for name, draft in drafts.items():
        led = ("# Fix log — scenario\r\n\r\n" + PRIOR_HEADER + "previous unit (surface, 2026-12-15)\r\n\r\n"
               "text\r\n\r\n### SC-30 another one\r\n\r\nolder text\r\n")
        d = tmp / name
        d.mkdir(parents=True, exist_ok=True)
        (d / DRAFT_NAME).write_text(draft, encoding="utf-8", newline="")
        ledp = d / "fix-log-scenario.md"
        ledp.write_text(led, encoding="utf-8", newline="")
        try:
            entry, _cr, _nul = load_draft(d)
            if "TODO" in entry and name == "todo":
                raise ValueError("TODO token still in the draft")
            new, how = splice(led.replace("\r\n", "\n"), entry)
            ok = (new.index(ENTRY_HEADER) > new.index(PRIOR_HEADER)
                  and new.index(ENTRY_HEADER) < new.index("### SC-30")
                  and "authoring note" not in new)
            print("case %-6s -> placed %s (%s)" % (name, "between SC-32 and SC-30" if ok else "WRONG", how))
            bad += 0 if ok else 1
        except ValueError as e:
            if name == "todo":
                print("case todo    -> refused as required: %s" % e)
            else:
                print("case %-6s -> unexpected refusal: %s" % (name, e))
                bad += 1
    # A ledger without SC-32 (the case while #2480 is still open) must be refused.
    led = "# Fix log\r\n\r\n### SC-31 an earlier unit\r\n\r\ntext\r\n"
    d = tmp / "missing"
    d.mkdir(parents=True, exist_ok=True)
    (d / DRAFT_NAME).write_text(drafts["clean"], encoding="utf-8", newline="")
    try:
        entry, _c, _n = load_draft(d)
        splice(led.replace("\r\n", "\n"), entry)
        print("case missing  -> ACCEPTED, which is wrong")
        bad += 1
    except ValueError as e:
        print("case missing  -> refused as required: %s" % e)
    # A ledger that already carries SC-33 must be refused: the rule at the top of splice() is worth nothing if no
    # planted state exercises it, and a lane that reruns after a partial landing is the ordinary way to double it.
    led = ("# Fix log\r\n\r\n" + PRIOR_HEADER + "previous\r\n\r\n" + ENTRY_HEADER
           + "already spliced\r\n\r\n### SC-30 another one\r\n")
    try:
        entry, _c, _n = load_draft(tmp / "clean")
        splice(led.replace("\r\n", "\n"), entry)
        print("case twice    -> ACCEPTED, which is wrong")
        bad += 1
    except ValueError as e:
        print("case twice    -> refused as required: %s" % e)
    # The shipped command line, not just the function: a real checkout root, a real --dry, a real write, and the
    # second write refused. The written file must still be CRLF-only, which is what the static gate counts.
    cli = tmp / "cli"
    (cli / "docs" / "audit").mkdir(parents=True)
    (cli / "docs" / "workspace" / "evidence" / "sc33-merge-warning-surface-2026-12-16").mkdir(parents=True)
    (cli / "docs" / "audit" / "fix-log-scenario.md").write_bytes(
        ("# Fix log — scenario\r\n\r\n" + PRIOR_HEADER + "previous unit\r\n\r\ntext\r\n\r\n### SC-34 next\r\n\r\nlater\r\n"
         ).encode("utf-8"))
    shutil.copy2(tmp / "clean" / DRAFT_NAME,
                 cli / "docs" / "workspace" / "evidence" / "sc33-merge-warning-surface-2026-12-16" / DRAFT_NAME)
    tool = pathlib.Path(__file__).resolve()
    target = cli / "docs" / "audit" / "fix-log-scenario.md"
    dry = subprocess.run([sys.executable, "-X", "utf8", "-B", str(tool), str(cli), "--dry"],
                         capture_output=True, text=True)
    dry_ok = dry.returncode == 0 and "DRY RUN nothing written" in dry.stdout and target.read_bytes() == (
        "# Fix log — scenario\r\n\r\n" + PRIOR_HEADER + "previous unit\r\n\r\ntext\r\n\r\n### SC-34 next\r\n\r\nlater\r\n"
    ).encode("utf-8")
    wrote = subprocess.run([sys.executable, "-X", "utf8", "-B", str(tool), str(cli)],
                           capture_output=True, text=True)
    again = subprocess.run([sys.executable, "-X", "utf8", "-B", str(tool), str(cli)],
                           capture_output=True, text=True)
    landed = target.read_bytes()
    crlf, bare, lone = check_ledger(landed)
    ok = (dry_ok and wrote.returncode == 0 and landed.count(ENTRY_HEADER.encode("utf-8")) == 1 and bare == 0
          and lone == 0 and again.returncode == 2 and "already in the ledger" in again.stdout + again.stderr)
    print("case cli      -> %s (dry rc %d, write rc %d, rerun rc %d, CRLF %d, bare LF %d, lone CR %d, header %d)"
          % ("placed once and reruns refused" if ok else "WRONG", dry.returncode, wrote.returncode,
             again.returncode, crlf, bare, lone, landed.count(ENTRY_HEADER.encode("utf-8"))))
    bad += 0 if ok else 1
    # The guard against shipping `\r\r\n` needs its own planted state: a ledger that already carries a lone CR must
    # be refused, because appending to it would hide the earlier damage inside this unit's diff.
    dirty = tmp / "lonecr"
    (dirty / "docs" / "audit").mkdir(parents=True)
    (dirty / "docs" / "workspace" / "evidence" / "sc33-merge-warning-surface-2026-12-16").mkdir(parents=True)
    (dirty / "docs" / "audit" / "fix-log-scenario.md").write_bytes(
        ("# Fix log — scenario\r\n\r\n" + PRIOR_HEADER + "previous unit\r\r\n\r\r\ntext\r\n").encode("utf-8"))
    shutil.copy2(tmp / "clean" / DRAFT_NAME,
                 dirty / "docs" / "workspace" / "evidence" / "sc33-merge-warning-surface-2026-12-16" / DRAFT_NAME)
    lone_run = subprocess.run([sys.executable, "-X", "utf8", "-B", str(tool), str(dirty)],
                              capture_output=True, text=True)
    lone_ok = (lone_run.returncode == 2 and "lone CR" in lone_run.stdout
               and (dirty / "docs" / "audit" / "fix-log-scenario.md").read_bytes().count(b"\r\r\n") == 2)
    print("case lonecr   -> %s (rc %d, planted file untouched)"
          % ("refused as required" if lone_ok else "WRONG: %s" % (lone_run.stdout + lone_run.stderr)[:150],
             lone_run.returncode))
    bad += 0 if lone_ok else 1
    print("SELFTEST %s" % ("PASS" if bad == 0 else "FAIL (%d)" % bad))
    return 0 if bad == 0 else 1


def main():
    if "--selftest" in sys.argv:
        return selftest()
    if len(sys.argv) < 2:
        print("usage: sc33-fixlog-splice.py <checkout-root> [--dry] [--allow-todo]")
        return 2
    root = pathlib.Path(sys.argv[1])
    bundle = root / "docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16"
    ledger = root / "docs/audit/fix-log-scenario.md"
    if not ledger.is_file() or not bundle.is_dir():
        print("ABORT checkout root has no ledger or no bundle: %s" % root)
        return 2
    entry, cr, nul = load_draft(bundle)
    if nul:
        print("ABORT the draft has a NUL byte")
        return 2
    if "TODO" in entry and "--allow-todo" not in sys.argv:
        print("ABORT the draft still holds %d TODO token(s); fill it from the heavy-leg logs first"
              % entry.count("TODO"))
        return 2
    raw = ledger.read_bytes()
    crlf, bare, lone = check_ledger(raw)
    if bare:
        print("ABORT the ledger has %d bare LF before the splice; the file's own gate would convict this unit" % bare)
        return 2
    if lone:
        print("ABORT the ledger has %d lone CR before the splice (a previous double conversion); fix the file"
              " before adding to it" % lone)
        return 2
    print("ledger %d B, CRLF %d, bare LF %d, lone CR %d | draft %d B with %d CR of its own"
          % (len(raw), crlf, bare, lone, len(entry), cr))
    try:
        new_text, how = splice(raw.decode("utf-8").replace("\r\n", "\n"), entry)
    except ValueError as e:
        print("ABORT %s" % e)
        return 2
    out = new_text.replace("\n", "\r\n").encode("utf-8")
    n_crlf, n_bare, n_lone = check_ledger(out)
    if n_bare or n_lone or out.count(ENTRY_HEADER.encode("utf-8")) != 1:
        print("ABORT result is unusable: bare LF %d, lone CR %d, header count %d"
              % (n_bare, n_lone, out.count(ENTRY_HEADER.encode("utf-8"))))
        return 2
    print("placement: %s" % how)
    print("result %d B, CRLF %d, bare LF %d, lone CR %d, entry present once" % (len(out), n_crlf, n_bare, n_lone))
    if "--dry" in sys.argv:
        print("DRY RUN nothing written")
        return 0
    ledger.write_bytes(out)
    print("WROTE %s" % ledger)
    return 0


if __name__ == "__main__":
    sys.exit(main())
