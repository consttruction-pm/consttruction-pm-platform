"""One Project Checker statement, written once, answered by either engine.

The 22 rules in ``project_checker.py`` are authored in SQLite's dialect because that is the engine
the dialog has always run against. The deployed runtime answers with psycopg, and three of SQLite's
conveniences are outright errors there rather than silent differences: ``||`` refuses to coerce an
integer to text (so ``COUNT(*) || ' rows'`` fails), ``group_concat`` does not exist, and ``:name``
binds are not the pyformat style psycopg expects. The catalog is a fourth: SQLite keeps its table
list in ``sqlite_master``.

This module is the only place that knows about any of it, so a rule stays written once and its
documented SQLite text stays what ``catalogue`` shows the client. The rewrite is deliberately
mechanical -- cast every operand of a concatenation to text, since a text-to-text cast is a no-op --
instead of per-rule SQL, so adding rule 23 cannot silently reopen the gap.
"""

from __future__ import annotations

import re
import sqlite3
from typing import Any

SQLITE = "sqlite"
POSTGRES = "postgres"

_GROUP_CONCAT = re.compile(r"group_concat\s*\(", re.IGNORECASE)
_DISTINCT_HEAD = re.compile(r"^\s*DISTINCT\s+(.*)$", re.IGNORECASE | re.DOTALL)
_TRAILING_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*$")
_LEADING_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*")
_NAMED_BIND = re.compile(r":([A-Za-z_][A-Za-z0-9_]*)")


def dialect_of(connection: Any) -> str:
    """SQLite when the caller handed over a real SQLite handle, PostgreSQL otherwise.

    The deployed runtime passes a request-scoped proxy, which is the same boundary test the
    composition layer uses (``http/production_composition.py``), so a connection cannot be counted
    as SQLite by a duck-typed stand-in.
    """

    return SQLITE if isinstance(connection, sqlite3.Connection) else POSTGRES


def list_tables(connection: Any, *, dialect: str | None = None) -> set[str]:
    """The relations this connection can answer a statement about, in its own catalog.

    Views count on both engines: ``information_schema.tables`` lists them, and a deployment that
    exposes its project registry as a view must be able to name its projects here just as the
    SQLite catalog always could.
    """

    if (dialect or dialect_of(connection)) == SQLITE:
        rows = connection.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
        ).fetchall()
    else:
        rows = connection.execute(
            "SELECT table_name FROM information_schema.tables"
            " WHERE table_schema = current_schema()"
        ).fetchall()
    return {str(row[0]) for row in rows}


def render_statement(sql: str, *, dialect: str) -> str:
    """The statement as this engine must receive it."""

    if dialect == SQLITE:
        return sql
    return _named_binds_to_pyformat(_group_concat_to_string_agg(_cast_concat_operands(sql)))


# --------------------------------------------------------------------------- #
# concatenation                                                               #
# --------------------------------------------------------------------------- #


def _literal_mask(sql: str) -> list[bool]:
    """Positions that sit inside a single-quoted literal, ``''`` included."""

    mask = [False] * len(sql)
    i = 0
    while i < len(sql):
        if sql[i] != "'":
            i += 1
            continue
        mask[i] = True
        i += 1
        while i < len(sql):
            if sql[i] == "'":
                mask[i] = True
                if i + 1 < len(sql) and sql[i + 1] == "'":
                    mask[i + 1] = True
                    i += 2
                    continue
                i += 1
                break
            mask[i] = True
            i += 1
    return mask


def _concat_positions(sql: str, mask: list[bool]) -> list[int]:
    return [
        i
        for i in range(len(sql) - 1)
        if sql[i] == "|" and sql[i + 1] == "|" and not mask[i] and not mask[i + 1]
    ]


def _skip_space_back(sql: str, i: int) -> int:
    while i >= 0 and sql[i].isspace():
        i -= 1
    return i


def _skip_space_forward(sql: str, i: int) -> int:
    while i < len(sql) and sql[i].isspace():
        i += 1
    return i


def _match_paren_back(sql: str, close: int, mask: list[bool]) -> int:
    depth = 0
    i = close
    while i >= 0:
        if not mask[i]:
            if sql[i] == ")":
                depth += 1
            elif sql[i] == "(":
                depth -= 1
                if depth == 0:
                    return i
        i -= 1
    raise ValueError("unbalanced parentheses in a checker statement")


def _match_paren_forward(sql: str, open_index: int, mask: list[bool]) -> int:
    depth = 0
    i = open_index
    while i < len(sql):
        if not mask[i]:
            if sql[i] == "(":
                depth += 1
            elif sql[i] == ")":
                depth -= 1
                if depth == 0:
                    return i
        i += 1
    raise ValueError("unbalanced parentheses in a checker statement")


