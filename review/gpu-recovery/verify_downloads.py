"""Verify downloaded MedRAG records without loading the retrieval or generation models."""
import ast
import gzip
import hashlib
import importlib.util
import json
import math
import random
import re
from types import SimpleNamespace
from collections import Counter
from pathlib import Path

from recover import (
    ARMS, NATIVE, OUTPUT, RECOVERY, ROUTES, SOURCE, TASK16, golden, load_score,
    paired_row, prediction, read_csv, read_json, write_csv,
)

INCOMING = RECOVERY / "incoming"
if not INCOMING.is_dir():
    INCOMING = Path(__file__).parent / "raw"
OLD = "medqa_test1273_comparison_v1"
NIGHT = "test1273_v1_ablation_night_v1"
DEV = "dev100_s1_s4_v1"
VALID = "m16_valid200_v1"
REMAIN = "test1273_v1_remaining_v1"
SINGLE = "test1273_v1_single_routes_v1"
SPLITS = {OLD: "test1273", NIGHT: "test1273", DEV: "dev100", VALID: "valid200",
          REMAIN: "test1273", SINGLE: "test1273"}
ALIASES = {"structured_rrf": "v1", "generic_rrf": "generic", "adaptive": "m16"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(valid, message):
    if not valid:
        raise ValueError(message)


def load_function(path, name, scope):
    tree = ast.parse(path.read_text())
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), scope)
    return scope[name]


def compare_flags(answer, archived, key):
    for field in ("answer", "parsed_answer", "parse_failed", "correct", "evidence_ids",
                  "reached_token_limit", "context_truncated"):
        if field in archived:
            check(archived[field] == answer[field], (key, field))


def record_ids(path):
    return {f.stem for f in path.glob("*.json") if f.stem.startswith("dev_") or f.stem.isdecimal()}


def get_lists(retrieval):
    lists = {k: x["ids"] for k,x in retrieval["top32"].items()}
    for name, ids in lists.items():
        check(len(ids) == len(set(ids)) == len(retrieval["top32"][name]["scores"]) == 32,
              ("broken top32", name))
    check(("bridge" in lists) == ("target" in lists), "partial structured routes")
    return lists


