"""Fetch source archives, rebuild geography, parse and verify published datasets."""

import argparse
import fnmatch
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from urllib.request import urlopen

SPEC = Path(__file__).resolve().parents[2] / "data/manual/PROVENANCE.json"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def selected_sources(spec, year, data):
    """Yield only the input groups declared for a production pipeline."""
    seen = set()
    for name in spec["pipelines"][year]["inputs"]:
        group = spec["source_groups"][name]
        root = data / group["root"]
        for pattern in group["include"]:
            paths = sorted(p for p in root.glob(pattern) if p.is_file())
            if not paths:
                raise FileNotFoundError(f"No sources match {root / pattern}")
            for path in paths:
                if path.name.startswith("._"):
                    continue
                relative = path.relative_to(data).as_posix()
                if relative not in seen:
                    seen.add(relative)
                    yield path, relative


def pack(spec, year, data, destination):
    """Package every selected original exactly once in standalone ZIPs."""
    definitions = spec.get("archives", {}).get(
        year, [{"filename": f"bihar_{year}_sources.zip"}]
    )
    sources = list(selected_sources(spec, year, data))
    groups = [[] for _ in definitions]
    for path, relative in sources:
        matches = [
            index
            for index, archive in enumerate(definitions)
            if any(
                fnmatch.fnmatchcase(relative, pattern)
                for pattern in archive.get("include", ["*"])
            )
        ]
        if len(matches) != 1:
            raise ValueError(f"Source must belong to exactly one archive: {relative}")
        groups[matches[0]].append((path, relative))
    if any(not group for group in groups):
        raise ValueError("Archive selection is empty")
    destination.mkdir(parents=True, exist_ok=True)
    for definition in definitions:
        if (destination / definition["filename"]).exists():
            raise FileExistsError(destination / definition["filename"])
    receipts = []
    for definition, group in zip(definitions, groups, strict=True):
        archive = destination / definition["filename"]
        with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_STORED) as output:
            for path, relative in group:
                output.write(path, relative)
        receipts.append(
            {
                **definition,
                "url": None,
                "sha256": digest(archive),
                "bytes": archive.stat().st_size,
                "source_files": len(group),
                "source_bytes": sum(path.stat().st_size for path, _ in group),
            }
        )
    return receipts


def fetch(spec, year, data):
    if spec.get("pipelines", {}).get(year, {}).get("raw_in_repository"):
        print(f"{year}: originals are in this repository; nothing to fetch")
        return
    archives = spec["archives"].get(year, [])
    if not archives or any(not archive.get("url") for archive in archives):
        raise ValueError(f"No published source archive for {year}; see PROVENANCE.json")
    data.mkdir(parents=True, exist_ok=True)
    for archive in archives:
        with tempfile.TemporaryDirectory(prefix="bihar-download-") as tmp:
            downloaded = Path(tmp) / "sources.zip"
            with (
                urlopen(archive["url"], timeout=120) as source,
                downloaded.open("wb") as out,
            ):
                shutil.copyfileobj(source, out)
            if (
                downloaded.stat().st_size != archive["bytes"]
                or digest(downloaded) != archive["sha256"]
            ):
                raise ValueError(
                    "Source archive checksum or size differs; nothing extracted"
                )
            extract(downloaded, data, year)


def placed(member, year):
    """Where an archive member lands under data/.

    The published archives store `<year>/raw/...`, the layout they were packed
    from; archives packed now store `raw/<year>/...`. Both land in raw/<year>/.
    """
    parts = PurePosixPath(member).parts
    if parts[:2] in {(year, "raw"), ("raw", year)}:
        return PurePosixPath("raw", year, *parts[2:])
    return None


