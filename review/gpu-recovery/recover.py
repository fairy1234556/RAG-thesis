"""Recover local MedRAG viewer records and reproduce the archived comparisons."""
import ast
import base64
import csv
import gzip
import html
import json
import math
import os
import re
import unicodedata
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

REPOSITORY = Path(__file__).resolve().parents[2]
WORKSPACE = Path(os.environ.get("MEDRAG_WORKSPACE", REPOSITORY.parent)).expanduser()
RECOVERY = Path(os.environ.get("MEDRAG_RECOVERY", WORKSPACE/"medrag-recovery")).expanduser()
NATIVE = WORKSPACE / "medrag-native"
SOURCE = Path(os.environ.get("MEDRAG_CODEX_SOURCE", Path.home()/"Documents/Codex")).expanduser()
TASK16 = SOURCE / "Task16"
OUTPUT = RECOVERY / "results"
ARCHIVE = REPOSITORY / "milestones/Task16"
ARMS = ("v1", "s1", "s2", "s3", "s4")
ROUTES = ("original", "bridge", "target")


def read_json(path):
    return json.loads(path.read_text())


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(name, rows):
    with (OUTPUT / name).open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def write_gzip_jsonl(name, rows):
    with gzip.open(OUTPUT / name, "wt", encoding="utf-8", compresslevel=4) as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def load_score():
    # Execute only the pinned local scorer and its wrapper. No ML imports.
    scope = {}
    paths = (
        (NATIVE / "MIRAGE/src/utils.py", "locate_answer"),
        (NATIVE / "scripts/run_test1273_max2048.py", "score_answer"),
    )
    from unittest.mock import patch
    scope.update(re=re, SimpleNamespace=SimpleNamespace, patch=patch)
    for path, name in paths:
        tree = ast.parse(path.read_text())
        node = next(x for x in tree.body if isinstance(x, ast.FunctionDef) and x.name == name)
        namespace = dict(scope)
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), namespace)
        scope[name] = namespace[name]
    scorer = SimpleNamespace(re=re)

    def locate(text):
        scorer_scope = scope["locate_answer"].__globals__
        scorer_scope["re"] = scorer.re
        try:
            return scope["locate_answer"](text)
        finally:
            scorer_scope["re"] = re

    scorer.locate_answer = locate
    return lambda answer: scope["score_answer"](scorer, answer)


def golden():
    return {
        "dev100": read_json(NATIVE / "data/medqa_dev100.json"),
        "holdout200": read_json(SOURCE / "Task15/holdout200/medqa_holdout200.json"),
        "test1273": read_json(NATIVE / "MIRAGE/benchmark.json")["medqa"],
        "valid200": read_json(TASK16 / "m16_valid200/medqa_valid200.json"),
    }


def recover_viewer(gold, score):
    with (TASK16 / "链路查看器.html").open() as stream:
        payload = next(line for line in stream if line.startswith("const data="))
    records = json.loads(payload.removeprefix("const data=").strip().removesuffix(";"))
    predictions, dev, inventory = [], {}, []
    for split in ("dev100", "holdout200", "test1273"):
        seen = set()

        def decoded():
            for name, key, marked_ok, _, marked_failed, fallback, blob in records:
                if name != split:
                    continue
                assert key not in seen, (split, key)
                seen.add(key)
                content = json.loads(gzip.decompress(base64.b64decode(blob)))
                assert content["row"] == {k: gold[split][key][k] for k in ("question", "options", "answer")}, (split, key)
                truth = gold[split][key]["answer"]
                answers = content["answers"]
                assert answers["v1"]["correct"] == marked_ok
                assert answers["v1"]["parse_failed"] == marked_failed
                missing_text = sum(not content["docs"].get(d, {}).get("content")
                                   for a in answers.values() for d in a.get("evidence_ids", []))
                assert missing_text == 0, (split, key, missing_text)
                assert all(len(t["ids"]) == len(set(t["ids"])) == len(t["scores"])
                           for t in content["top"].values())
                inventory.append(dict(split=split, id=key, arms=len(answers), routes=len(content["top"]),
                                      structured_fallback=fallback, pool=len(content["pool"]),
                                      text_documents=len(content["docs"])))
                for arm, answer in answers.items():
                    choice, failed = score(answer["answer"])
                    assert (choice, failed, choice == truth) == (
                        answer["parsed_answer"], answer["parse_failed"], answer["correct"]
                    ), (split, key, arm)
                    predictions.append(prediction(split, key, "task16_legacy_viewer", arm, truth,
                                                  choice, failed, "raw_answer",
                                                  answer.get("reached_token_limit", int(answer["generated_tokens"] >= 2048)),
                                                  answer.get("context_truncated", "")))
                if split == "dev100":
                    dev[key] = content
                yield dict(split=split, id=key, version="task16_legacy_viewer",
                           structured_fallback=bool(fallback), **content)

        write_gzip_jsonl(f"p1_{split}_viewer.jsonl.gz", decoded())
        assert seen == set(gold[split]), (split, len(seen))
    write_csv("p1_viewer_inventory.csv", inventory)
    return predictions, dev


