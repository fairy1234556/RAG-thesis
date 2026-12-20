"""Inventory matching experiment files. No network, model loading or inference."""
import argparse
import hashlib
import json
import os
import re
import tarfile
from pathlib import Path

DEFAULTS = ["/mnt/medrag-native", "/root/medrag-native"]
SKIP = {"assets", "models", "weights", "checkpoints", "index", "indices", "corpus",
        "embeddings", "venv", "env", "__pycache__", "node_modules", "site-packages"}
RUN = re.compile(r"dev[_-]?100|holdout[_-]?200|test[_-]?1273|s1_s4|v1_ablation|"
                 r"task1[356]|链路查看器|/runs/|/results/|/predictions/|v1_r1|/night", re.I)
SENSITIVE = re.compile(r"password|credential|secret|access[_-]?token|auth[_-]?token|api[_-]?key|private[_-]?key", re.I)
EXT = {".json", ".jsonl", ".csv", ".tsv", ".txt", ".yaml", ".yml", ".html",
       ".log", ".gz", ".zip", ".parquet", ".py", ".js", ".md"}
EXPORT = {".json", ".jsonl", ".csv", ".tsv", ".html", ".parquet"}


def discover(roots, problems):
    for number, root in enumerate(roots):
        if not root.is_dir():
            problems.append(f"Missing directory {root}")
            continue
        for base, dirs, files in os.walk(root, followlinks=False,
                                          onerror=lambda e: problems.append(str(e))):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and
                             d.lower() not in SKIP and not (Path(base)/d).is_symlink())
            for name in sorted(files):
                p = Path(base)/name
                rel = p.relative_to(root).as_posix()
                if (name.startswith(".") or SENSITIVE.search(rel) or p.suffix.lower() not in EXT
                        or not RUN.search(p.as_posix()) or p.is_symlink() or not p.is_file()):
                    continue
                try:
                    stat = p.stat()
                except OSError as exc:
                    problems.append(str(exc))
                    continue
                key = f"root{number}/{rel}"
                yield key, p, dict(path=key, bytes=stat.st_size, mtime_ns=stat.st_mtime_ns,
                                   exportable=p.suffix.lower() in EXPORT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", nargs="*", help="Specific project directories")
    parser.add_argument("--out", type=Path, default=Path("medrag_inventory.json"))
    parser.add_argument("--select", type=Path, help="UTF-8 list of exact inventory paths, one per line")
    parser.add_argument("--max-mib", type=int, default=1024)
    args = parser.parse_args()
    roots = [Path(path).resolve() for path in args.roots or DEFAULTS]
    if any(root.parent == root for root in roots):
        parser.error("Choose project directories only")
    problems, paths, records = [], {}, {}
    for key, path, record in discover(roots, problems):
        paths[key], records[key] = path, record
    if not args.select:
        with args.out.open("x", encoding="utf-8") as out:
            json.dump(dict(roots=list(map(str, roots)), problems=problems, files=list(records.values())),
                      out, ensure_ascii=False, indent=1)
        print("Inventory:",args.out,"files:",len(records),"warnings:",len(problems))
        if not records:
            raise SystemExit("No matching files. Check project paths and inventory warnings.")
        return
    if not args.out.name.endswith(".tar.gz"):
        parser.error("Supply --out review.tar.gz for export")
    selected = sorted(set(args.select.read_text(encoding="utf-8-sig").splitlines())-{""})
    if not selected or any(k not in records or not records[k]["exportable"] for k in selected):
        parser.error("Use nonempty exact exportable paths from the same roots, in the same order")
    if sum(records[k]["bytes"] for k in selected) > args.max_mib * 1024**2:
        parser.error("Split selection or adjust --max-mib")
    with tarfile.open(args.out, "x:gz", dereference=True) as bundle:
        for key in selected:
            path = paths[key]
            bundle.add(path, arcname=key, recursive=False)
            if path.stat().st_mtime_ns != records[key]["mtime_ns"]:
                raise RuntimeError("File changed while packing. Discard this bundle: "+key)
    digest = hashlib.sha256()
    with args.out.open("rb") as f:
        for chunk in iter(lambda: f.read(1024**2),b""):
            digest.update(chunk)
    print("Packed",len(selected),"files:",args.out,"SHA256:",digest.hexdigest())


if __name__=="__main__":
    main()