def extract(archive, data, year):
    with zipfile.ZipFile(archive) as source:
        members = source.infolist()
        names = set()
        for member in members:
            path = PurePosixPath(member.filename)
            if (
                path.is_absolute()
                or ".." in path.parts
                or "\\" in member.filename
                or placed(member.filename, year) is None
                or (member.external_attr >> 16) & 0o170000 == 0o120000
                or member.filename in names
            ):
                raise ValueError(
                    f"Unsafe or duplicate archive member: {member.filename}"
                )
            names.add(member.filename)
            target = data / placed(member.filename, year)
            if any(
                p.is_symlink() for p in [target, *target.parents] if p != data.parent
            ):
                raise ValueError(f"Extraction target contains a symlink: {target}")
            if target.exists():
                with source.open(member) as original:
                    matches = (
                        target.is_file()
                        and digest(target)
                        == hashlib.file_digest(original, "sha256").hexdigest()
                    )
                if not matches:
                    raise FileExistsError(
                        f"Refusing to overwrite differing source: {target}"
                    )
        bad = source.testzip()
        if bad:
            raise ValueError(f"Corrupt source archive member: {bad}")
        for member in members:
            target = data / placed(member.filename, year)
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            elif not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                with source.open(member) as original, target.open("xb") as out:
                    shutil.copyfileobj(original, out)


def frames(year, data, cache):
    if year == "2016":
        from local_elections_bihar.collect.sec_results_2016 import write_frame

        write_frame(data / "raw/2016/statewide", cache / "2016/frame.parquet")
    elif year == "2021":
        from local_elections_bihar.collect.sec_portal_2021 import (
            byelections as collect_byelections,
        )
        from local_elections_bihar.collect.sec_portal_2021 import (
            mukhiya as collect_mukhiya,
        )
        from local_elections_bihar.collect.sec_portal_2021 import (
            offices as collect_offices,
        )
        from local_elections_bihar.common.sec_portal import enumerate_frame, read_saved

        raw = data / "raw/2021/statewide"
        output = cache / "2021"
        enumerate_frame(
            data / "raw/2021/portal_snapshot_2026",
            4,
            loader=read_saved,
            out=output / "frame.parquet",
        )
        collect_mukhiya.build_frame(
            raw, set(range(1, 39)), 4, loader=read_saved, frames=output
        )
        collect_offices.build_frame(raw, 4, loader=read_saved, frames=output)
        collect_byelections.build_frame(raw, 4, loader=read_saved, frames=output)


def parse(spec, year, data, cache):
    for step in spec["pipelines"][year]["steps"]:
        args = [a.format(data=data, cache=cache) for a in step["arguments"]]
        subprocess.run([sys.executable, "-m", step["module"], *args], check=True)


def verify(spec, year, data):
    for relative in spec["pipelines"][year]["manifests"]:
        path = data / relative
        manifest = json.loads(path.read_text())
        entries = manifest["files"]
        if isinstance(entries, list):
            entries = {item["path"]: item for item in entries}
        for name, info in entries.items():
            expected = info if isinstance(info, str) else info["sha256"]
            if digest(path.parent / name) != expected:
                raise ValueError(f"Output checksum differs: {path.parent / name}")
    if year in {"2016", "2021"}:
        subprocess.run(
            [
                sys.executable,
                "-m",
                f"local_elections_bihar.build.release_{year}",
                "--check",
                "--out",
                str(data / "release" / year),
            ],
            check=True,
        )
    print(f"Verified {year} published files")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["fetch", "parse", "verify", "frames", "pack"]
    )
    parser.add_argument(
        "--year", choices=["2011", "2016", "2021", "all"], required=True
    )
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--cache", type=Path, default=Path(".cache"))
    parser.add_argument("--destination", type=Path, default=Path(".cache/archives"))
    args = parser.parse_args()
    spec = json.loads(SPEC.read_text())
    years = list(spec["pipelines"]) if args.year == "all" else [args.year]
    for year in years:
        if args.action == "pack":
            spec["archives"][year] = pack(spec, year, args.data, args.destination)
            SPEC.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n")
        elif args.action == "frames":
            frames(year, args.data, args.cache)
        elif args.action == "parse":
            parse(spec, year, args.data, args.cache)
        else:
            globals()[args.action](spec, year, args.data)


if __name__ == "__main__":
    main()