def prediction(split, key, version, arm, gold, choice, failed, source, capped="", truncated=""):
    return dict(split=split, id=key, version=version, method=arm, gold=gold, prediction=choice,
                correct=int(choice == gold), strict_correct=int(choice == gold and not failed),
                parse_failed=int(failed), generation_capped=capped,
                context_truncated=truncated, verification=source)


def recover_s1(gold, score, dev):
    folder = TASK16 / "S1_S4_Dev100复查"
    displayed = {r["题号"]: r for r in read_csv(folder / "逐题对照.csv")}
    page = (folder / "逐题证据复查.html").read_text()
    cases = re.split(r'<details class="case [^"]+" id="(dev_\d+)">', page)
    records, predictions, mechanisms = [], [], []
    for key, case in zip(cases[1::2], cases[2::2]):
        legacy, row, truth = dev[key], displayed[key], gold[key]["answer"]
        assert truth == row["标准"]
        answers = {}
        for name, header, reply in re.findall(
            r"<details><summary>(V1|S[1-4])　([^<]*)</summary><article>(.*?)</article></details>",
            case, re.S
        ):
            raw = html.unescape(reply)
            choice, failed = score(raw)
            assert choice == row[name] == header[0], (key, name, choice, row[name])
            assert failed == (name in re.findall(r"S[1-4]|V1", row["解析失败组"])), (key, name)
            tokens = int(re.search(r"(\d+) tokens", header)[1])
            answers[name.lower()] = dict(answer=raw, prediction=choice, parse_failed=failed,
                                         generated_tokens=tokens)
            predictions.append(prediction("dev100", key, "task16_s1_s4_viewer", name.lower(),
                                          truth, choice, failed, "raw_answer_html", int(tokens >= 2048)))
        assert set(answers) == set(ARMS), (key, list(answers))
        assert answers["v1"]["answer"] == legacy["answers"]["v1"]["answer"], key
        evidence, ranks = {}, {arm: {} for arm in ARMS}
        table = re.search(r"<tbody>(.*?)</tbody>", case, re.S)[1]
        for item in re.findall(r"<tr>(.*?)</tr>", table, re.S):
            pool_rank, article, routes, *arm_data = re.findall(r"<td[^>]*>(.*?)</td>", item, re.S)
            doc_id = html.unescape(re.search(r"<summary>([^ <]+)", article)[1])
            assert doc_id not in evidence, (key, doc_id)
            evidence[doc_id] = dict(pool_rank=int(pool_rank), routes=routes,
                                    medcpt_display_score=float(arm_data[-2]),
                                    cover_display_score=float(arm_data[-1]),
                                    labels=[html.unescape(label) for label in re.findall(r"<em>(.*?)</em>", article)])
            for arm, position in zip(ARMS, arm_data[:5]):
                if position.isdigit():
                    assert int(position) not in ranks[arm], (key, arm, position)
                    ranks[arm][int(position)] = doc_id
        for arm in ARMS:
            assert set(ranks[arm]) == set(range(1, 33)), (key, arm)
            answers[arm]["evidence_ids"] = [ranks[arm][pos] for pos in range(1, 33)]
        orders = {arm: answers[arm]["evidence_ids"] for arm in ARMS}
        assert set(evidence) == set(legacy["pool"]), key
        assert [d for d in sorted(evidence, key=lambda d: evidence[d]["pool_rank"])] == legacy["pool"], key
        assert orders["v1"] == legacy["answers"]["v1"]["evidence_ids"], key
        assert set(orders["v1"]) == set(orders["s1"]) and set(orders["s2"]) == set(orders["s3"]), key
        route_sets = [set(legacy["top"].get(route, {}).get("ids", [])) for route in ROUTES]
        joint = {d for d in evidence if sum(d in r for r in route_sets) >= 2}
        assert len(joint.intersection(orders["v1"])) == int(row["多路共同命中数"]), key
        for arm, score_name in (("s1", "medcpt_display_score"), ("s3", "medcpt_display_score")):
            values = [evidence[d][score_name] for d in orders[arm]]
            assert values == sorted(values, reverse=True), (key, arm)
        for arm, score_name in (("s2", "medcpt_display_score"), ("s4", "cover_display_score")):
            selected = set(orders[arm])
            assert orders[arm] == [d for d in legacy["pool"] if d in selected], (key, arm)
            if selected != set(evidence):
                assert min(evidence[d][score_name] for d in selected) >= max(
                    evidence[d][score_name] for d in set(evidence) - selected
                ), (key, arm)
        records.append(dict(split="dev100", id=key, version="task16_s1_s4_viewer",
                            answers=answers, evidence=evidence, comparison_notes=row))
        ok = {arm: int(answers[arm]["prediction"] == truth) for arm in ARMS}
        direct = {d for d, label in legacy["labels"].items() if label == "D"}
        mechanisms.append(dict(
            id=key, **ok, v1_s1_order_changed=int(orders["v1"] != orders["s1"]),
            s2_s3_order_changed=int(orders["s2"] != orders["s3"]),
            **{arm + "_multi_route": len(joint.intersection(orders[arm])) for arm in ARMS},
            **{arm + "_lacks_route_top4": sum(not set(orders[arm]).intersection(
                legacy["top"].get(route, {}).get("ids", [])[:4])
                for route in ROUTES if route in legacy["top"]) for arm in ARMS},
            **{arm + "_known_D_in_input": len(direct.intersection(orders[arm])) for arm in ARMS},
            **{arm + "_v1_known_D_retained": len(direct.intersection(orders["v1"], orders[arm]))
               for arm in ARMS},
            s2_replaced=len(set(orders["s2"]) - set(orders["v1"])),
            s4_replaced=len(set(orders["s4"]) - set(orders["v1"])),
            medcpt_query_truncated_pairs=int(row["MedCPT题干截断对数"]),
            cover_query_truncated=int(row["CoveR问题截断"] in ("是", "1", "True")),
            legacy_first_check=row["先前首查项"],
            legacy_review_note=row["本次对照核查"],
        ))
    assert len(records) == len({r["id"] for r in records}) == len(gold)
    write_gzip_jsonl("p1_dev100_s1_s4_viewer.jsonl.gz", records)
    write_csv("p3_dev100_mechanisms.csv", sorted(mechanisms, key=lambda x:x["id"]))
    return predictions


