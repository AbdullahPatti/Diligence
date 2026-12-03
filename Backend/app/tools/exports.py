"""Exports: plain CSV and Markdown, built in Python so they open anywhere (Excel, Sheets, Notion)."""

import csv
import io


def to_csv(rows: list[dict], columns: list[str] | None = None) -> str:
    columns = columns or (list(rows[0].keys()) if rows else [])
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=columns, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in columns})
    return buf.getvalue()


def comparison_csv(comparison: list[dict]) -> str:
    """One row per metric, one column per company, plus who leads."""
    symbols = list(comparison[0]["values"].keys()) if comparison else []
    rows = [{"metric": r["label"], **r["values"], "leader": r["leader"] or ""} for r in comparison]
    return to_csv(rows, ["metric", *symbols, "leader"])


def note_markdown(note: dict) -> str:
    created = note["created_at"]
    when = created.strftime("%d %b %Y") if hasattr(created, "strftime") else str(created)
    tags = f"Companies: {note['symbols']}  \n" if note.get("symbols") else ""
    return f"# {note['title']}\n\n{tags}Saved: {when} · Source: Pakistan Stock Exchange via Diligence\n\n{note['body']}\n"