class Verification:
    def __init__(self):
        self.gold = golden()
        self.score = load_score()
        spec = importlib.util.spec_from_file_location("ranking", SOURCE / "Task15/select_evidence.py")
        self.ranking = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.ranking)
        self.config = {run: read_json(INCOMING/run/"config.json") for run in SPLITS}
        self.summary = {run: read_json(INCOMING/run/"summary.json") for run in (OLD, NIGHT, DEV, VALID)}
        self.predictions = {}
        self.coverage = []
        self.pairs = []
        self.features = []
        self.verify_config()

    def verify_config(self):
        benchmark = NATIVE / "MIRAGE/benchmark.json"
        dataset = dict.fromkeys(SPLITS, benchmark)
        dataset[DEV] = NATIVE / "data/medqa_dev100.json"
        dataset[VALID] = TASK16 / "m16_valid200/medqa_valid200.json"
        hashes = []
        for run, cfg in self.config.items():
            check(cfg["ids"] == list(dict.fromkeys(cfg["ids"])), (run, "duplicate config ID"))
            check(set(cfg["ids"]) == set(self.gold[SPLITS[run]]), (run, "subject roster mismatch"))
            check(cfg["dataset_sha256"] == sha(dataset[run].read_bytes()), (run, "dataset hash"))
            check((cfg["k"], cfg["rrf_k"], cfg["seed"], cfg["answer_max_new_tokens"]) ==
                  (32, 100, 42, 2048), (run, "run settings"))
            for name, expected in cfg["script_sha256"].items():
                paths = [folder / name for folder in (SOURCE/"Task15", TASK16, TASK16/"m16_valid200", NATIVE/"scripts")]
                available = [p for p in paths if p.is_file()]
                matched = next((p for p in available if sha(p.read_bytes()) == expected), None)
                hashes.append(dict(run=run, script=name, expected_sha256=expected,
                                   local_status="match" if matched else "hash_differs" if available else "missing",
                                   local_file=str(matched or (available[0] if available else ""))))
        write_csv("p1_download_script_hashes.csv", hashes)
        for run in (NIGHT, REMAIN, SINGLE):
            for field in ("ids", "dataset_sha256", "official_commits", "model", "index", "k",
                          "rrf_k", "query_max_new_tokens", "answer_max_new_tokens", "seed"):
                check(self.config[run][field] == self.config[OLD][field], (run, "shared config", field))
            prompt_key = "prompts" if run == NIGHT else "reference_prompts"
            check(self.config[run][prompt_key] == self.config[OLD]["prompts"], (run, "reference prompts"))
            check(self.config[run]["source_config_sha256"] ==
                  sha((INCOMING/OLD/"config.json").read_bytes()), (run, "original config link"))
        check(self.config[SINGLE]["source_ablation_config"] ==
              sha((INCOMING/NIGHT/"config.json").read_bytes()), "single routes ablation config link")

    def add(self, run, key, group, answer, expected_ids, docs, origin=""):
        check(answer["evidence_ids"] == expected_ids and len(set(expected_ids)) == len(expected_ids) == 32,
              (run, key, group, "ordered input"))
        check(all(d in docs and docs[d]["content"].strip() for d in expected_ids),
              (run, key, group, "missing evidence"))
        split = SPLITS[run]
        truth = self.gold[split][key]["answer"]
        choice, failed = self.score(answer["answer"])
        check((choice, failed, choice == truth) ==
              (answer["parsed_answer"], answer["parse_failed"], answer["correct"]),
              (run, key, group, "MIRAGE score"))
        check(answer["reached_token_limit"] == (answer["generated_tokens"] >= 2048),
              (run, key, group, "generation length"))
        row = prediction(split, key, run, ALIASES.get(group, group), truth, choice, failed,
                         "downloaded_raw_json", int(answer["reached_token_limit"]),
                         int(answer["context_truncated"]))
        table = self.predictions.setdefault((run, group), {})
        check(key not in table, (run,key,group,"duplicate prediction"))
        table[key] = dict(**row, origin=origin)

    def check_summary(self, saved, table):
        n = len(table)
        wanted = dict(n=n, correct=sum(x["correct"] for x in table.values()),
                      parse_failed=sum(x["parse_failed"] for x in table.values()),
                      hit_limit=sum(x["generation_capped"] for x in table.values()),
                      truncated=sum(x["context_truncated"] for x in table.values()),
                      fallback_correct=sum(x["correct"]-x["strict_correct"] for x in table.values()))
        for alias, name in (("capped","hit_limit"), ("reached_token_limit","hit_limit"),
                            ("context_truncated","truncated"), ("fallback_a_correct","fallback_correct")):
            wanted[alias] = wanted[name]
        for name, value in wanted.items():
            if name in saved:
                check(saved[name] == value, (name, saved[name], value))
        if "generated" in saved:
            n_generated = sum(x["origin"] == "generated" for x in table.values())
            check(saved["generated"] == n_generated, ("generation count", n_generated))
        if "reused" in saved:
            check(saved["reused"] == sum(x["origin"] not in ("generated","") for x in table.values()),
                  "reused count")

    def pair(self, run, arm, first, reference, saved=None, scope="full"):
        table = self.predictions[run,arm]
        keys = first.keys() & table.keys()
        wins = {k for k in keys if not first[k]["correct"] and table[k]["correct"]}
        losses = {k for k in keys if first[k]["correct"] and not table[k]["correct"]}
        if saved is not None:
            check(wins == set(saved["wrong_to_right"]) and losses == set(saved["right_to_wrong"]),
                  (run, reference, arm, "flip IDs"))
        metric = paired_row(first, table)
        if saved is not None:
            for key in ("delta_percentage_points", "delta_pp", "delta_pp_vs_v1", "mcnemar_exact_p"):
                if key in saved:
                    field = "exact_mcnemar_p" if key == "mcnemar_exact_p" else "delta_pp"
                    check(math.isclose(saved[key], metric[field], rel_tol=1e-8), (run, reference,arm,key))
        self.pairs.append(dict(run=run, scope=scope, reference=ALIASES.get(reference,reference),
                               method=ALIASES.get(arm,arm), reference_correct=sum(first[k]["correct"] for k in keys),
                               correct=sum(table[k]["correct"] for k in keys), **metric,
                               win_ids=" ".join(sorted(wins)), loss_ids=" ".join(sorted(losses))))

    def official(self):
        folder = INCOMING/OLD
        cfg = self.config[OLD]
        benchmark = self.gold["test1273"]
        check(record_ids(folder/"records") == set(benchmark), "old record ID coverage")
        archived = self.archived("test1273")
        export_paths = {}
        for group in cfg["groups"]:
            exports = list((folder/"mirage_predictions"/group).rglob("test_*.json"))
            check(len(exports)==1273 and {x.stem[5:] for x in exports} == set(benchmark),
                  (group, "MIRAGE exports"))
            export_paths[group] = {x.stem[5:]:x for x in exports}
        for key in cfg["ids"]:
            raw = (folder/"records"/(key+".json")).read_bytes()
            digest = sha(raw)
            check(digest == self.config[NIGHT]["source_sha256"][key] ==
                  self.config[REMAIN]["reference_hashes"][key][0] ==
                  self.config[SINGLE]["reference_hashes"][key][0], (key, "old record digest link"))
            data = json.loads(raw)
            row, ret, answers = benchmark[key], data["retrieval"], data["answers"]
            lists = get_lists(ret)
            docs = ret["documents"]
            check(data["id"]==key and data["gold"]==row["answer"] and ret["question"]==row["question"],
                  (key,"old inputs"))
            check(ret["top32"] == archived[key]["top"] and docs == archived[key]["docs"],
                  (key, "legacy retrieval copy"))
            scores = {name:dict(zip(ret["doc_ids"], x)) for name,x in ret["scores_by_query"].items()}
            orders,_ = self.ranking.compare(lists,scores)
            check(set(answers) == set(cfg["groups"]), (key, "old arms"))
            for group, answer in answers.items():
                self.add(OLD,key,group,answer,orders[group],docs)
                check(read_json(export_paths[group][key]) == [answer["answer"]], (key,group,"export text"))
                compare_flags(answer,archived[key]["answers"][ALIASES.get(group,group)],key)
        summary = self.summary[OLD]
        check(summary["total"] == 1273 and summary["scope"] == "mirage_medqa_test1273", "old summary flags")
        for arm, row in summary["groups"].items():
            self.check_summary(row,self.predictions[OLD,arm])
        for name, values in summary["comparisons"].items():
            a,b = name.split("_to_")
            self.pair(OLD,b,self.predictions[OLD,a],a,values)

    @staticmethod
    def archived(split):
        with gzip.open(OUTPUT/f"p1_{split}_viewer.jsonl.gz","rt",encoding="utf-8") as stream:
            return {r["id"]:r for r in map(json.loads,stream)}

    def night(self):
        folder = INCOMING/NIGHT
        cfg = self.config[NIGHT]
        summary = self.summary[NIGHT]
        check(summary["total"]==1273 and summary["complete"] is True, "night completion")
        old_v1 = self.predictions[OLD,"structured_rrf"]
        self.check_summary(summary["groups"]["v1"],old_v1)
        for arm in cfg["arms"]:
            check(record_ids(folder/arm)==set(self.gold["test1273"]), (arm,"night coverage"))
        for key in cfg["ids"]:
            src = read_json(INCOMING/OLD/"records"/(key+".json"))
            ret, answers = src["retrieval"], src["answers"]
            lists = get_lists(ret)
            cache = {}
            for arm in dict.fromkeys(["structured_rrf", *self.config[OLD]["groups"]]):
                a = answers[arm]
                cache.setdefault(tuple(a["evidence_ids"]),("source/"+arm,a))
            for arm, routes in cfg["arms"].items():
                raw = (folder/arm/(key+".json")).read_bytes()
                if arm=="no_target":
                    check(sha(raw)==self.config[REMAIN]["reference_hashes"][key][1]
                          ==self.config[SINGLE]["reference_hashes"][key][1], (key,"night record link"))
                data = json.loads(raw)
                check(data["id"]==key and data["group"]==arm
                      and data["source_sha256"]==cfg["source_sha256"][key], (key,arm,"source"))
                ids = self.ranking.fuse([lists[q] for q in routes])[:32] if "bridge" in lists else lists["original"]
                answer, origin = data["answer"],data["origin"]
                cached = cache.get(tuple(ids))
                check((origin,answer)==cached if cached else origin=="generated", (key,arm,"reuse"))
                cache.setdefault(tuple(ids),(arm,answer))
                self.add(NIGHT,key,arm,answer,ids,ret["documents"],origin)
                v1 = answers["structured_rrf"]
                new = self.predictions[NIGHT,arm][key]
                self.features.append(dict(id=key, method=arm, v1_correct=int(v1["correct"]),
                                          method_correct=new["correct"],
                                          replacements=len(set(ids)-set(v1["evidence_ids"])),
                                          same_order=int(ids==v1["evidence_ids"]),
                                          parse_failed=new["parse_failed"], v1_parse_failed=int(v1["parse_failed"]),
                                          fallback=int("bridge" not in lists)))
        for arm in cfg["arms"]:
            values = summary["groups"][arm]
            check(values==read_json(folder/arm/"summary.json"), (arm,"group summary"))
            self.check_summary(values,self.predictions[NIGHT,arm])
            self.pair(NIGHT,arm,old_v1,"v1",values)
        write_csv("p2_official_ablation_cases.csv", self.features)

    def dev(self):
        folder = INCOMING/DEV
        cfg = self.config[DEV]
        summary = self.summary[DEV]
        check(summary["dev100_complete"] is True and summary["total"]==100
              and set(summary["ids"])==set(cfg["ids"]), "S1-S4 summary scope")
        check(record_ids(folder)==record_ids(folder/"scores")==set(cfg["ids"]), "S1-S4 records and scores")
        plan = load_function(TASK16/"run_dev100_s1_s4.py","plan",dict(check=check,math=math))
        archived = self.archived("dev100")
        with gzip.open(OUTPUT/"p1_dev100_s1_s4_viewer.jsonl.gz","rt",encoding="utf-8") as stream:
            review = {r["id"]:r for r in map(json.loads,stream)}
        stats = Counter()
        detail = []
        for key in cfg["ids"]:
            src = archived[key]
            raw = (folder/"scores"/(key+".json")).read_bytes()
            full = json.loads(raw)
            record = read_json(folder/(key+".json"))
            check(record["id"]==full["id"]==key and record["gold"]==self.gold["dev100"][key]["answer"]
                  and record["v1_sha256"]==full["v1_sha256"]==cfg["v1_sha256"][key]
                  and record["scores_sha256"]==sha(raw), (key,"S1-S4 links"))
            pool = src["pool"]
            lists = [src["top"][q]["ids"] for q in ROUTES if q in src["top"]]
            check(pool==full["pool"]==self.ranking.fuse(lists), (key, "pool RRF"))
            orders = plan(pool,full)
            check(orders==full["orders"] and set(record["answers"])==set(ARMS), (key,"full precision plans"))
            check(set(orders["v1"])==set(orders["s1"]) and set(orders["s2"])==set(orders["s3"]),
                  (key,"ordering control"))
            compare_flags(record["answers"]["v1"],src["answers"]["v1"],key)
            for arm, answer in record["answers"].items():
                clean = review[key]["answers"][arm]
                check((clean["answer"],clean["evidence_ids"],clean["parse_failed"]) ==
                      (answer["answer"],answer["evidence_ids"],answer["parse_failed"]), (key,arm,"viewer copy"))
                self.add(DEV,key,arm,answer,orders[arm],src["docs"],record["source"][arm])
            stat = record["stats"]
            check(stat["candidates"]==len(pool) and all(stat[k]==full[k] for k in stat if k!="candidates"),
                  (key,"scoring stats"))
            stats.update(stat)
            detail.append(dict(id=key, **stat,
                               s1_order_changes=sum(a!=b for a,b in zip(orders["v1"],orders["s1"])),
                               s3_order_changes=sum(a!=b for a,b in zip(orders["s2"],orders["s3"])),
                               s2_replaced=len(set(orders["s2"])-set(orders["v1"])),
                               s4_replaced=len(set(orders["s4"])-set(orders["v1"]))))
        for key,value in stats.items():
            check(math.isclose(value,summary["scoring"][key],rel_tol=1e-8), (key,"aggregate score stats"))
        for arm, row in summary["groups"].items():
            self.check_summary(row,self.predictions[DEV,arm])
        for name, row in summary["comparisons"].items():
            a,b=name.split("_to_")
            self.pair(DEV,b,self.predictions[DEV,a],a,row)
        write_csv("p3_s1_s4_full_precision.csv",detail)

    def valid(self):
        folder = INCOMING/VALID
        cfg, summary = self.config[VALID], self.summary[VALID]
        check(summary["complete_200"] is True and summary["total"]==200
              and set(summary["ids"])==set(cfg["ids"]), "M16 completion")
        check(record_ids(folder)==set(cfg["ids"]), "M16 records")
        manifest = read_json(folder/"manifest.json")
        local_path = TASK16/"m16_valid200/manifest.json"
        proposed = manifest["sample_ids"]
        eligible = sorted({f"dev_{i:04d}" for i in range(1272)}-set().union(*manifest["prior_ids"].values()))
        check(proposed==cfg["ids"]==random.Random(42).sample(eligible,200)
              and proposed==read_json(local_path)["sample_ids"] and cfg["dataset_sha256"]==manifest["dataset_sha256"],
              "M16 frozen sampling and corpus")
        check(sha(local_path.read_bytes())==cfg["manifest_sha256"]
              or sha((folder/"manifest.json").read_bytes())==cfg["manifest_sha256"], "M16 manifest digest")
        select = load_function(TASK16/"m16_valid200/run_m16_valid200.py","select",dict(check=check,math=math))
        trigger, fallback, rows = set(), set(), []
        saved = {r["题号"]:r for r in read_csv(TASK16/"M16_Valid200复查/200题配对记录.csv")}
        for key in cfg["ids"]:
            rec = read_json(folder/(key+".json"))
            ret = rec["retrieval"]
            check(rec["id"]==key and ret["question"]==self.gold["valid200"][key]["question"],
                  (key, "M16 question"))
            lists = get_lists(ret)
            check(set(lists) in (set(ROUTES),{"original"}), (key,"M16 routes"))
            pool = self.ranking.fuse([lists[q] for q in ROUTES if q in lists])
            multiplicity = Counter(d for ids in lists.values() for d in ids)
            shared = [d for d in pool[:32] if multiplicity[d]>=2]
            active = len(shared)>=cfg["threshold"]==16
            check(rec["route"]==dict(pool=pool,shared=shared,M=len(shared),use_s2=active),
                  (key,"M16 routing"))
            if len(lists)==1:
                fallback.add(key)
            ids = pool[:32]
            if active:
                trigger.add(key)
                raw = read_json(folder/"scores"/(key+".json"))
                ids = select(pool, raw["ce"])
                check(raw["id"]==key and raw["pool"]==pool and raw["ids"]==ids
                      and rec["ce_query_cut_pairs"]==raw["ce_query_cut_pairs"], (key, "M16 full precision selection"))
            origin = "v1" if not active else "identical" if ids==pool[:32] else "s2"
            check(rec["source"]==origin and (origin=="s2" or rec["v1"]==rec["adaptive"]), (key,"M16 reuse"))
            for arm, order in (("v1",pool[:32]),("adaptive",ids)):
                self.add(VALID,key,arm,rec[arm],order,ret["documents"],origin if arm=="adaptive" else "")
                check(saved[key]["M16" if arm=="adaptive" else "V1"]==rec[arm]["parsed_answer"],
                      (key,arm,"M16 saved letter"))
            rows.append(dict(id=key,M=len(shared),triggered=int(active),fallback=int(key in fallback),
                             origin=origin,replaced=len(set(ids)-set(pool[:32])),
                             ce_query_cut_pairs=rec["ce_query_cut_pairs"],
                             v1_correct=int(rec["v1"]["correct"]),m16_correct=int(rec["adaptive"]["correct"]),
                             parse_failed_v1=int(rec["v1"]["parse_failed"]),
                             parse_failed_m16=int(rec["adaptive"]["parse_failed"])))
        extra = record_ids(folder/"scores")-trigger
        smoke = read_json(folder/"smoke_summary.json")
        check(extra==set(smoke["ids"][:1] if smoke["ce_only_check"] else [])
              and record_ids(folder/"scores")==trigger|extra
              and summary["triggered"]==len(trigger)
              and fallback==set(summary["fallback_ids"]), "M16 scoring scope")
        check(sum(r["ce_query_cut_pairs"] for r in rows)==summary["ce_query_cut_pairs"],"M16 truncation count")
        for a, values in summary["groups"].items():
            self.check_summary(values,self.predictions[VALID,a])
        self.pair(VALID,"adaptive",self.predictions[VALID,"v1"],"v1",summary)
        write_csv("p3_valid200_m16_inputs.csv",rows)

    def partial(self, run):
        folder = INCOMING/run
        cfg = self.config[run]
        smoke = read_json(folder/"smoke_summary.json")
        check(smoke["complete"] is False and smoke["scope"]=="smoke", (run,"smoke scope"))
        pilot_path = SOURCE/"Task15/run_pilot20_v3.py"
        node = next(n for n in ast.parse(pilot_path.read_text()).body if isinstance(n,ast.Assign)
                    and any(isinstance(t,ast.Name) and t.id=="QUERY_LINE" for t in n.targets))
        scope = dict(re=re)
        exec(compile(ast.Module(body=[node],type_ignores=[]),str(pilot_path),"exec"),scope)
        parse_bridge = load_function(TASK16/"run_test1273_v1_remaining.py","parse_bridge",
                                     dict(pilot=SimpleNamespace(QUERY_LINE=scope["QUERY_LINE"])))
        for arm in cfg["groups"]:
            for key in sorted(record_ids(folder/arm)):
                src = read_json(INCOMING/OLD/"records"/(key+".json"))
                ret, prev = src["retrieval"],src["answers"]
                lists = get_lists(ret)
                docs = ret["documents"]
                cached = dict(original=prev["original"],v1=prev["structured_rrf"],
                              no_target=read_json(INCOMING/NIGHT/"no_target"/(key+".json"))["answer"])
                record = read_json(folder/arm/(key+".json"))
                check(record["id"]==key and record["group"]==arm
                      and record["gold"]==self.gold["test1273"][key]["answer"], (run,key,arm))
                if run==SINGLE:
                    route = cfg["single_routes"][arm]
                    check(record["fallback"]==(route not in lists),(run,arm,key,"single fallback"))
                    ids = lists.get(route,lists["original"])
                    for name in ("no_bridge","no_original"):
                        cached[name]=read_json(INCOMING/NIGHT/name/(key+".json"))["answer"]
                    if arm=="target_only" and (folder/"bridge_only"/(key+".json")).exists():
                        cached["bridge_only"]=read_json(folder/"bridge_only"/(key+".json"))["answer"]
                elif arm=="round_robin":
                    ids = list(dict.fromkeys(d for row in zip(*(lists[q] for q in ROUTES)) for d in row))[:32] if "bridge" in lists else lists["original"]
                    if (folder/"no_target_full"/(key+".json")).exists():
                        cached["no_target_full"]=read_json(folder/"no_target_full"/(key+".json"))["answer"]
                else:
                    info = record["query"]
                    check(info["bridge"]==parse_bridge(info["raw"],ret["question"])
                          and info["fallback"]==(info["bridge"] is None)
                          and len(info["ids"])==len(set(info["ids"]))==len(info["scores"])==(0 if info["fallback"] else 32),
                          (run,key,"bridge trace"))
                    check(set(info["documents"])==set(info["ids"]) and all(
                        d not in docs or docs[d]==v for d,v in info["documents"].items()),(run,key,"bridge documents"))
                    docs = {**docs,**info["documents"]}
                    ids = self.ranking.fuse([lists["original"],info["ids"]])[:32] if info["bridge"] else lists["original"]
                origin = next((g for g,a in cached.items() if a["evidence_ids"]==ids),"generated")
                check(origin==record["origin"] and (origin=="generated" or cached[origin]==record["answer"]),
                      (run,key,arm,"cache reuse"))
                self.add(run,key,arm,record["answer"],ids,docs,origin)
            table = self.predictions[run,arm]
            self.check_summary(smoke["groups"][arm],{k:table[k] for k in cfg["smoke_ids"]})
            baseline = self.predictions[OLD,"structured_rrf"]
            self.pair(run,arm,baseline,"v1",scope="smoke_only" if set(table)==set(cfg["smoke_ids"]) else "partial")
            if arm=="no_target_full":
                self.pair(run,arm,self.predictions[NIGHT,"no_target"],"no_target",scope="partial")

    def write_results(self):
        rows, detail = [], []
        for (run,arm), table in self.predictions.items():
            rows.extend(table.values())
            cfg = self.config[run]
            expected, seen = set(cfg["ids"]),set(table)
            missing = sorted(expected-seen)
            status = "complete" if not missing else "smoke_only" if seen==set(cfg["smoke_ids"]) else "partial"
            detail.append(dict(run=run,split=SPLITS[run],method=ALIASES.get(arm,arm),status=status,
                               expected=len(expected),verified=len(table),missing=len(missing),
                               extra_ids=" ".join(sorted(seen-expected)),missing_ids=" ".join(missing),
                               correct=sum(r["correct"] for r in table.values()),
                               strict_correct=sum(r["strict_correct"] for r in table.values()),
                               parse_failed=sum(r["parse_failed"] for r in table.values()),
                               capped=sum(r["generation_capped"] for r in table.values()),
                               truncated=sum(r["context_truncated"] for r in table.values())))
        inventory = []
        for run in SPLITS:
            for path in sorted((INCOMING/run).rglob("*.json")):
                data = path.read_bytes()
                origin = Path.home()/"Downloads"/path.relative_to(INCOMING)
                same = sha(origin.read_bytes())==sha(data) if origin.is_file() else ""
                check(same != False, (str(path),"downloaded source changed"))
                inventory.append(dict(path=path.relative_to(INCOMING).as_posix(),bytes=len(data),
                                      sha256=sha(data),download_copy_matches=same))
        write_csv("p1_downloads_inventory.csv",inventory)
        write_csv("p2_downloaded_predictions.csv",rows)
        write_csv("p2_downloaded_coverage.csv",detail)
        write_csv("p2_downloaded_pairs.csv",self.pairs)
        print(f"{len(rows)} raw records scored, {len(inventory)} JSON files inventoried")


def main():
    verify=Verification()
    for run, job in [(OLD,verify.official),(NIGHT,verify.night),(DEV,verify.dev),(VALID,verify.valid),
                     (REMAIN,lambda:verify.partial(REMAIN)),(SINGLE,lambda:verify.partial(SINGLE))]:
        print("Verifying",run,flush=True)
        job()
    verify.write_results()


if __name__=="__main__":
    main()
