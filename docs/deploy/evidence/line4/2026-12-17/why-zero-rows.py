# -*- coding: utf-8 -*-
"""Why did poll-ci-2501.py see zero GitHub Actions rows? Read the endpoint and print what is really there.

A poller that calls an empty row list "done, nothing open" is the vacuous-pass class: it cannot fail. This
dumps each check run's own app/name/status so the emptiness is either reproduced or refuted.
"""
import json
import subprocess

SLUG = "consttruction-pm/consttruction-pm-platform"
SHA = "b0f26ce1ad21a52174879c692a3b00d153d6d06e"

for tag, args in (("check-runs", ["gh", "api", "repos/%s/commits/%s/check-runs" % (SLUG, SHA),
                                  "-X", "GET", "-f", "per_page=50"]),
                  ("combined", ["gh", "api", "repos/%s/commits/%s/status" % (SLUG, SHA)])):
    p = subprocess.run(args, capture_output=True, stdin=subprocess.DEVNULL)
    print("==", tag, "rc", p.returncode, "stderr", p.stderr.decode("utf-8", "replace")[-120:])
    try:
        d = json.loads(p.stdout.decode("utf-8", "replace"))
    except Exception as e:  # noqa: BLE001
        print("   unparseable:", e, p.stdout[:200])
        continue
    if tag == "combined":
        print("   state", d.get("state"), "contexts", [(c.get("context"), c.get("state")) for c in d.get("statuses", [])])
        continue
    print("   total_count", d.get("total_count"), "rows", len(d.get("check_runs", [])))
    for x in d.get("check_runs", []):
        o = x.get("output") or {}
        print("   app=%-18s %-26s %-12s %-9s steps %s/%s" % (
            x.get("app"), (x.get("name") or "")[:26], x.get("status"), x.get("conclusion"),
            o.get("completed_step_count"), o.get("declared_step_count")))
