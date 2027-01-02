"""Write data/release/2016/ from the parsed results-form pages, or verify it."""

import argparse
import hashlib
import json
from pathlib import Path

import polars as pl

from local_elections_bihar.build.schema_2016 import TABLES
from local_elections_bihar.common.schema import dictionary_rows, polars_schema
from local_elections_bihar.parse.sec_results_2016 import KEY, tables
from local_elections_bihar.paths import PACKAGE


def build(frame_path, results, out, partial=False):
    return write(out, tables(frame_path, results, partial))


def write(out, tables):
    out.mkdir(parents=True, exist_ok=True)
    frames = {}
    for name, model in TABLES.items():
        schema = polars_schema(model)
        rows = [{c: r.get(c) for c in schema} for r in tables[name]]
        frames[name] = model.validate(
            pl.DataFrame(rows, schema=schema, orient="row"), lazy=True
        )
    files = []
    for name, df in frames.items():
        path = out / f"{name}.parquet"
        temp = path.with_suffix(".tmp")
        df.write_parquet(temp, compression="zstd", statistics=True)
        temp.replace(path)
        files.append(
            {
                "path": path.name,
                "rows": df.height,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "columns": {
                    r["column"]: {
                        k: v for k, v in r.items() if k not in {"table", "column"}
                    }
                    for r in dictionary_rows(name, TABLES[name])
                },
            }
        )
    return files


def verify(out):
    manifest = json.loads((out / "MANIFEST.json").read_text())
    for info in manifest["files"]:
        path = out / info["path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != info["sha256"]:
            raise ValueError(f"Checksum differs from manifest: {path}")
        df = TABLES[path.stem].validate(pl.read_parquet(path), lazy=True)
        if df.height != info["rows"]:
            raise ValueError(f"Row count differs from manifest: {path}")
    seats = pl.read_parquet(out / "seats.parquet").unique(list(KEY))
    for name in ("candidates", "winners"):
        rows = pl.read_parquet(out / f"{name}.parquet")
        orphans = rows.join(seats, on=list(KEY), how="anti", nulls_equal=True)
        if orphans.height:
            raise ValueError(f"{name} rows without a seat: {orphans.height}")
    print(json.dumps({"verified": True, "files": len(manifest["files"])}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frame", type=Path, default=Path(".cache/2016/frame.parquet"))
    parser.add_argument(
        "--results", type=Path, default=Path("data/raw/2016/statewide/2016/results")
    )
    parser.add_argument("--out", type=Path, default=Path("data/release/2016"))
    parser.add_argument("--check", action="store_true")
    # Development only: build from the pages saved so far, skipping unfetched seats.
    parser.add_argument("--partial", action="store_true")
    args = parser.parse_args()
    if args.check:
        verify(args.out)
        return
    files = build(args.frame, args.results, args.out, args.partial)
    manifest = {
        "year": 2016,
        "source": "https://sec.bihar.gov.in/old-sec/ovc.aspx",
        "files": files,
        "frame_sha256": hashlib.sha256(args.frame.read_bytes()).hexdigest(),
        "code_sha256": {
            name: hashlib.sha256((PACKAGE / name).read_bytes()).hexdigest()
            for name in (
                "build/release_2016.py",
                "parse/sec_results_2016.py",
                "build/schema_2016.py",
                "collect/sec_results_2016.py",
                "common/schema.py",
            )
        },
    }
    (args.out / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({f["path"]: f["rows"] for f in files}))
    verify(args.out)


if __name__ == "__main__":
    main()
