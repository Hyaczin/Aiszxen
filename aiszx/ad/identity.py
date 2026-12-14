"""Identity and username-format helpers for the AD assessment subsystem.

Deterministic username-format generation from display names — the OSINT/usernames part of
the AD proposal (feed names, get username candidates). Pure functions; no I/O except
:func:`import_csv`.
"""

from __future__ import annotations

import csv
import io


def normalise_name(name: str) -> str:
    """Lowercase and collapse whitespace, so ``"  John   SMITH "`` -> ``"john smith"``."""
    return " ".join(name.split()).lower().strip()


def username_formats(first: str, last: str) -> list[str]:
    """Deterministic, ordered list of username candidates for a first/last name pair.

    Mirrors the common organisational naming conventions from the AD proposal
    (john.smith, jsmith, johnsmith, john_smith, smith.john, johns, smithj, john).
    """
    first = (first or "").strip().lower()
    last = (last or "").strip().lower()
    if not first:
        return []
    out: list[str] = []

    def add(value: str) -> None:
        value = value.strip(" ._")
        if value and value not in out:
            out.append(value)

    if last:
        add(f"{first}.{last}")
        add(f"{first[0]}{last}")
        add(f"{first}{last}")
        add(f"{first}_{last}")
        add(f"{last}.{first}")
        add(f"{first[:5]}{last[0]}")
        add(f"{last}{first[0]}")
    add(first)
    return out


def candidates_for(name: str, *, upn: str | None = None) -> list[dict]:
    """Return ``[{"name", "username", "upn"}]`` candidates for one display name."""
    name = normalise_name(name)
    parts = name.split()
    if not parts:
        return []
    first, last = parts[0], "".join(parts[1:])
    return [{"name": name, "username": u, "upn": upn} for u in username_formats(first, last)]


def import_csv(text: str) -> list[dict]:
    """Parse a CSV of names into ``[{"name": ..., "email": ...}]`` rows.

    Accepts a ``name`` column (full display name) or ``first``/``last`` columns, plus an
    optional ``email`` (or ``mail``) column used as the UPN. Extra columns are ignored.
    """
    reader = csv.DictReader(io.StringIO(text))
    rows: list[dict] = []
    for row in reader:
        name = (row.get("name") or "").strip()
        first = (row.get("first") or "").strip()
        last = (row.get("last") or "").strip()
        email = (row.get("email") or row.get("mail") or "").strip()
        if not name and first:
            name = f"{first} {last}".strip()
        if not name:
            continue
        rows.append({"name": name, "email": email or None})
    return rows
