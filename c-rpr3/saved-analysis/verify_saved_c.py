#!/usr/bin/env python3
"""Recompute saved C measurements and published factual constraints only.

This new verifier does not run the search engine or the original question
compiler. It does not reconstruct the complete original custom oracle.
Packet MACs belong to a synthetic benchmark fixture; no signing key is needed
or included. MAC cryptography and native machine identity are not proved here.
"""
import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics

CLOCKS = ("search_ns", "admission_ns", "rpr_completion_ns", "fetch_ns")


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    return checksum(path.read_bytes())


def objects(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def quantiles(numbers):
    ordered = sorted(numbers)
    n = len(ordered)
    return {"n": n, "median_ns": statistics.median(ordered) if n else None,
            "p95_ns": ordered[math.ceil(n * .95) - 1] if n else None,
            "p99_ns": ordered[math.ceil(n * .99) - 1] if n else None,
            "minimum_ns": ordered[0] if n else None, "maximum_ns": ordered[-1] if n else None}


def read_facts(folder):
    manifest = json.loads((folder / "input-manifest.json").read_text())
    for name, pin in manifest["files"].items():
        path = (folder / name).resolve()
        if folder.resolve() not in path.parents or not path.is_file() or path.stat().st_size != pin["bytes"] or file_hash(path) != pin["sha256"]:
            raise ValueError("Published factual input changed: " + name)
    source_rows = objects(folder / "source-facts.jsonl")
    case_rows = objects(folder / "case-facts.jsonl")
    sources = {r["id"]: r for r in source_rows}
    cases = {r["case_id"]: r for r in case_rows}
    if len(sources) != len(source_rows) or len(cases) != len(case_rows):
        raise ValueError("Duplicate source or case identity")
    if len(sources) != manifest["source_records"] or len(cases) != manifest["original_case_count"]:
        raise ValueError("Published source/case count changed")
    all_order = objects(folder / "case-orders.jsonl")
    expected, orders = [], {}
    for p in range(6):
        phase = "warmup" if p == 0 else "measured"
        rows = [r for r in all_order if r["pass"] == p]
        if len(rows) != len(cases) or {r["case_id"] for r in rows} != set(cases) or [r["case_position"] for r in rows] != list(range(len(cases))):
            raise ValueError("Incomplete or duplicate all-case order")
        requests = [r for r in rows if r["disposition"] == "engine_request"]
        if len(requests) != manifest["requests_per_pass"] or [r["engine_position"] for r in requests] != list(range(len(requests))):
            raise ValueError("Compiled request count/order changed")
        for r in rows:
            if r["phase"] != phase or r["disposition"] != cases[r["case_id"]]["disposition"]:
                raise ValueError("Case disposition changed")
        orders[p] = rows
        expected += [(phase, p, r["engine_position"], r["case_id"]) for r in requests]
    if len(all_order) != len(cases) * 6 or manifest["measured_passes"] != 5 or manifest["warmup_passes"] != 1:
        raise ValueError("Exactly one warm-up and five measured passes required")
    return {"manifest": manifest, "sources": sources, "cases": cases, "orders": orders,
            "expected": expected, "manifest_sha256": file_hash(folder / "input-manifest.json")}


def attempt_id(row):
    return (row["phase"], int(row["pass"]), int(row["position"]), row["qid"])


def packet_identity(packet, qid, sources, payloads):
    if packet["query_id"] != qid:
        raise ValueError("Packet query identity mismatch")
    result = {k: v for k, v in packet.items() if k != "run_id"}
    result["citations"] = []
    for cite in packet["citations"]:
        source = sources[cite["id"]]
        text = cite["text"].encode("utf-8")
        if (checksum(text) != source["content_sha256"] or cite["content_sha256"] != source["content_sha256"]
                or cite["source"] != source["source_ref"] or str(cite["version"]) != source["version"]
                or cite["start_byte"] != 0 or cite["end_byte"] != len(text) or len(text) != source["text_utf8_bytes"]):
            raise ValueError("Citation source/hash/span mismatch: " + cite["id"])
        payloads[source["content_sha256"]] = text
        value = {k: v for k, v in cite.items() if k != "text"}
        value["text_sha256"] = checksum(text)
        result["citations"].append(value)
    return result


def from_reference(transcript, qid, sources, payloads):
    raw, packet = [], None
    for line in transcript.splitlines():
        if line.startswith("EVIDENCE "):
            marker, doc_id, tick = line.split()
            source = sources[doc_id]
            raw.append([doc_id, int(tick), source["slot"], source["source_ref"], source["version"], source["content_sha256"]])
        elif line.startswith("PACKET "):
            if packet is not None:
                raise ValueError("Duplicate original packet")
            packet = json.loads(line[7:])["packet"]
        elif line.strip():
            raise ValueError("Unexpected reference-output line")
    if packet is None:
        raise ValueError("Missing original packet")
    if raw != sorted(raw, key=lambda a: (a[1], a[2])):
        raise ValueError("Original tick/slot ordering mismatch")
    return {"raw": raw, "packet": packet_identity(packet, qid, sources, payloads)}


def row_identity(row, sources, payloads):
    raw = []
    for a in row["arrivals"]:
        source = sources[a["id"]]
        if (a["slot"] != source["slot"] or a["source"] != source["source_ref"]
                or str(a["version"]) != source["version"] or a["content_sha256"] != source["content_sha256"]):
            raise ValueError("Raw source identity mismatch")
        raw.append([a["id"], int(a["arrival_tick"]), a["slot"], a["source"], str(a["version"]), a["content_sha256"]])
    if raw != sorted(raw, key=lambda a: (a[1], a[2])) or len({a[0] for a in raw}) != len(raw):
        raise ValueError("Raw arrival order or uniqueness mismatch")
    if row["raw_arrival_count"] != len(raw) or row["pending_candidates"] != 0:
        raise ValueError("Unfinished/count-mismatched search")
    packet = packet_identity(row["signed_packet"]["packet"], row["qid"], sources, payloads)
    if row["decision"] != packet["status"] or not {c["id"] for c in packet["citations"]}.issubset({a[0] for a in raw}):
        raise ValueError("Accepted packet decision/source mismatch")
    return {"raw": raw, "packet": packet}


def case_score(case, row, sources, evidence_valid):
    base = {"case_id": case["case_id"], "case_label": case["case_label"], "factual_constraints_pass": False}
    if case["disposition"] == "presearch_clarification":
        return {**base, "outcome": "presearch_clarification", "engine_clock": None}
    if row is None:
        return {**base, "outcome": "missing_attempt"}
    if row.get("status") != "complete" or row.get("rc") != 0:
        return {**base, "outcome": "execution_failure"}
    if not evidence_valid:
        return {**base, "outcome": "invalid_saved_evidence"}
    packet = row["signed_packet"]["packet"]
    cited = [sources[c["id"]]["base_id"] for c in packet["citations"]]
    claims = sorted([[p, v, sources[doc_id]["base_id"]] for p, v, doc_id in packet["claims"]])
    required = case["required_base_rows"]
    checks = {"required_rows": set(cited) == set(required),
              "no_duplicate_base_rows": len(cited) == len(set(cited)),
              "excluded_rows_absent": not set(cited).intersection(case["excluded_base_rows"]),
              "claim_identities": claims == case["expected_claim_identities"],
              "status": packet["status"] == case["expected_status"],
              "missing_parameters": sorted(packet["missing"]) == case["expected_missing_parameter_tokens"],
              "claims_have_citations": {c[2] for c in packet["claims"]}.issubset({c["id"] for c in packet["citations"]})}
    good = all(checks.values())
    return {**base, "factual_constraints_pass": good, "outcome": "factual_match" if good else "factual_mismatch",
            "checks": checks, "required_base_rows": required, "cited_base_rows": cited}


def inspect_run(directory, facts):
    sources, cases, expected = facts["sources"], facts["cases"], facts["expected"]
    results = objects(directory / "results.jsonl")
    with (directory / "timings.csv").open(newline="") as f:
        timings = list(csv.DictReader(f))
    events = objects(directory / "attempt-events.jsonl")
    proof = objects(directory / "original-equivalence.jsonl")
    originals = objects(directory / "original-results.jsonl")
    runtime = json.loads((directory / "runtime.json").read_text())
    run = json.loads((directory / "run.json").read_text())
    errors, differences, payloads, reference = [], [], {}, {}
    expected_qids = [r["case_id"] for r in facts["orders"][0] if r["disposition"] == "engine_request"]
    if [r["qid"] for r in proof] != expected_qids or [r["qid"] for r in originals] != expected_qids:
        errors.append("Original output count/order differs")
    assertions = {r["qid"]: r for r in proof}
    for original in originals:
        qid = original["qid"]
        try:
            assertion = assertions[qid]
            old, prepared = original["original_output"], original["prepared_output"]
            if (old != prepared or original["original_rc"] != 0 or original["prepared_rc"] != 0
                    or assertion["byte_identical"] is not True or assertion["original_rc"] != 0 or assertion["prepared_rc"] != 0
                    or checksum(old.encode()) != assertion["original_sha256"] or checksum(prepared.encode()) != assertion["prepared_sha256"]):
                raise ValueError("Original/prepared byte/hash/return-code mismatch")
            identity = from_reference(old, qid, sources, payloads)
            if len(identity["raw"]) != assertion["arrivals"]:
                raise ValueError("Original arrival count mismatch")
            reference[qid] = identity
        except (ValueError, KeyError, TypeError) as exc:
            errors.append("Original " + qid + ": " + str(exc))
    if [attempt_id(r) for r in results] != expected or [attempt_id(r) for r in timings] != expected:
        errors.append("Result/timing count or order differs")
    expected_events = [(name, k) for k in expected for name in ("START", "DONE")]
    if [(r["event"], attempt_id(r)) for r in events] != expected_events:
        errors.append("START/DONE accounting differs")
    counts = Counter(attempt_id(r) for r in results)
    by_key = {attempt_id(r): r for r in results if counts[attempt_id(r)] == 1}
    identities, valid = {}, {}
    for row in results:
        k, qid = attempt_id(row), row["qid"]
        try:
            if row["status"] != "complete" or row["rc"] != 0:
                raise ValueError("Engine execution failed")
            identity = row_identity(row, sources, payloads)
            identities[k] = identity
            valid[k] = True
            if identity != reference.get(qid):
                differences.append({"kind": "original_repeat_mismatch", "attempt": k,
                                    "raw_arrivals_equal": identity["raw"] == reference.get(qid, {}).get("raw"),
                                    "accepted_packet_equal": identity["packet"] == reference.get(qid, {}).get("packet")})
        except (ValueError, KeyError, TypeError) as exc:
            valid[k] = False
            errors.append("Attempt " + str(k) + ": " + str(exc))
    fetch_unverifiable = []
    for row in results:
        if not valid.get(attempt_id(row)):
            continue
        try:
            body = b"".join(payloads[a["content_sha256"]] for a in row["arrivals"])
            if len(body) != row["fetch_bytes"] or checksum(body) != row["fetch_sha256"]:
                errors.append("Fetch bytes/hash differs: " + str(attempt_id(row)))
        except KeyError:
            fetch_unverifiable.append(list(attempt_id(row)))
    for clock in timings:
        k = attempt_id(clock)
        row = by_key.get(k)
        if row is None:
            continue
        try:
            if clock["status"] != row["status"] or any(int(clock[c]) != row[c] or int(clock[c]) < 0 for c in CLOCKS):
                raise ValueError("Clock/status differs between CSV and JSON")
            if int(clock["search_ns"]) + int(clock["admission_ns"]) != int(clock["rpr_completion_ns"]):
                raise ValueError("Completion clock partition differs")
            if (int(clock["n_arrivals"]) != len(row["arrivals"]) or int(clock["n_arrivals"]) != int(clock["n_admitted"]) + int(clock["n_rejected"]) + int(clock["n_duplicates"])
                    or int(clock["fetch_bytes"]) != row["fetch_bytes"] or int(clock["compiled_cache_hits"]) != 0
                    or int(clock["n_candidates"]) != row["candidates_processed"]
                    or int(clock["logical_complete_tick"]) != row["logical_completion_tick"]):
                raise ValueError("Count/cache metadata differs")
            packet = row["signed_packet"]["packet"]
            if int(clock["n_admitted"]) < len(packet["citations"]) or int(clock["n_rejected"]) != len(packet["rejected"]) or int(clock["n_duplicates"]) != packet["duplicates"]:
                raise ValueError("Admission/citation counts differ")
        except (ValueError, KeyError, TypeError) as exc:
            errors.append("Timing " + str(k) + ": " + str(exc))
    for event in events:
        result = by_key.get(attempt_id(event))
        if event["rc"] != (0 if event["event"] == "START" else result.get("rc") if result else None):
            errors.append("Event return code differs")
    execution_failures = sum(r["status"] != "complete" or r["rc"] != 0 for r in results)
    if (runtime.get("clock") != "CLOCK_MONOTONIC_RAW" or runtime.get("native_timing_enabled") is not True
            or runtime.get("compiled_answer_cache_enabled") is not False or runtime.get("compiled_cache_hits") != 0
            or run.get("query_count") != facts["manifest"]["requests_per_pass"] or run.get("measured_passes") != 5
            or run.get("failures") != execution_failures):
        errors.append("Run/runtime count or clock/cache receipt differs")
    scores, quality = [], []
    for p in range(1, 6):
        current = []
        for order in facts["orders"][p]:
            k = ("measured", p, order["engine_position"], order["case_id"])
            score = case_score(cases[order["case_id"]], by_key.get(k), sources, valid.get(k, False))
            score["pass"] = p
            current.append(score)
        outcomes = Counter(r["outcome"] for r in current)
        quality.append({"pass": p, "all_cases": len(cases), "compiled_cases": facts["manifest"]["requests_per_pass"],
                        "factual_matches": outcomes["factual_match"], "factual_mismatches": outcomes["factual_mismatch"],
                        "clarifications": outcomes["presearch_clarification"], "execution_failures": outcomes["execution_failure"],
                        "missing_attempts": outcomes["missing_attempt"], "invalid_evidence": outcomes["invalid_saved_evidence"],
                        "factual_matches_per_all_cases": outcomes["factual_match"] / len(cases),
                        "factual_matches_per_compiled_cases": outcomes["factual_match"] / facts["manifest"]["requests_per_pass"]})
        scores += current
    measured = [r for r in timings if r["phase"] == "measured"]
    completed = [r for r in measured if by_key.get(attempt_id(r), {}).get("status") == "complete"
                 and by_key.get(attempt_id(r), {}).get("rc") == 0]
    latency = {"expected_measured_attempts": facts["manifest"]["requests_per_pass"] * 5,
               "recorded_measured_attempts": len(measured), "execution_failures": execution_failures,
               "raw_attempts_discarded": 0, "pooled": {}, "passes": [], "stability": {}}
    latency["pooled"] = {c: quantiles([int(r[c]) for r in completed]) for c in CLOCKS}
    latency["all_recorded_attempts_including_failures"] = {c: quantiles([int(r[c]) for r in measured]) for c in CLOCKS}
    for p in range(1, 6):
        latency["passes"].append({"pass": p, **{c: quantiles([int(r[c]) for r in completed if int(r["pass"]) == p]) for c in CLOCKS}})
    for c in CLOCKS:
        tails = [r[c]["p95_ns"] for r in latency["passes"]]
        ratio = max(tails) / min(tails) if all(x is not None and x > 0 for x in tails) else None
        latency["stability"][c] = {"pass_p95_ns": tails, "max_min_ratio": ratio,
                                  "spread_percent": (ratio - 1) * 100 if ratio is not None else None,
                                  "stable_within_ten_percent": ratio is not None and ratio <= 1.10}
    if fetch_unverifiable:
        errors.append("Some raw fetch payloads cannot be independently reconstructed from published citation text")
    report = {"status": "PASS" if not errors and not differences else "FAIL", "errors": errors,
              "reference_queries": len(reference), "expected_reference_queries": len(expected_qids),
              "result_rows": len(results), "timing_rows": len(timings), "event_rows": len(events),
              "repeat_differences": len(differences), "execution_failures": execution_failures,
              "fetch_unverifiable_attempts": fetch_unverifiable, "latency": latency, "factual_case_summary": quality,
              "factual_wrong_answer_unique_cases": sorted({r["case_id"] for r in scores if r["outcome"] == "factual_mismatch"}),
              "runtime_architecture_label": runtime.get("architecture"), "native_machine_identity_proven_here": False,
              "raw_files_sha256": {name: file_hash(directory / name) for name in ("results.jsonl", "timings.csv", "attempt-events.jsonl",
                 "original-results.jsonl", "original-equivalence.jsonl", "runtime.json", "run.json")}}
    return report, identities, scores, differences


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--facts", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--compare-to", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    try:
        facts = read_facts(args.facts)
        report, identity, scores, diffs = inspect_run(args.run, facts)
        summary = {"scope": "Published factual constraints and saved measurements only; not a rerun of the engine, original natural-language compiler or complete private oracle",
                   "input_manifest_sha256": facts["manifest_sha256"], "primary": report}
        comparison = "NOT_RUN"
        if args.compare_to:
            other, other_id, other_scores, other_diffs = inspect_run(args.compare_to, facts)
            summary["other"] = other
            mismatch = [list(k) for k in facts["expected"] if identity.get(k) != other_id.get(k) or k not in identity or k not in other_id]
            comparison = "PASS" if report["status"] == other["status"] == "PASS" and not mismatch else "FAIL"
            summary["comparison"] = {"status": comparison, "compared_attempts_including_warmup": len(facts["expected"]),
                                      "mismatches_or_missing": len(mismatch), "attempts": mismatch,
                                      "same_directory": args.run.resolve() == args.compare_to.resolve(),
                                      "architecture_comparison_proven": False}
            diffs += [{"kind": "configuration_output_difference", "attempt": k} for k in mismatch]
            diffs += other_diffs
        write(args.out / "summary.json", summary)
        (args.out / "case-scores.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in scores))
        (args.out / "differences.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in diffs))
        result = {"status": "PASS" if report["status"] == "PASS" and comparison in ("PASS", "NOT_RUN") else "FAIL",
                  "meaning_of_pass": "Published evidence and factual-summary recomputation agree; not a claim that every answer is correct",
                  "factual_wrong_answer_unique_cases": report["factual_wrong_answer_unique_cases"],
                  "factual_wrong_answer_unique_case_count": len(report["factual_wrong_answer_unique_cases"]),
                  "clarification_cases": facts["manifest"]["clarifications_per_pass"],
                  "comparison_status": comparison, "cross_architecture_complete": False,
                  "input_manifest_sha256": facts["manifest_sha256"], "verifier_sha256": file_hash(Path(__file__)),
                  "engine_or_original_compiler_executed": False, "original_full_oracle_replayed": False,
                  "packet_macs": "Retained synthetic benchmark fixture authentication; no service credential or signing key supplied; MAC cryptography not verified by this program"}
    except Exception as exc:
        result = {"status": "FAIL", "error": str(exc), "cross_architecture_complete": False,
                  "engine_or_original_compiler_executed": False, "original_full_oracle_replayed": False}
    write(args.out / "verification.json", result)
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
