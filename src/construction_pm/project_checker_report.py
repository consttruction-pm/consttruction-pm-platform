"""The Project Checker report as the HTML document Help describes (TOOLS-001, index 454).

Help asks for a file: "the report is saved in your Documents folder … The default name for the
file is ``ProjectCheckReport.html``", whose "top … provides an overview grid. The grid breaks
down the report results by check group (Business Rules, Foreign Key, and Unique Key) and the
severity (Important, Significant, Moderate, and Low). You can view the failed checks for each
grouping and severity cross-section by clicking on the number in the appropriate cell, or you can
click a link below the table to view the entire report. You can view the SQL query used to check
for each report criteria."

Every one of those four obligations is a rendering rule here, and one product decision is not:
CUBI serves this document from the deployment instead of writing into ``Documents``, because a
browser-delivered desktop has no such folder of the reference product's kind. The divergence and
its basis are recorded in ``docs/workspace/evidence/line3-tools001-project-checker-2026-12-10``.

Pure presentation. Nothing in this module opens a database or runs a check; it renders the
document :func:`construction_pm.project_checker.build_report` produced, or the identical document
read back from :mod:`construction_pm.project_checker_persistence`.
"""

from __future__ import annotations

from html import escape
from typing import Any, Mapping, Sequence

GROUP_ANCHOR = "group-{}-severity-{}"
FULL_REPORT_ANCHOR = "entire-report"

_STYLE = """
:root { color-scheme: light dark; }
body { font: 13px/1.55 "Segoe UI", system-ui, sans-serif; margin: 22px; }
h1 { font-size: 19px; margin: 0 0 4px; }
h2 { font-size: 15px; margin: 22px 0 6px; }
.sub { color: #666; margin: 0 0 14px; }
table { border-collapse: collapse; }
th, td { border: 1px solid #bbb; padding: 4px 9px; text-align: left; vertical-align: top; }
th { background: #f0f0f0; font-weight: 600; }
td.num { text-align: right; }
a { color: #0b5cab; }
.meta { display: grid; grid-template-columns: max-content 1fr; gap: 1px 14px; margin: 0 0 16px; }
.meta dt { color: #666; }
.meta dd { margin: 0; }
details { margin: 0 0 10px; }
summary { cursor: pointer; font-weight: 600; }
.check { border-left: 3px solid #cfcfcf; margin: 8px 0 8px 4px; padding: 2px 0 2px 10px; }
.check.dirty { border-left-color: #b3541e; }
.check h3 { font-size: 13px; margin: 4px 0; font-weight: 600; }
.sev { font-weight: 400; color: #666; }
pre { background: #f6f6f6; border: 1px solid #ddd; padding: 6px 8px; white-space: pre-wrap;
      font: 12px/1.45 "Consolas", monospace; margin: 4px 0 0; }
.note { color: #663d00; background: #fff7e6; border: 1px solid #e6d3ac; padding: 6px 8px;
        margin: 6px 0; }
ul.findings { margin: 4px 0 4px 18px; padding: 0; }
"""


def _cell_id(group: str, severity: int) -> str:
    return GROUP_ANCHOR.format(escape(group), severity)


