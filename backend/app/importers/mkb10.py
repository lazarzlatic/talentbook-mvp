"""Import the Serbian MKB-10 (ICD-10) from the Batut file published on data.gov.rs (FR-01, FR-14).

Source: https://data.gov.rs/sr/datasets/medjunarodna-klasifikatsija-bolesti-mkb-10/
(Institut za javno zdravlje Srbije „Dr Milan Jovanović Batut“, Srpska licenca za otvorene podatke).

The network is not reachable from the build environment, so the importer reads snapshots from
backend/data/public/mkb10/:

* Batut XLS (MKB102010Knjiga1errata2017.xls, downloaded 4. 12. 2026): sheets with the header
  "MKB - šifra" / "MKB - dijagnoza, srpski" are imported, except "izbačene Dg" (removed codes).
  The "errata 2017" sheet is applied: name changes (struck-out text removed, underlined text kept,
  read from the cell formatting) and added codes.
* Any other CSV/XLSX: columns are detected automatically (code-like column + longest text column;
  Cyrillic names are transliterated to Latin).

Re-running updates existing codes and never creates duplicates.

    python -m app.importers.mkb10 [path ...]
"""

import csv
import io
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified
from sqlalchemy.orm import Session

from ..catalogs import chapter_for, normalize_code, reassign_areas
from ..db import SessionLocal
from ..models import ImportRun, Indication
from ..textutil import has_cyrillic, search_text, to_latin

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "public" / "mkb10"
SOURCE_NOTE = (
    "MKB-10, srpsko izdanje: Institut za javno zdravlje Srbije „Dr Milan Jovanović Batut“, "
    "data.gov.rs, Srpska licenca za otvorene podatke"
)


def _read_rows(path: Path) -> list[list[str]]:
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook

        wb = load_workbook(path, read_only=True, data_only=True)
        rows: list[list[str]] = []
        for ws in wb.worksheets:
            for r in ws.iter_rows(values_only=True):
                rows.append(["" if v is None else str(v).strip() for v in r])
        return rows
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1251", "cp1250", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    try:
        dialect = csv.Sniffer().sniff(text[:20000], delimiters=";,\t|")
    except csv.Error:
        dialect = csv.excel
    return [[c.strip() for c in row] for row in csv.reader(io.StringIO(text), dialect)]


# ------------------------------------------------------------------ Batut XLS (with errata)
def _xls_rich_text(book, sheet, r: int, c: int) -> str:
    """Cell text without struck-out runs (errata: struck = old text, underlined = new text)."""
    text = sheet.cell_value(r, c)
    runs = sheet.rich_text_runlist_map.get((r, c))
    if not isinstance(text, str) or not runs:
        return str(text).strip()
    base_font = book.font_list[book.xf_list[sheet.cell_xf_index(r, c)].font_index]
    pieces = [(0, base_font)] + [(pos, book.font_list[fi]) for pos, fi in runs]
    out = ""
    dropped = False
    for (pos, font), nxt in zip(pieces, [p for p, _ in pieces[1:]] + [len(text)]):
        part = text[pos:nxt]
        if font.struck_out:
            dropped = True
            continue
        if dropped and out.endswith(" ") and part[:1] in "-,.;:)":
            out = out.rstrip()  # "Klippel [Flippel]-Feilov" -> "Klippel-Feilov"
        out += part
        dropped = False
    out = " ".join(out.split()).replace(" ,", ",")
    return re.sub(r"([„\[(])\s+", r"\1", re.sub(r"\s+([“\])])", r"\1", out))


def _read_batut_xls(path: Path, run: ImportRun) -> tuple[list[tuple[str, str]], dict[str, str]]:
    """Returns ([(code, name)], {code: corrected name}) from the Batut workbook."""
    import xlrd

    book = xlrd.open_workbook(path, formatting_info=True)
    rows: list[tuple[str, str]] = []
    errata: dict[str, str] = {}
    for sh in book.sheets():
        lname = sh.name.lower()
        if "errata" in lname:
            errata.update(_read_errata(book, sh, run))
            continue
        header_row = next(
            (r for r in range(min(sh.nrows, 10)) if any("šifra" in str(v).lower() for v in sh.row_values(r))), None
        )
        if header_row is None:
            continue
        header = [str(v).lower() for v in sh.row_values(header_row)]
        if "izbač" in lname or "izbac" in lname:
            run.skipped += sh.nrows - header_row - 1  # codes removed from MKB-10: never imported
            continue
        code_col = next(i for i, h in enumerate(header) if "šifra" in h)
        name_col = next(i for i, h in enumerate(header) if "srpski" in h)
        for r in range(header_row + 1, sh.nrows):
            rows.append((str(sh.cell_value(r, code_col)), str(sh.cell_value(r, name_col)).replace("\xa0", " ").strip()))
    return rows, errata