def recover_valid(gold, score):
    folder = TASK16 / "M16_Valid200复查"
    paired = read_csv(folder / "200题配对记录.csv")
    flips = {row["题号"]: row for row in read_csv(folder / "15题正误翻转核查.csv")}
    assert len(paired) == len({r["题号"] for r in paired}) == len(gold)
    assert len(flips) == 15
    predictions = []
    for row in paired:
        key = row["题号"]
        truth = gold[key]["answer"]
        assert row["标准"] == truth
        assert (row["V1正确"] != row["M16正确"]) == (key in flips)
        for name in ("V1", "M16"):
            choice, failed = row[name], row[name + "解析失败"] in ("1", "True")
            assert int(row[name + "正确"]) == (choice == truth)
            source = "stored_prediction"
            if key in flips:
                assert score(flips[key][name + "完整回答"]) == (choice, failed)
                source = "raw_answer_csv"
            predictions.append(prediction("valid200", key, "task16_m16_review", name.lower(),
                                          truth, choice, failed, source))
    return predictions


def local_native(gold, score):
    base = NATIVE / "runs/medrag"
    predictions = []
    for split, run, subdir in (
        ("dev100", "dev100_max2048", ""), ("test1273", "test1273_max2048", "records")
    ):
        rows = []
        for key, item in gold[split].items():
            row = read_json(base / run / subdir / (key + ".json"))
            choice, failed = score(row["answer"])
            truth = item["answer"]
            assert row["id"] == key and row["gold"] == truth, (split, key)
            assert (row["parsed_answer"], row["parse_failed"], row["correct"]) == (
                choice, failed, choice == truth
            ), (split, key)
            rows.append(prediction(split, key, "native_max2048", "original", truth, choice,
                                   failed, "raw_answer_json", int(row["generated_tokens"] >= 2048)))
        summary = read_json(base / run / "summary.json")
        assert summary["correct"] == sum(r["correct"] for r in rows)
        assert summary["parse_failed"] == sum(r["parse_failed"] for r in rows)
        assert summary["reached_token_limit"] == sum(r["generation_capped"] for r in rows)
        predictions.extend(rows)
    return predictions