def render_report_html(
    document: Mapping[str, Any],
    *,
    decisions: Sequence[Mapping[str, Any]] = (),
) -> str:
    """The whole report for one run, as a standalone HTML document."""

    totals = document["totals"]
    options = document["options"]
    head = [
        "<!doctype html>",
        '<html lang="en"><head><meta charset="utf-8">',
        "<title>Project Check Report — " + escape(str(document["run_id"])) + "</title>",
        "<style>" + _STYLE + "</style></head><body>",
        "<h1>Project Check Report</h1>",
        '<p class="sub">Primavera P6 Professional Help G57535-02, Ch.11, printed page 31 of 31 — '
        "assessed against the data as stored at " + escape(str(document["generated_at"])) + "</p>",
        _meta_block(document),
        _overview_grid(document),
        '<p><a href="#' + FULL_REPORT_ANCHOR + '">View the entire report</a></p>',
        '<h2 id="' + FULL_REPORT_ANCHOR + '">Report</h2>',
    ]
    body = (
        _sections(document)
        if options["group_by_options"]
        else _flat_list(document)
    )
    tail = [
        "<h2>Totals</h2>",
        '<table><tr><th>Checks selected</th><th>Checks run</th><th>Not run</th>'
        "<th>Skipped</th><th>Violations</th><th>Activities scanned</th></tr>",
        '<tr><td class="num">' + str(totals["checks_selected"]) + "</td><td class=\"num\">"
        + str(totals["checks_run"]) + "</td><td class=\"num\">" + str(totals["checks_not_run"])
        + "</td><td class=\"num\">" + str(totals["checks_skipped"]) + "</td><td class=\"num\">"
        + str(totals["violations"]) + "</td><td class=\"num\">"
        + str(totals["activities_scanned"]) + "</td></tr></table>",
        f'<p class="sub">Digest {escape(str(document["digest"]))} — recomputed from this '
        "document, so two reports with the same digest found the same things.</p>",
        _decisions_block(decisions),
        "</body></html>",
    ]
    return "\n".join(head + body + tail)


def _decisions_block(decisions: Sequence[Mapping[str, Any]]) -> str:
    """What this build cannot answer exactly as the reference product does, and both choices.

    The report is where an auditor looks for the caveats, and the owner's rule is that a divergence
    is a proposal, not a decision — so both options appear with their cost, never one of them.
    """

    if not decisions:
        return ""
    out = [
        "<h2>Open decisions</h2>",
        '<p class="sub">Clauses of Primavera P6 Professional Help G57535-02 Ch.11–Ch.14 this '
        "deployment answers differently. Each row states both options; none of them is decided "
        "here.</p>",
        "<table><tr><th>Topic</th><th>Help clause</th><th>Implemented today</th>"
        "<th>Option A — implement</th><th>Its cost</th><th>Option B — diverge</th>"
        "<th>Its consequence</th></tr>",
    ]
    for entry in decisions:
        out.append(
            "<tr>"
            + "".join(
                "<td>" + escape(str(entry.get(key) or "")) + "</td>"
                for key in (
                    "topic",
                    "clause",
                    "implemented_today",
                    "option_a_implement",
                    "option_a_cost",
                    "option_b_diverge",
                    "option_b_consequence",
                )
            )
            + "</tr>"
        )
    out.append("</table>")
    return "".join(out)


def _meta_block(document: Mapping[str, Any]) -> str:
    options = document["options"]
    rows = [
        ("Run", document["run_id"] or "—"),
        ("Projects", ", ".join(document["projects"])),
        ("Check groups", ", ".join(options["groups"])),
        ("Options", _option_words(options)),
        ("Report file", document["report_file_name"]),
        ("Contract", document["contract"]),
    ]
    pairs = "".join(
        "<dt>" + escape(str(label)) + "</dt><dd>" + escape(str(value)) + "</dd>"
        for label, value in rows
    )
    return '<dl class="meta">' + pairs + "</dl>"


def _option_words(options: Mapping[str, Any]) -> str:
    words: list[str] = []
    words.append("grouped by options" if options["group_by_options"] else "flat list")
    words.append("priority checks only" if options["priority_only"] else "all severities")
    words.append("errors only" if options["errors_only"] else "clean checks included")
    return ", ".join(words)


