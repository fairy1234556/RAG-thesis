"""Rebuild P1 inventory and P2 paired comparisons. Python 3.9+, standard library."""
import csv
import hashlib
import json
import math
import re
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "milestones"
T = SRC / "Task16"
OLD = SRC / "Task15/v1_r1_diagnosis"
NATIVE = SRC / "medrag-native"
OUT = HERE / "tables"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def save(name, records):
    OUT.mkdir(exist_ok=True)
    with (OUT / (name + ".csv")).open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def exact(w, l):
    n = w + l
    return min(1., 2 * sum(math.comb(n, k) for k in range(min(w, l) + 1)) / 2**n)


def parse_ids(row, stem):
    ids = row[stem + "_ids"].split()
    count = int(row["wins" if stem == "win" else "losses"])
    check(len(ids) == len(set(ids)) == count, (stem, row["to_group"]))
    regex = r"\d{4}" if row["dataset"] == "test1273" else r"dev_\d{4}"
    check(all(re.fullmatch(regex, i) for i in ids), "Invalid ID format")
    return set(ids)


def compare(a, b):
    # Both sets describe changes relative to the same V1. All unlisted items
    # have the same correctness as V1, regardless of their unknown option.
    wa, la = a
    wb, lb = b
    return (wb - wa) | (la - lb), (wa - wb) | (lb - la)


def summary(d, a, b, diff, n, correct):
    w, l = map(len, diff)
    return dict(dataset=d, reference=a, method=b, n=n, wrong_to_right=w,
                right_to_wrong=l, both_right=correct-l, both_wrong=n-correct-w,
                net=w-l, delta_pp=round(100*(w-l)/n, 4),
                rescue_pct=round(100*w/(n-correct), 3), harm_pct=round(100*l/correct, 3),
                mcnemar_exact_p=round(exact(w, l), 9))


def load_data():
    metrics, changes = {}, {}
    for r in rows(T/"metrics.csv"):
        d, m = r["dataset"], r["method"]
        check(m not in metrics.setdefault(d, {}), ("duplicate", d, m))
        metrics[d][m] = r
        check(int(r["correct"]) - int(r["default_correct"]) == int(r["strict_valid_correct"]), (d,m))
        check(abs(100*int(r["correct"])/int(r["n"])-float(r["accuracy_pct"])) < .0001, (d,m))
        changes.setdefault(d, {"v1": (set(),set())})
    for r in rows(T/"changes.csv"):
        d, m = r["dataset"], r["to_group"]
        check(r["from_group"] == "v1" and m not in changes[d], ("pair", d,m))
        w, l = parse_ids(r,"win"), parse_ids(r,"loss")
        changes[d][m] = w,l
        n = int(metrics[d]["v1"]["n"])
        net = len(w)-len(l)
        check(int(metrics[d][m]["n"]) == n and
              int(metrics[d][m]["correct"])-int(metrics[d]["v1"]["correct"]) == net and
              abs(100*net/n - float(r["delta_pp"])) < .0001 and
              abs(exact(len(w),len(l))-float(r["p_exact"])) < 1e-7, ("counts",d,m))
    for d, methods in changes.items():
        check(methods.keys() == metrics[d].keys(), d)
        wins, losses = (set.union(*seq) for seq in zip(*methods.values()))
        c = int(metrics[d]["v1"]["correct"])
        check(not wins & losses and len(wins) <= int(metrics[d]["v1"]["n"])-c
              and len(losses) <= c, ("inconsistent V1",d))
    return metrics, changes


