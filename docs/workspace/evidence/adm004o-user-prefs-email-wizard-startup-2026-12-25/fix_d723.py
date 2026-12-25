"""Correct two counts and one citation in D-723 before the booking lands.

Two things in the drafted entry were remembered rather than measured, which is the exact fault D-723
is about:

  * it said the walk went red three times. It went red five: runs 51686401799 and 51689913644 each
    reddened five scenarios for two product defects (the mail panel's live rules unreachable after
    open, and an accepted OK leaving the dialog standing behind the render that reopened it), and both
    fixes ship in this unit. Only the remaining three were the harness's own invented facts.
  * it said "the same run" falsified the classifier. It was run 51702908198 - and the log says so
    exactly: "the guide created 6 times" over five `/p6/layouts/project/activity` publishes and one
    real `/p6/activities` create. A commit message on this branch names that run with its last digit
    transposed, which is why the register cites the Actions log rather than the commit.

Branch-local commit ids are deliberately not quoted: a squash merge retires them, and a register row
that points at a commit main will never hold is a claim nobody can read back.
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

PATH = r"D:\CUBI\Documents\GitHub\cubi-line1-pub001\docs\qa\CUBI_V26_HELP_DECISION_REGISTER.md"

REPLACEMENTS = [
    (
        "### D-723 - ADM-004o: three dispatches, three claims the walk made about state it had never produced",
        "### D-723 - ADM-004o: five red dispatches - two product defects the walk found, and three claims "
        "it made about state it had never produced",
    ),
    (
        "The unit's own tests were green before a browser opened, and the served walk went red three\n"
        "times for three unrelated reasons. Each of them is the same shape: the harness asserted a fact\n"
        "about the tree instead of reading it off the tree, and the tree disagreed.",
        "The unit's own tests were green before a browser opened, and the served walk went red five times.\n"
        "Twice the product was wrong and the walk was right, and both fixes ship here: `syncUserPreferencePanels`\n"
        "was reachable only at dialog open, so run 51686401799 timed out on server fields the dialog believed it\n"
        "had opened, and an accepted OK left the dialog standing behind the render that reopened it, which run\n"
        "51689913644 recorded on five scenarios at once. The other three reds are one shape: the harness asserted\n"
        "a fact about the tree instead of reading it off the tree, and the tree disagreed.",
    ),
    (
        "acceptedPresses`, with the whole write census named rather than promised empty. The same\n"
        "   run falsified the classifier too: `/activit/i` matches the publish as happily as it matches\n"
        "   the created activity, which is how a walk that had created one row reported \"the guide\n"
        "   created 6 times\". Writes are now classified by whole path.",
        "acceptedPresses`, with the whole write census named rather than promised empty. Run 51702908198\n"
        "   falsified the classifier in the same breath: its filter tested the URL for `activit`, and the\n"
        "   publish path contains it, so a walk that had created exactly one row failed with \"the guide\n"
        "   created 6 times\" over five `/p6/layouts/project/activity` publishes and one real\n"
        "   `/p6/activities` create. Writes are now classified by whole path, and\n"
        "   `apps/web/e2e/harness-selectors.test.mjs` forbids the substring filter back.",
    ),
]


def main() -> int:
    raw = open(PATH, "rb").read().decode("utf-8")
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    for old, new in REPLACEMENTS:
        if text.count(old) == 0 and text.count(new) == 1:
            print("already corrected:", new.split("\n")[0][:70])
            continue
        assert text.count(old) == 1, "anchor found %d times: %r" % (text.count(old), old.split("\n")[0][:70])
        text = text.replace(old, new)
    open(PATH, "wb").write((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))
    back = open(PATH, "rb").read().decode("utf-8").replace("\r\n", "\n")
    for _, new in REPLACEMENTS:
        assert new in back, "the rewrite did not survive the write"
    for marker in ("51702908198", "51686401799", "51689913644", "51697010928", "51710082632", "51713107562"):
        assert marker in back, "the entry lost its citation of run " + marker
    print("CORRECTED D-723 (five dispatches, the classifier run named, crlf=%s)" % crlf)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