def _overview_grid(document: Mapping[str, Any]) -> str:
    """Groups down the side, severities across, each number a link to that cross-section."""

    cells = document["overview"]
    if not cells:
        return ""
    severities = sorted({int(cell["severity"]) for cell in cells})
    groups: list[str] = []
    for cell in cells:
        if cell["group"] not in groups:
            groups.append(cell["group"])
    by_key = {(str(cell["group"]), int(cell["severity"])): cell for cell in cells}
    out = ['<h2 id="overview">Overview</h2>', "<table><tr><th></th>"]
    out += [
        "<th>" + escape(str(by_key[(groups[0], severity)]["severity_label"])) + "</th>"
        for severity in severities
    ]
    out.append("</tr>")
    for group in groups:
        label = str(by_key[(group, severities[0])]["group_label"])
        row = ["<tr><th>" + escape(label) + "</th>"]
        for severity in severities:
            cell = by_key.get((group, severity))
            if cell is None or not cell["checks"]:
                row.append("<td class=\"num\">—</td>")
                continue
            anchor = _cell_id(group, severity)
            row.append(
                '<td class="num"><a href="#' + anchor + '">' + str(cell["violations"])
                + "</a><br><span class=\"sev\">" + str(cell["checks"]) + " checks</span></td>"
            )
        out.append("".join(row) + "</tr>")
    out.append("</table>")
    out.append(
        '<p class="sub">Each number is the count of failed checks found in that group and '
        "severity; click it to jump to them.</p>"
    )
    return "".join(out)


def _sections(document: Mapping[str, Any]) -> list[str]:
    """One expandable section per selected option, each check numbered (index 453)."""

    out: list[str] = []
    for section in document["sections"]:
        entries = section["checks"]
        dirty = sum(1 for entry in entries if entry["violation_count"])
        out.append(
            "<details open><summary id=\"" + _cell_id(str(section["group"]), 0) + "\">"
            + escape(str(section["group_label"])) + f" — {len(entries)} checks, {dirty} finding(s)"
            "</summary>"
        )
        for entry in entries:
            out.append(_check_block(entry, numbered=True))
        out.append("</details>")
    return out


def _flat_list(document: Mapping[str, Any]) -> list[str]:
    """No sections and no numbering when Group By Options is cleared (index 453)."""

    entries = [
        entry
        for section in document["sections"]
        for entry in section["checks"]
    ]
    out = ['<ol class="flat">']
    for entry in entries:
        out.append("<li>" + _check_block(entry, numbered=False) + "</li>")
    out.append("</ol>")
    return out


def _check_block(entry: Mapping[str, Any], *, numbered: bool) -> str:
    findings = entry["findings"]
    classes = "check" + (" dirty" if entry["violation_count"] or entry["status"] != "ran" else "")
    prefix = (str(entry["number"]) + ". ") if numbered and entry.get("number") else ""
    out = [
        '<div class="' + classes + '" id="check-' + escape(str(entry["check_id"])) + '">',
        "<h3>" + prefix + escape(str(entry["check_id"])) + " — " + escape(str(entry["title"]))
        + ' <span class="sev">[' + escape(str(entry["severity_label"])) + "]</span></h3>",
        '<p class="sub">' + str(entry["violation_count"]) + " violation(s), status "
        + escape(str(entry["status"])) + _per_project(entry["per_project"]) + "</p>",
    ]
    if entry.get("basis"):
        out.append("<p>" + escape(str(entry["basis"])) + "</p>")
    if entry["status"] != "ran":
        out.append('<p class="note">This check did not run. ' + _finding_text(findings[0]) + "</p>")
    elif findings:
        out.append(
            '<ul class="findings">'
            + "".join("<li>" + _finding_text(finding) + "</li>" for finding in findings)
            + "</ul>"
        )
    else:
        out.append("<p>No violations found.</p>")
    out.append("<pre>" + escape(str(entry["sql"])) + "</pre>")
    out.append("</div>")
    return "".join(out)


def _per_project(per_project: Mapping[str, Any]) -> str:
    if not per_project:
        return ""
    parts = ", ".join(f"{key}: {value}" for key, value in sorted(per_project.items()))
    return " — by project " + parts


def _finding_text(finding: Mapping[str, Any]) -> str:
    subject = escape(str(finding.get("subject") or ""))
    detail = escape(str(finding.get("detail") or ""))
    activity = finding.get("activity_id")
    tail = "" if not activity else " (activity " + escape(str(activity)) + ")"
    return "<strong>" + subject + "</strong> — " + detail + tail


__all__ = ["FULL_REPORT_ANCHOR", "GROUP_ANCHOR", "render_report_html"]