def cross_check(metrics, changes):
    manifest = read(NATIVE/"data/medqa_dev_manifest.json")
    dev = set(manifest["sample_ids"])
    check(len(dev) == manifest["sample_count"] == 100 and
          dev == set(manifest["source_row_indices_zero_based"]), "Dev IDs")
    causes = {}
    for line in (T/"V1_Dev100_反向归因初审.md").read_text(encoding="utf-8-sig").splitlines():
        if not line.startswith("|"):
            continue
        cells = [v.strip() for v in line.strip("|").split("|")]
        if len(cells) == 4 and re.fullmatch(r"\d{4}(、\d{4})*",cells[2]):
            check(len(cells[2].split("、")) == int(cells[1]), cells)
            for i in cells[2].split("、"):
                key = "dev_"+i
                check(key not in causes and key in dev, key)
                causes[key] = cells[0]
    check(len(causes) == 100 - int(metrics["dev100"]["v1"]["correct"]), "Dev review")
    for w,l in changes["dev100"].values():
        check(w <= set(causes) and l <= dev-set(causes), "Dev direction mismatch")
    hold = set.union(*(w|l for w,l in changes["holdout200"].values()))
    check(not dev & hold, "Dev vs known Holdout overlap")
    for d,key in [("dev100","dev100"), ("test1273","mirage_benchmark")]:
        run = NATIVE / "runs/medrag" / (d+"_max2048")
        cfg, scores = read(run/"config.json"),read(run/"summary.json")
        check(cfg["dataset_sha256"] == manifest["sha256"][key], "recorded hash mismatch")
        for a,b in [("total","n"),("correct","correct"),("parse_failed","parse_failed"),
                    ("reached_token_limit","cap")]:
            check(scores[a] == int(metrics[d]["original"][b]), (d,a))
    official = read(T/"checks.json")["official"]
    for m, result in official.items():
        alias = {"structured_rrf":"v1","generic_rrf":"generic"}.get(m,m)
        check(result == int(metrics["test1273"][alias]["correct"]),m)
    for r in rows(OLD/"results.csv")+rows(OLD/"budget.csv"):
        rec = metrics[r["dataset"]][r["method"]]
        check(all(rec[k] == r[k] for k in ("correct","n")),r)
    for r in rows(OLD/"paired.csv"):
        methods = changes[r["dataset"]]
        diff = compare(methods[r["reference"]],methods[r["method"]])
        check(tuple(map(len,diff)) == (int(r["wrong_to_right"]),int(r["right_to_wrong"])),r)
    for name,r in read(OLD/"r1_dev100.json")["comparisons"].items():
        a,b = name.split("_to_")
        methods = changes["dev100"]
        check(compare(methods[a],methods[b]) == (set(r["wrong_to_right"]),set(r["right_to_wrong"])),name)
    return dev, causes


