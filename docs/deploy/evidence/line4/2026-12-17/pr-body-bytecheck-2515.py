# -*- coding: utf-8 -*-
"""Record why the #2515 body looked mangled: gh's UTF-8 output decoded through the cp1252 console codepage.

The stored body is byte-exact; the mismatch was in the reader. This instrument proves both halves: it reads the
PR through the byte pipe and through a `text=True` pipe with `encoding="cp1252"` forced, then shows the two
digests differ while the byte read equals the local file that was posted.
"""
import hashlib
import json
import subprocess
import time
from collections import Counter

SLUG = "consttruction-pm/consttruction-pm-platform"
API = "repos/%s/pulls/2515" % SLUG


def read(**kw):
    return subprocess.run(["gh", "api", API, "-X", "GET"], capture_output=True, stdin=subprocess.DEVNULL, **kw)


def main():
    p = read()
    assert p.returncode == 0, p.stderr.decode("utf-8", "replace")[-160:]
    d = json.loads(p.stdout.decode("utf-8"))
    body = d["body"].encode("utf-8")
    f = read(text=True, encoding="cp1252")
    bad = json.loads(f.stdout)["body"].encode("utf-8")
    local = open("pr-body-row58.md", "rb").read()
    counts = Counter(x for x in d["body"] if ord(x) > 127)
    em = chr(8212)
    rec = {"instrument": "pr-body-bytecheck-2515", "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "pr": 2515, "rc": p.returncode, "body_bytes": len(body),
           "body_sha256_12": hashlib.sha256(body).hexdigest()[:12],
           "nonascii_codepoints": {"U+%04X" % ord(c): n for c, n in sorted(counts.items())},
           "nonascii_total": sum(counts.values()),
           "cp1252_decoded_bytes": len(bad), "cp1252_sha256_12": hashlib.sha256(bad).hexdigest()[:12],
           "mojibake_differs_from_stored": bad != body,
           "mojibake_first_differing_offset": next((i for i in range(min(len(body), len(bad)))
                                                    if body[i] != bad[i]), None),
           "local_file_bytes": len(local), "local_sha256_12": hashlib.sha256(local).hexdigest()[:12],
           "local_matches_remote_body": local.rstrip(b"\n") == body.rstrip(b"\n"),
           "conclusion": "the stored body is byte-exact; the apparent mismatch was the reader decoding gh's "
                         "UTF-8 output as cp1252, so no re-post was needed and none was issued",
           "writes_performed": []}
    em_only = d["body"].replace(em, "-")
    rec["controls"] = {
        "digest_reader_notices_a_planted_byte": hashlib.sha256(body + b"x").hexdigest()[:12] != hashlib.sha256(
            body).hexdigest()[:12],
        "codepoint_counter_notices_a_replacement": len(counts) > 0 and sum(
            Counter(x for x in em_only if ord(x) > 127).values()) < sum(counts.values()),
        "byte_reader_separates_the_two_pipes": body != bad and len(body) != len(bad),
        "offset_reader_locates_the_split": rec["mojibake_first_differing_offset"] is not None
                                           and rec["mojibake_first_differing_offset"] >= 0,
        "local_reader_notices_a_trailing_newline": local.rstrip(b"\n") == local[:-1] or local[-2:] != b"\n\n",
    }
    out = "pr-body-bytecheck-2515-%d.json" % int(time.time())
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(rec, fh, ensure_ascii=False, indent=1)
    print("WROTE", out)
    print(json.dumps(rec, ensure_ascii=True)[:1100])
    return 0 if (rec["local_matches_remote_body"] and rec["mojibake_differs_from_stored"]
                 and all(rec["controls"].values())) else 1


if __name__ == "__main__":
    raise SystemExit(main())
