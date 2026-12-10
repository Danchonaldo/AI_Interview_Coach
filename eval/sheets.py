"""Rater spreadsheets: write .xlsx forms, read them back (also .csv exported from Excel/Google Sheets).

Layout of every data sheet: row 1 = machine keys (hidden), row 2 = headers for people,
rows 3+ = items. Rater cells are empty when the form is created; nothing is pre-filled.
Requires openpyxl (eval/requirements.txt); the backend does not need it.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

YES = {"да": "yes", "yes": "yes", "y": "yes", "д": "yes", "1": "yes"}
NO = {"нет": "no", "no": "no", "n": "no", "н": "no", "0": "no"}
PARTLY = {"частично": "partly", "partly": "partly", "partial": "partly"}

# Choice lists shown to raters (Russian UI, values normalised on read).
CHOICES = {
    "score": ["1", "2", "3", "4", "5"],
    "yesno": ["да", "нет"],
    "yespartno": ["да", "частично", "нет"],
}


@dataclass(frozen=True)
class Col:
    key: str
    header: str
    width: int = 14
    kind: str = "text"  # text | long | score | yesno | yespartno | note


def write_form(path: Path, sheets: list[tuple[str, list[Col], list[dict]]],
               info: list[tuple[str, str]]) -> None:
    """Create an .xlsx form. `info` = (sheet title, plain text) pages shown first."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = Workbook()
    wb.remove(wb.active)
    for title, text in info:
        ws = wb.create_sheet(title)
        ws.column_dimensions["A"].width = 120
        for i, line in enumerate(text.splitlines(), 1):
            c = ws.cell(row=i, column=1, value=line)
            c.alignment = Alignment(wrap_text=True, vertical="top")
            if i == 1:
                c.font = Font(bold=True, size=13)

    fill = PatternFill("solid", fgColor="FFF4CC")
    for title, cols, rows in sheets:
        ws = wb.create_sheet(title)
        for j, col in enumerate(cols, 1):
            ws.cell(row=1, column=j, value=col.key)
            h = ws.cell(row=2, column=j, value=col.header)
            h.font = Font(bold=True)
            h.alignment = Alignment(wrap_text=True, vertical="top")
            letter = h.column_letter
            ws.column_dimensions[letter].width = col.width
        ws.row_dimensions[1].hidden = True
        ws.freeze_panes = "A3"
        last = len(rows) + 2
        for i, row in enumerate(rows, 3):
            for j, col in enumerate(cols, 1):
                c = ws.cell(row=i, column=j, value=row.get(col.key, ""))
                c.alignment = Alignment(wrap_text=col.kind in ("long", "note", "text"), vertical="top")
                if col.kind in CHOICES or col.kind == "note":
                    c.fill = fill
        for j, col in enumerate(cols, 1):
            if col.kind in CHOICES and rows:
                letter = ws.cell(row=2, column=j).column_letter
                dv = DataValidation(type="list", formula1='"' + ",".join(CHOICES[col.kind]) + '"',
                                    allow_blank=True, showErrorMessage=True,
                                    errorTitle="Недопустимое значение",
                                    error="Выберите значение из списка: " + ", ".join(CHOICES[col.kind]))
                ws.add_data_validation(dv)
                dv.add(f"{letter}3:{letter}{last}")
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def read_rows(path: Path, sheet: Optional[str] = None) -> list[dict]:
    """Rows of a data sheet as dicts keyed by the machine keys in row 1 (blank rows skipped)."""
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as f:
            table = list(csv.reader(f))
    else:
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb[sheet] if sheet else wb.worksheets[-1]
        table = [["" if v is None else v for v in r] for r in ws.iter_rows(values_only=True)]
        wb.close()
    if len(table) < 2:
        return []
    keys = [str(k).strip() for k in table[0]]
    out = []
    for r in table[2:]:
        row = {k: r[i] if i < len(r) else "" for i, k in enumerate(keys) if k}
        if any(str(v).strip() for v in row.values()):
            out.append(row)
    return out


def parse_score(v) -> Optional[int]:
    """Rater cell -> int 1..5, or None when empty. Anything else raises ValueError."""
    if v is None or str(v).strip() == "":
        return None
    s = str(v).strip().replace(",", ".")
    try:
        f = float(s)
    except ValueError:
        raise ValueError(f"not a score: {v!r}") from None
    if f != int(f) or not 1 <= f <= 5:
        raise ValueError(f"score must be an integer 1-5: {v!r}")
    return int(f)


def parse_choice(v, allow_partly: bool = False) -> Optional[str]:
    """Rater cell -> 'yes' | 'no' | 'partly' (if allowed), or None when empty."""
    if v is None or str(v).strip() == "":
        return None
    s = str(v).strip().lower()
    if s in YES:
        return "yes"
    if s in NO:
        return "no"
    if allow_partly and s in PARTLY:
        return "partly"
    raise ValueError(f"unexpected answer {v!r}")