def main():
    metrics, changes = load_data()
    dev, causes = cross_check(metrics, changes)
    tables = {name:[] for name in ("inventory","runs","vs_v1","pairs","families",
                                     "cases","dev100_matrix","dev100_diagnosis","strata")}
    for path in sorted(SRC.rglob("*")):
        if path.is_file():
            tables["inventory"].append(dict(file=path.relative_to(SRC).as_posix(),
                bytes=path.stat().st_size,sha256_local=hashlib.sha256(path.read_bytes()).hexdigest()))
    groups = {"all":None, "static_dynamic":["fixed_static","fixed_dynamic"],
              "with_reverse":["fixed_static","fixed_dynamic","v1_reversed"],
              "v1_short":["v1_4","v1_8","v1_16"],
              "omit_query":["no_original","no_bridge","no_target"],
              "common_dev_hold":[m for m in changes["holdout200"] if m!="v1"],
              "common_5":["original","generic","original_reorder","fixed_static","fixed_dynamic"]}
    for d,methods in changes.items():
        n = int(metrics[d]["v1"]["n"])
        c = int(metrics[d]["v1"]["correct"])
        wins, losses = (set.union(*seq) for seq in zip(*methods.values()))
        orig_only, v1_only = methods["original"]
        ids = dev if d=="dev100" else wins|losses
        print(d, "methods",len(methods),"observed IDs",len(ids),
              "unflipped wrong/right",n-c-len(wins),c-len(losses))
        for m,(w,l) in methods.items():
            r = metrics[d][m]
            tables["runs"].append(dict(**r,raw_predictions="missing",
                id_scope="manifest" if d=="dev100" else "flips_only",
                strict_delta_pp=round(100*(int(r["strict_valid_correct"])-
                    int(metrics[d]["v1"]["strict_valid_correct"]))/n,4)))
            if m!="v1":
                tables["vs_v1"].append(summary(d,"v1",m,(w,l),n,c))
            if m not in ("v1","original"):
                for tag,denom,flips in [
                    ("original_only",len(orig_only),len(w & orig_only)),
                    ("both_wrong",n-c-len(orig_only),len(w-orig_only)),
                    ("v1_only",len(v1_only),len(l & v1_only)),
                    ("both_right",c-len(v1_only),len(l-v1_only))]:
                    check(0 <= flips <= denom,(tag,d,m))
                    tables["strata"].append(dict(dataset=d,method=m,original_vs_v1=tag,
                        direction="rescue" if tag in ("original_only","both_wrong") else "harm",
                        n=denom,flips=flips,rate_pct=round(100*flips/denom,2) if denom else ""))
        for a,b in combinations(methods,2):
            wa, la = methods[a]
            wb, lb = methods[b]
            diff = compare(methods[a],methods[b])
            rec = summary(d,a,b,diff,n,int(metrics[d][a]["correct"]))
            check(rec["both_right"] + rec["wrong_to_right"] == int(metrics[d][b]["correct"]), (a,b))
            tables["pairs"].append(dict(**rec,shared_rescues_vs_v1=len(wa&wb),
                 shared_harms_vs_v1=len(la&lb),union_rescues_vs_v1=len(wa|wb),
                 union_harms_vs_v1=len(la|lb)))
        for label,members in groups.items():
            members = members or list(methods)[1:]
            if not set(members)<=methods.keys():
                continue
            w,l = (set.union(*seq) for seq in zip(*(methods[m] for m in members)))
            only = lambda pool,side: sum(sum(i in methods[m][side] for m in members)==1 for i in pool)
            tables["families"].append(dict(dataset=d,family=label,alternatives=len(members),
                baseline_correct=c,n=n,rescued_any=len(w),rescued_once=only(w,0),
                harmed_any=len(l),harmed_once=only(l,1),never_rescued=n-c-len(w),never_harmed=c-len(l),
                oracle_correct=c+len(w),oracle_pct=round(100*(c+len(w))/n,3),members=" ".join(members)))
            if d=="dev100":
                for tag in dict.fromkeys(causes.values()):
                    items={i for i in causes if causes[i]==tag}
                    tables["dev100_diagnosis"].append(dict(tag=tag,family=label,n=len(items),
                        rescued_any=len(items&w),never_rescued=" ".join(sorted(items-w))))
        for i in sorted(ids):
            correct = i not in (causes if d=="dev100" else wins)
            changed = [m for m,(w,l) in methods.items() if i in w or i in l]
            tables["cases"].append(dict(dataset=d,question_id=i,v1_correct=int(correct),
                direction=("harm" if correct else "rescue") if changed else "stable",
                count=len(changed),methods=" ".join(changed),review_tag=causes.get(i,"") if d=="dev100" else ""))
            if d=="dev100":
                tables["dev100_matrix"].append(dict(question_id=i,review_tag=causes.get(i,""),
                    **{m:int(correct != (m in changed)) for m in methods}))
    for m in changes["dev100"]:
        check(sum(row[m] for row in tables["dev100_matrix"]) == int(metrics["dev100"][m]["correct"]),m)
    for name,records in tables.items():
        save(name,records)
    page = (HERE/"viewer.html.in").read_text(encoding="utf-8")
    matrix = json.dumps(tables["dev100_matrix"], ensure_ascii=False).replace("<", "\\u003c")
    (HERE/"dev100.html").write_text(page.replace("__MATRIX__", matrix), encoding="utf-8")
    print("Validated", {k:len(v) for k,v in tables.items()})


if __name__ == "__main__":
    main()
