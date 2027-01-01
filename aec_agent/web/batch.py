"""Many design values at once: a spreadsheet in, one verdict row per value out, and a spreadsheet back."""
from __future__ import annotations

import csv
import io
from concurrent.futures import ThreadPoolExecutor

HEADS = {"question": ("질문", "question"), "item": ("항목", "item", "검토 항목"), "value": ("값", "value", "설계값", "시험값"),
         "unit": ("단위", "unit"), "conditions": ("조건", "conditions", "적용 조건")}


class BatchError(ValueError):
    """The upload is not a table this page can read."""


def read_table(name: str, data: bytes, most: int) -> list[dict]:
    """Rows as {question, item, value, unit, conditions}, from .xlsx or .csv with a header row."""
    if name.lower().endswith(".xlsx"):
        from openpyxl import load_workbook
        try:
            ws = load_workbook(io.BytesIO(data), read_only=True, data_only=True).active
            grid = [["" if c is None else str(c).strip() for c in row] for row in ws.iter_rows(values_only=True)]
        except Exception as e:
            raise BatchError("error.batch_file") from e
    elif name.lower().endswith(".csv"):
        text = data.decode("utf-8-sig", errors="replace")
        grid = [[c.strip() for c in row] for row in csv.reader(io.StringIO(text))]
    else:
        raise BatchError("error.batch_file")
    grid = [r for r in grid if any(r)]
    if len(grid) < 2:
        raise BatchError("error.batch_empty")
    head = [h.lower() for h in grid[0]]
    col = {k: next((i for i, h in enumerate(head) if h in names), None) for k, names in HEADS.items()}
    if col["question"] is None and (col["item"] is None or col["value"] is None):
        raise BatchError("error.batch_columns")
    at = lambda r, k: r[col[k]] if col[k] is not None and col[k] < len(r) else ""
    rows = []
    for r in grid[1:most + 1]:
        row = {k: at(r, k) for k in HEADS}
        row["question"] = row["question"] or f"{row['conditions']} {row['item']} {row['value']}{row['unit']} 적합한가?".strip()
        rows.append(row)
    return rows


def judge_all(agent, rows: list[dict], workers: int):
    """(index, result) as each row finishes. A row that fails says so and the rest go on."""
    def one(i_row):
        i, row = i_row
        try:
            r = agent.judge(row["question"])
            return i, {"verdicts": [{k: v.get(k, "") for k in ("item", "value", "verdict", "reason", "clause")} for v in r["verdicts"]],
                       "seconds": r["seconds"]}
        except Exception as e:
            return i, {"verdicts": [], "error": type(e).__name__}
    with ThreadPoolExecutor(max(1, workers)) as ex:
        yield from ex.map(one, enumerate(rows))


def to_xlsx(rows: list[dict], heads: list[str]) -> bytes:
    """One line per verdict; a row with none still gets a line."""
    from openpyxl import Workbook
    wb = Workbook()
    wb.properties.creator = wb.properties.lastModifiedBy = ""
    ws = wb.active
    ws.append(heads)
    for n, r in enumerate(rows, 1):
        for v in r.get("verdicts") or [{}]:
            ws.append([n, r.get("question", ""), v.get("item", ""), v.get("value", ""), v.get("verdict", r.get("error", "")),
                       v.get("reason", ""), v.get("clause", "")])
    for col, width in zip("ABCDEFG", (5, 50, 22, 12, 12, 60, 36)):
        ws.column_dimensions[col].width = width
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