def paired_row(first, second):
    common = first.keys() & second.keys()
    changes = Counter((first[k]["correct"], second[k]["correct"]) for k in common)
    bad_bad, wins, losses, good_good = (changes[f] for f in ((0, 0), (0, 1), (1, 0), (1, 1)))
    delta = wins - losses
    n = len(common)
    assert delta == sum(second[k]["correct"] - first[k]["correct"] for k in common)
    p = min(1.0, 2 * sum(math.comb(wins + losses, x) for x in range(min(wins, losses) + 1))
            / 2**(wins + losses))
    # Paired normal interval on per-question differences (-1, 0, +1).
    error = 1.96 * math.sqrt((wins + losses - delta**2 / n) / (n * (n - 1)))
    return dict(n=n, wrong_to_right=wins, right_to_wrong=losses, both_correct=good_good,
                both_wrong=bad_bad, net=delta, delta_pp=100 * delta/n,
                strict_net=sum(second[k]["strict_correct"] - first[k]["strict_correct"] for k in common),
                correction_rate=wins/(bad_bad + wins) if bad_bad + wins else "",
                corruption_rate=losses/(good_good + losses) if good_good + losses else "",
                ci95_low_pp=100*(delta/n-error), ci95_high_pp=100*(delta/n+error),
                exact_mcnemar_p=p)


def summarize(predictions):
    groups = {}
    for row in predictions:
        key = tuple(row[k] for k in ("split", "version", "method"))
        assert row["id"] not in groups.setdefault(key, {}), (key, row["id"])
        groups[key][row["id"]] = row
    scores, pairs, overlaps, oracles = [], [], [], []
    for (split, version, arm), group in sorted(groups.items()):
        counts = lambda field: sum(int(row[field]) for row in group.values() if row[field] != "")
        scores.append(dict(split=split, version=version, method=arm, n=len(group),
                           correct=counts("correct"), strict_correct=counts("strict_correct"),
                           parse_failed=counts("parse_failed"),
                           default_a_correct=counts("correct")-counts("strict_correct"),
                           generation_capped=counts("generation_capped"),
                           cap_flags_available=sum(r["generation_capped"] != "" for r in group.values()),
                           context_truncated=counts("context_truncated"),
                           context_flags_available=sum(r["context_truncated"] != "" for r in group.values()),
                           raw_reparsed=sum(r["verification"].startswith("raw") for r in group.values())))
        for (other_split, other_version, other_arm), other in sorted(groups.items()):
            if (split, version) == (other_split, other_version) and arm != other_arm:
                pairs.append(dict(split=split, version=version, reference=arm,
                                  method=other_arm, **paired_row(group, other)))
    splits = sorted({(s, v) for s,v,m in groups if m == "v1"})
    membership = []
    for split, version in splits:
        ref = groups[split, version, "v1"]
        arms = sorted(m for s, v, m in groups if (s,v) == (split,version) and m != "v1")
        wins, losses = {}, {}
        for arm in arms:
            other = groups[split, version, arm]
            common = ref.keys() & other.keys()
            wins[arm] = {k for k in common if not ref[k]["correct"] and other[k]["correct"]}
            losses[arm] = {k for k in common if ref[k]["correct"] and not other[k]["correct"]}
        any_win = set().union(*wins.values())
        any_loss = set().union(*losses.values())
        ref_correct = sum(row["correct"] for row in ref.values())
        oracles.append(dict(split=split, version=version, n=len(ref), v1_correct=ref_correct,
                            any_correction=len(any_win), any_corruption=len(any_loss),
                            all_methods_wrong=len(ref)-ref_correct-len(any_win),
                            all_methods_correct=ref_correct-len(any_loss),
                            oracle_correct=ref_correct+len(any_win),
                            oracle_delta_pp=100*len(any_win)/len(ref)))
        for arm in arms:
            for other in arms:
                if arm < other:
                    overlaps.append(dict(split=split, version=version, method_a=arm, method_b=other,
                                         corrected_by_both=len(wins[arm] & wins[other]),
                                         corrupted_by_both=len(losses[arm] & losses[other])))
        for key in sorted(ref):
            membership.append(dict(split=split, version=version, id=key, v1_correct=ref[key]["correct"],
                                   correctors=" ".join(arm for arm in arms if key in wins[arm]),
                                   corruptors=" ".join(arm for arm in arms if key in losses[arm])))
    for row in read_csv(ARCHIVE / "metrics.csv"):
        key = (row["dataset"], "task16_legacy_viewer", row["method"])
        act = next((x for x in scores if tuple(x[k] for k in ("split","version","method")) == key), None)
        assert act is not None, key
        for old, new in (("n","n"), ("correct","correct"), ("strict_valid_correct","strict_correct"),
                         ("parse_failed","parse_failed"), ("default_correct","default_a_correct"),
                         ("cap","generation_capped"), ("truncated","context_truncated")):
            assert int(row[old]) == act[new], (key, old)
    checks = 0
    for row in read_csv(ARCHIVE / "changes.csv"):
        split = row["dataset"]
        first = groups.get((split,"task16_legacy_viewer",row["from_group"]))
        second = groups.get((split,"task16_legacy_viewer",row["to_group"]))
        if first is None or second is None:
            continue
        expected = dict(win_ids=set(), loss_ids=set())
        for key in first.keys() & second.keys():
            a, b = first[key]["correct"], second[key]["correct"]
            if a != b:
                expected["win_ids" if b else "loss_ids"].add(key)
        assert all(set(row[k].split()) == expected[k] for k in expected), (split,row["to_group"])
        checks += 1
    print(f"Verified legacy archived flip ID lists: {checks}")
    write_csv("p2_scores.csv", scores)
    write_csv("p2_pairs.csv", pairs)
    write_csv("p2_overlap.csv", overlaps)
    write_csv("p2_oracle.csv", oracles)
    write_csv("p2_flip_membership.csv", membership)