def _operand_before(sql: str, end: int, mask: list[bool]) -> tuple[int, int] | None:
    """The primary expression that ends at or before ``end``."""

    i = _skip_space_back(sql, end - 1)
    if i < 0:
        return None
    if mask[i]:
        start = i
        while start > 0 and mask[start - 1]:
            start -= 1
        return (start, i + 1)
    if sql[i] == ")":
        open_index = _match_paren_back(sql, i, mask)
        head = open_index - 1
        # Only an identifier written against the parenthesis is a call. ``SELECT (…)``, ``IN (…)`` and a
        # plain ``(a || b)`` group, and treating their leading keyword as the callee would emit
        # ``CAST(SELECT (…) AS TEXT)``: valid-looking, and rejected the moment a rule uses it.
        if head >= 0 and (sql[head].isalnum() or sql[head] == "_") and not mask[head]:
            start = head
            while start > 0 and (sql[start - 1].isalnum() or sql[start - 1] == "_"):
                start -= 1
            return (start, i + 1)
        return (open_index, i + 1)
    match = _TRAILING_WORD.search(sql[: i + 1])
    return (match.start(), i + 1) if match else None


def _operand_after(sql: str, start: int, mask: list[bool]) -> tuple[int, int] | None:
    """The primary expression that starts at or after ``start``."""

    i = _skip_space_forward(sql, start)
    if i >= len(sql):
        return None
    if sql[i] == "(":
        return (i, _match_paren_forward(sql, i, mask) + 1)
    if sql[i] == "'":
        j = i + 1
        while j < len(sql):
            if sql[j] == "'":
                if j + 1 < len(sql) and sql[j + 1] == "'":
                    j += 2
                    continue
                return (i, j + 1)
            j += 1
        raise ValueError("unterminated string literal in a checker statement")
    match = _LEADING_WORD.match(sql, i)
    if match is None:
        return None
    open_index = _skip_space_forward(sql, match.end())
    if open_index < len(sql) and sql[open_index] == "(" and not mask[open_index]:
        return (match.start(), _match_paren_forward(sql, open_index, mask) + 1)
    return (match.start(), match.end())


def _needs_text_cast(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return False
    if stripped[0] == "'" and stripped[-1] == "'":
        return False
    upper = stripped.upper()
    return not (upper.startswith("CAST(") and upper.endswith("AS TEXT)"))


def _cast_concat_operands(sql: str) -> str:
    mask = _literal_mask(sql)
    positions = _concat_positions(sql, mask)
    if not positions:
        return sql

    spans: dict[tuple[int, int], str] = {}
    index = 0
    while index < len(positions):
        chain = [positions[index]]
        while index + 1 < len(positions):
            operand = _operand_after(sql, positions[index] + 2, mask)
            nxt = positions[index + 1]
            if operand is not None and operand[1] == nxt:
                chain.append(nxt)
                index += 1
                continue
            break
        first = _operand_before(sql, chain[0], mask)
        if first is not None:
            spans[first] = sql[slice(*first)]
        for position in chain:
            after = _operand_after(sql, position + 2, mask)
            if after is not None:
                spans[after] = sql[slice(*after)]
        index += 1

    out = sql
    for (start, end), text in sorted(spans.items(), reverse=True):
        if not _needs_text_cast(text):
            continue
        out = out[:start] + f"CAST({text.strip()} AS TEXT)" + out[end:]
    return out


# --------------------------------------------------------------------------- #
# aggregates and binds                                                        #
# --------------------------------------------------------------------------- #


def _group_concat_to_string_agg(sql: str) -> str:
    mask = _literal_mask(sql)
    out: list[str] = []
    cursor = 0
    while match := _GROUP_CONCAT.search(sql, cursor):
        if mask[match.start()]:
            out.append(sql[cursor : match.end()])
            cursor = match.end()
            continue
        open_index = match.end() - 1
        close = _match_paren_forward(sql, open_index, mask)
        inner = sql[open_index + 1 : close]
        distinct = _DISTINCT_HEAD.match(inner)
        argument = (distinct.group(1) if distinct else inner).strip()
        keyword = "DISTINCT " if distinct else ""
        out.append(sql[cursor : match.start()])
        out.append(f"string_agg({keyword}CAST({argument} AS TEXT), ',')")
        cursor = close + 1
    out.append(sql[cursor:])
    return "".join(out)


def _named_binds_to_pyformat(sql: str) -> str:
    mask = _literal_mask(sql)
    out: list[str] = []
    cursor = 0
    for match in _NAMED_BIND.finditer(sql):
        if mask[match.start()]:
            continue
        out.append(sql[cursor : match.start()])
        out.append(f"%({match.group(1)})s")
        cursor = match.end()
    out.append(sql[cursor:])
    return "".join(out)