def _read_errata(book, sh, run: ImportRun) -> dict[str, str]:
    """Rows: [book, page, column, code, action, Latin name]; the Serbian name is on the next non-empty row."""
    fixes: dict[str, str] = {}
    for r in range(sh.nrows):
        code_raw, action = str(sh.cell_value(r, 3)), str(sh.cell_value(r, 4)).lower()
        code = normalize_code(code_raw)
        if not code:
            continue
        if not ("naziv" in action or "dodati" in action):
            run.errors.append({"errata": code_raw, "note": f"not applied (no name change): {sh.cell_value(r, 4)}"})
            continue
        nxt = next((x for x in range(r + 1, min(r + 4, sh.nrows)) if str(sh.cell_value(x, 5)).strip()), None)
        if nxt is not None:
            fixes[code] = _xls_rich_text(book, sh, nxt, 5)
    return fixes


def _detect_columns(rows: list[list[str]]) -> tuple[int, int | None, int | None]:
    """Returns (code_col, cyrillic_name_col, latin_name_col)."""
    width = max((len(r) for r in rows), default=0)
    sample = rows[:3000]
    best_code, best_ratio = None, 0.0
    for c in range(width):
        vals = [r[c] for r in sample if len(r) > c and r[c]]
        if not vals:
            continue
        ratio = sum(1 for v in vals if normalize_code(v)) / len(vals)
        if ratio > best_ratio:
            best_code, best_ratio = c, ratio
    if best_code is None or best_ratio < 0.5:
        raise ValueError("Could not find a column with MKB-10 codes")

    coded = [r for r in sample if len(r) > best_code and normalize_code(r[best_code])]
    cyr_col = lat_col = None
    cyr_len = lat_len = 0.0
    for c in range(width):
        if c == best_code:
            continue
        vals = [r[c] for r in coded if len(r) > c and r[c] and not normalize_code(r[c])]
        if len(vals) < len(coded) * 0.5:
            continue
        avg = sum(len(v) for v in vals) / len(vals)
        if sum(has_cyrillic(v) for v in vals) > len(vals) / 2:
            if avg > cyr_len:
                cyr_col, cyr_len = c, avg
        elif avg > lat_len and any(ch.isalpha() for v in vals[:50] for ch in v):
            lat_col, lat_len = c, avg
    if cyr_col is None and lat_col is None:
        raise ValueError("Could not find a name column")
    return best_code, cyr_col, lat_col


def import_files(db: Session, paths: list[Path]) -> ImportRun:
    run = ImportRun(source="MKB10", source_file=", ".join(p.name for p in paths), created=0, updated=0, skipped=0, errors=[])
    db.add(run)
    existing = {i.code: i for i in db.scalars(select(Indication))}
    seen: set[str] = set()
    entries: list[tuple[str, str, str]] = []  # (raw code, name as in source, Latin-script name)
    errata: dict[str, str] = {}
    for path in paths:
        try:
            if path.suffix.lower() == ".xls":
                rows, fixes = _read_batut_xls(path, run)
                errata.update(fixes)
                entries += [(c, n, to_latin(n)) for c, n in rows]
                continue
            rows = _read_rows(path)
            code_col, cyr_col, lat_col = _detect_columns(rows)
        except Exception as ex:  # noqa: BLE001 - report and continue with the next file
            run.errors.append({"file": path.name, "error": str(ex)})
            continue
        for row in rows:
            raw = row[code_col] if len(row) > code_col else ""
            name_cyr = row[cyr_col].strip() if cyr_col is not None and len(row) > cyr_col else ""
            name_lat = row[lat_col].strip() if lat_col is not None and len(row) > lat_col else ""
            entries.append((raw, name_cyr or name_lat, name_lat or to_latin(name_cyr)))

    known = {normalize_code(raw) for raw, _, _ in entries}
    entries += [(code, name, to_latin(name)) for code, name in errata.items() if code not in known]  # added by errata

    for raw, name_sr, latn in entries:
        code = normalize_code(raw)
        if not code or not name_sr or code in seen:
            run.skipped += 1
            continue
        seen.add(code)
        if code in errata:  # errata 2017: corrected Serbian name
            name_sr = latn = errata[code]
        values = dict(
            name_sr=name_sr,
            name_sr_latn=latn,
            chapter=chapter_for(code),
            parent_code=code[:3] if len(code) > 3 else None,
            search_text=search_text(code, latn),
        )
        ind = existing.get(code)
        if ind is None:
            db.add(Indication(code=code, **values))
            run.created += 1
        elif any(getattr(ind, k) != v for k, v in values.items()):
            for k, v in values.items():
                setattr(ind, k, v)
            run.updated += 1
    db.flush()
    reassign_areas(db)
    flag_modified(run, "errors")  # JSONB in-place appends are not tracked
    run.finished_at = datetime.now(UTC)
    return run


def default_files() -> list[Path]:
    return sorted(p for p in DATA_DIR.glob("*") if p.suffix.lower() in (".csv", ".xls", ".xlsx", ".xlsm"))


def main(argv: list[str]) -> int:
    paths = [Path(a) for a in argv] or default_files()
    if not paths:
        print(f"No MKB-10 files in {DATA_DIR}. Download them from data.gov.rs (see README).")
        return 1
    with SessionLocal() as db:
        run = import_files(db, paths)
        db.commit()
        print(f"MKB-10: created {run.created}, updated {run.updated}, skipped {run.skipped}, errors {len(run.errors)}")
        for e in run.errors:
            print("  error:", e)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