def dataset_overlap(gold):
    def norm(text):
        return re.sub(r"\W+", "", unicodedata.normalize("NFKC", text).casefold())
    full = {f"dev_{idx:04}": row for idx, row in enumerate(
        json.loads(line) for line in (NATIVE / "data/medqa_dev.jsonl").read_text().splitlines() if line)}
    rows = []
    for split, data in gold.items():
        groups = Counter(norm(row["question"]) for row in data.values())
        rows.append(dict(split=split, n=len(data), duplicate_normalized_stems=len(data)-len(groups),
                         matching_dev_source_id_and_stem=sum(
                             k in full and norm(row["question"]) == norm(full[k]["question"]) for k,row in data.items())))
    pairs = []
    for a, x in gold.items():
        for b, y in gold.items():
            if a >= b:
                continue
            pairs.append(dict(split_a=a, split_b=b, same_id=len(x.keys() & y.keys()),
                              normalized_stem_overlap=len({norm(r["question"]) for r in x.values()} &
                                                          {norm(r["question"]) for r in y.values()})))
    write_csv("p1_split_checks.csv", rows)
    write_csv("p1_split_overlap.csv", pairs)
    used = set().union(*(x.keys() for s,x in gold.items() if s != "test1273"))
    stems = {norm(row["question"]) for data in gold.values() for row in data.values()}
    eligible = [r for k, r in full.items() if k not in used and norm(r["question"]) not in stems]
    print("Development pool", len(full), "after known exclusions", len(eligible),
          "unique normalized stems", len({norm(r["question"]) for r in eligible}))


def main():
    score, gold = load_score(), golden()
    OUTPUT.mkdir(exist_ok=True)
    predictions, dev = recover_viewer(gold, score)
    predictions.extend(recover_s1(gold["dev100"], score, dev))
    predictions.extend(recover_valid(gold["valid200"], score))
    predictions.extend(local_native(gold, score))
    write_csv("p2_predictions.csv", sorted(predictions, key=lambda row: tuple(
        row[k] for k in ("split", "id", "version", "method"))))
    summarize(predictions)
    dataset_overlap(gold)
    print("Prediction rows", len(predictions))


if __name__ == "__main__":
    main()
