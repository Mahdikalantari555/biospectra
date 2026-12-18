#!/usr/bin/env python3
"""Non-destructive inventory of acquired Experiment 05 data files."""
from __future__ import annotations
import argparse, csv, hashlib, json, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def csv_info(stream, n=5):
    sample = stream.read(8192)
    stream.seek(0)
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(stream, dialect)
    header = next(reader, [])
    rows = [row[:30] for _, row in zip(range(n), reader)]
    return {"delimiter": dialect.delimiter, "columns": header, "sample_rows": rows,
            "target_name_candidates": [c for c in header if any(k in c.lower() for k in
                ("ewt", "cw", "water", "lwc", "rwc", "lai", "leaf", "sample", "species", "id"))]}


def inspect(path, sample_rows=5):
    item = {"name": str(path.relative_to(RAW)), "bytes": path.stat().st_size, "sha256": sha256(path)}
    suffix = path.suffix.lower()
    try:
        if suffix == ".csv":
            with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as stream:
                item.update({"kind": "csv", **csv_info(stream, sample_rows)})
        elif suffix == ".zip":
            with zipfile.ZipFile(path) as archive:
                members = []
                for info in archive.infolist():
                    if info.is_dir():
                        continue
                    member = {"name": info.filename, "bytes": info.file_size}
                    if Path(info.filename).suffix.lower() == ".csv" and info.file_size <= 64 * 1024 * 1024:
                        import io
                        with archive.open(info) as raw:
                            txt = io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
                            member.update(csv_info(txt, min(sample_rows, 3)))
                    members.append(member)
                item.update({"kind": "zip", "member_count": len(members), "members": members})
        elif suffix in {".txt", ".md", ".log"}:
            item.update({"kind": "text", "preview": path.read_text(encoding="utf-8", errors="replace")[:4000]})
        elif suffix in {".xlsx", ".xlsm"}:
            try:
                import openpyxl
                wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
                item.update({"kind": "excel", "sheets": {
                    ws.title: [list(row) for row in ws.iter_rows(min_row=1, max_row=6, values_only=True)]
                    for ws in wb.worksheets}})
                wb.close()
            except ImportError:
                item.update({"kind": "excel", "note": "Install openpyxl to inspect workbook sheets."})
        else:
            item["kind"] = "unclassified"
    except Exception as exc:
        item["inspection_error"] = f"{type(exc).__name__}: {exc}"
    return item


def markdown(report):
    lines = ["# Experiment 05 — Dataset intake report", "",
             f"Files inspected: **{len(report['files'])}**", ""]
    if not report["files"]:
        lines += ["No local source files found yet. Run acquire_datasets.py first.", ""]
    for item in report["files"]:
        lines += [f"## {item['name']}", "", f"- Size: {item['bytes']:,} bytes",
                  f"- SHA-256: {item['sha256']}", f"- Type: {item.get('kind', 'unknown')}"]
        if "columns" in item:
            lines += ["- Columns: " + ", ".join(item["columns"]),
                      "- Possible target/ID columns: " + (", ".join(item["target_name_candidates"]) or "none")]
        if "members" in item:
            lines += [f"- Archive members: {item['member_count']}"]
            for member in item["members"][:100]:
                lines.append(f"  - {member['name']} ({member['bytes']:,} bytes)")
                if "columns" in member:
                    lines.append("    - CSV columns: " + ", ".join(member["columns"]))
        if "inspection_error" in item:
            lines.append("- Inspection error: " + item["inspection_error"])
        lines.append("")
    lines += ["## Scientific caveat", "",
              "This is structural inventory only; it does not certify EWT labels, units, sample pairing or validation suitability.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample-rows", type=int, default=5)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    paths = sorted(p for p in RAW.rglob("*") if p.is_file() and not p.name.endswith(".part")) if RAW.exists() else []
    report = {"experiment": "05_independent_ewt_validation",
              "files": [inspect(p, max(0, args.sample_rows)) for p in paths]}
    (OUT / "intake_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT / "intake_report.md").write_text(markdown(report), encoding="utf-8")
    print(markdown(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
