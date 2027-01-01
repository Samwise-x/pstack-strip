#!/usr/bin/env python3
"""Independent, repeatable checks for the Pass 01 artifacts.

The checker reads the checked-in inventory and snapshot, and can optionally
reconcile against the pinned GitHub tree.  It never executes P-Stack code.
Use --record to append timestamped command output to EVIDENCE.jsonl.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import urllib.request
from pathlib import Path

PASS_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = PASS_DIR.parents[2]
INVENTORY_PATH = REPO_ROOT / "UPSTREAM_INVENTORY.json"
VENDOR_PATH = REPO_ROOT / "UPSTREAM_VENDOR_MANIFEST.json"
SNAPSHOT_ROOT = REPO_ROOT / "upstream" / "source"
UPSTREAM_REPO = "cursor/plugins"
UPSTREAM_SHA = "6806285baa693aa11896f68bdb1b9d12d54ff779"
PSTACK_TREE_SHA = "defc4895e1ba72b7192d051a9560ee9d0c6ad363"


def blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def stable_id(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()[:24]


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_evidence(path: Path) -> list[dict]:
    records = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except Exception as exc:
            raise ValueError(f"EVIDENCE.jsonl line {number}: {exc}") from exc
        if not isinstance(record, dict) or not record.get("id"):
            raise ValueError(f"EVIDENCE.jsonl line {number}: missing object/id")
        records.append(record)
    return records


def github_tree() -> dict:
    url = f"https://api.github.com/repos/{UPSTREAM_REPO}/git/trees/{UPSTREAM_SHA}?recursive=1"
    request = urllib.request.Request(url, headers={"User-Agent": "pstack-pass01-validator/1.0", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=60) as response:
        data = json.load(response)
    if data.get("truncated"):
        raise RuntimeError("pinned recursive Git tree was truncated")
    return data


def expected_records() -> tuple[dict, dict, dict, dict]:
    inventory = load_json(INVENTORY_PATH)
    vendor = load_json(VENDOR_PATH)
    canonical = {record["path"]: record for record in inventory["files"]}
    candidates = {record["path"]: record for record in inventory["related_candidates"]}
    additional = {record["path"]: record for record in vendor.get("additional_files", [])}
    if len(canonical) != len(inventory["files"]):
        raise ValueError("duplicate canonical paths in UPSTREAM_INVENTORY.json")
    if len(candidates) != len(inventory["related_candidates"]):
        raise ValueError("duplicate candidate paths in UPSTREAM_INVENTORY.json")
    if set(canonical) & set(candidates) or set(canonical) & set(additional) or set(candidates) & set(additional):
        raise ValueError("inventory scopes overlap")
    return inventory, canonical, candidates, additional


def snapshot_audit(canonical: dict, candidates: dict, additional: dict) -> dict:
    expected = {**canonical, **candidates, **additional}
    actual_paths = set()
    mismatches = []
    for root, dirs, names in os.walk(SNAPSHOT_ROOT):
        dirs.sort()
        for name in sorted(names):
            full = Path(root) / name
            actual_paths.add(full.relative_to(SNAPSHOT_ROOT).as_posix())
    missing = sorted(set(expected) - actual_paths)
    extra = sorted(actual_paths - set(expected))
    for path in sorted(set(expected) & actual_paths):
        record = expected[path]
        full = SNAPSHOT_ROOT / path
        data = full.read_bytes()
        actual_mode = "100755" if full.stat().st_mode & 0o111 else "100644"
        actual = {"mode": actual_mode, "size": len(data), "git_blob_sha1": blob_sha(data)}
        wanted = {key: record[key] for key in ("mode", "size", "git_blob_sha1")}
        if actual != wanted:
            mismatches.append({"path": path, "expected": wanted, "actual": actual})
    return {
        "expected_count": len(expected), "actual_count": len(actual_paths),
        "missing": missing, "extra": extra, "mismatched": mismatches,
        "duplicates": [],
    }


def api_audit(canonical: dict, candidates: dict, additional: dict, followed: dict) -> dict:
    tree = github_tree()
    blobs = {entry["path"]: entry for entry in tree["tree"] if entry.get("type") == "blob"}
    expected = {**canonical, **candidates, **additional, **followed}
    missing = sorted(set(expected) - set(blobs))
    mismatches = []
    for path in sorted(set(expected) & set(blobs)):
        record, entry = expected[path], blobs[path]
        actual = {"mode": entry.get("mode"), "size": entry.get("size"), "git_blob_sha1": entry.get("sha")}
        wanted = {key: record[key] for key in ("mode", "size", "git_blob_sha1")}
        if actual != wanted:
            mismatches.append({"path": path, "expected": wanted, "actual": actual})
    api_canonical = {path for path in blobs if path.startswith("pstack/")}
    pstack_entries = [entry for entry in tree["tree"] if entry.get("path") == "pstack" and entry.get("type") == "tree"]
    actual_pstack_tree = pstack_entries[0].get("sha") if len(pstack_entries) == 1 else None
    return {
        "tree_entry_count": len(tree["tree"]), "tree_truncated": bool(tree.get("truncated")),
        "pstack_tree_actual": actual_pstack_tree, "pstack_tree_match": actual_pstack_tree == PSTACK_TREE_SHA,
        "expected_count": len(expected), "missing": missing,
        "extra_out_of_scope_count": len(set(blobs) - set(expected)),
        "extra_out_of_scope_sample": sorted(set(blobs) - set(expected))[:20],
        "mismatched": mismatches,
        "canonical_missing": sorted(set(canonical) - api_canonical),
        "canonical_extra": sorted(api_canonical - set(canonical)),
        "pstack_tree": PSTACK_TREE_SHA,
    }


def check_inventory(manifest: dict, inventory: dict, canonical: dict, candidates: dict, additional: dict, snapshot: dict, api: dict | None) -> dict:
    failures = []
    if inventory.get("commit") != UPSTREAM_SHA or manifest.get("upstream", {}).get("commit") != UPSTREAM_SHA:
        failures.append("upstream commit pin mismatch")
    if inventory.get("upstream_pstack_tree") != PSTACK_TREE_SHA or manifest.get("upstream", {}).get("pstack_tree") != PSTACK_TREE_SHA:
        failures.append("pstack tree pin mismatch")
    research = manifest.get("research", {})
    if research.get("direct_requested_baseline_commit") != "f3f15b98040c602e778f39db0d3c5a9a8857e114":
        failures.append("direct research baseline pin mismatch")
    if research.get("prompt_file_baseline_commit") != "2c0f569f0ca6ccea09c038faf6a7cb09dbcc49cb":
        failures.append("prompt-file research baseline discrepancy was not preserved")
    files = manifest.get("files", {})
    if set(files) != set(canonical):
        failures.append("manifest keys differ from canonical inventory")
    if len(files) != 643 or manifest.get("canonical_count") != 643:
        failures.append("canonical manifest count is not 643")
    for path, record in canonical.items():
        actual = files.get(path, {})
        for key in ("path", "mode", "size", "git_blob_sha1"):
            if actual.get(key) != record[key]:
                failures.append(f"manifest {path}: {key} mismatch")
    if manifest.get("total_bytes") != sum(record["size"] for record in canonical.values()):
        failures.append("manifest total_bytes mismatch")
    reconciliation = manifest.get("reconciliation", {})
    for section in ("canonical", "adjacent_candidates", "snapshot"):
        value = reconciliation.get(section, {})
        for key in ("missing", "extra", "duplicates", "mismatched"):
            if value.get(key):
                failures.append(f"manifest reconciliation {section}.{key} is nonempty")
    if snapshot["missing"] or snapshot["extra"] or snapshot["mismatched"] or snapshot["duplicates"]:
        failures.append("snapshot reconciliation failed")
    if api is not None:
        for key in ("missing", "mismatched", "canonical_missing", "canonical_extra"):
            if api[key]:
                failures.append(f"API reconciliation {key} is nonempty")
        if api["tree_truncated"]:
            failures.append("API tree was truncated")
        if not api.get("pstack_tree_match"):
            failures.append("API pstack tree SHA does not match the pin")
    return {"status": "pass" if not failures else "fail", "failures": failures, "snapshot": snapshot, "api": api}


def check_ledger(ledger: dict, graph: dict, evidence_ids: set[str], canonical: dict, candidates: dict, additional: dict) -> dict:
    failures = []
    nodes = graph.get("nodes", {})
    edges = graph.get("edges", [])
    edge_by_id = {edge.get("id"): edge for edge in edges}
    canonical_ledger = ledger.get("canonical_files", {})
    candidate_ledger = ledger.get("adjacent_candidates", {})
    if set(canonical_ledger) != set(canonical):
        failures.append("canonical ledger keys differ from inventory")
    if set(candidate_ledger) != set(candidates):
        failures.append("candidate ledger keys differ from inventory")
    for path, entry in canonical_ledger.items():
        if entry.get("inspection_result") not in {"inspected", "inspected_binary", "unreadable"}:
            failures.append(f"canonical ledger {path}: invalid inspection result")
        if not isinstance(entry.get("readable"), bool):
            failures.append(f"canonical ledger {path}: readable is not boolean")
        if entry.get("node_id") not in nodes:
            failures.append(f"canonical ledger {path}: missing node")
        if any(eid not in evidence_ids for eid in entry.get("evidence_ids", [])):
            failures.append(f"canonical ledger {path}: unresolved evidence ID")
        outgoing = entry.get("outgoing_edge_ids", [])
        if len(outgoing) != len(set(outgoing)) or any(eid not in edge_by_id for eid in outgoing):
            failures.append(f"canonical ledger {path}: invalid outgoing edge IDs")
        if any(edge_by_id[eid]["source"] != entry.get("node_id") for eid in outgoing if eid in edge_by_id):
            failures.append(f"canonical ledger {path}: outgoing edge source mismatch")
        if entry.get("edge_count") != len(outgoing):
            failures.append(f"canonical ledger {path}: edge_count mismatch")
        if not outgoing and not entry.get("zero_edge_basis"):
            failures.append(f"canonical ledger {path}: zero-edge basis missing")
    for path, entry in candidate_ledger.items():
        if entry.get("disposition") not in {"confirmed", "excluded", "unresolved"}:
            failures.append(f"candidate ledger {path}: invalid disposition")
        if not entry.get("basis"):
            failures.append(f"candidate ledger {path}: basis missing")
        if entry.get("node_id") not in nodes:
            failures.append(f"candidate ledger {path}: missing node")
        if any(eid not in evidence_ids for eid in entry.get("evidence_ids", [])):
            failures.append(f"candidate ledger {path}: unresolved evidence ID")
    dispositions = {}
    for entry in candidate_ledger.values():
        dispositions[entry.get("disposition")] = dispositions.get(entry.get("disposition"), 0) + 1
    if ledger.get("adjacent_disposition_counts") != dispositions:
        failures.append("candidate disposition counts mismatch")
    additional_targets = ledger.get("additional_targets", [])
    target_ids = [entry.get("target_id") for entry in additional_targets]
    if len(target_ids) != len(set(target_ids)):
        failures.append("additional target IDs are not unique")
    if ledger.get("additional_target_count") != len(additional_targets):
        failures.append("additional target count mismatch")
    for entry in additional_targets:
        if entry.get("target_id") not in nodes:
            failures.append(f"additional target {entry.get('target_id')}: missing node")
        if not entry.get("basis") or any(eid not in evidence_ids for eid in entry.get("evidence_ids", [])):
            failures.append(f"additional target {entry.get('target_id')}: basis/evidence missing")
    # Every additional vendored/upstream file node must be tracked separately.
    expected_additional_files = {
        node_id for node_id, node in nodes.items()
        if node.get("node_type") == "file" and node.get("scope") in {"additional_vendored", "additional_upstream"}
    }
    if not expected_additional_files.issubset(set(target_ids)):
        failures.append("additional file nodes missing from additional_targets")
    unresolved = ledger.get("unresolved_or_computed_targets", [])
    if ledger.get("unresolved_or_computed_target_count") != len(unresolved):
        failures.append("unresolved/computed target count mismatch")
    for entry in unresolved:
        node = nodes.get(entry.get("target_id"), {})
        if node.get("node_type") == "computed":
            if not node.get("expression") or not node.get("origin_path") or not node.get("origin_line") or not node.get("remaining_unresolved"):
                failures.append(f"computed target {entry.get('target_id')}: incomplete boundary")
        if not entry.get("basis") or any(eid not in evidence_ids for eid in entry.get("evidence_ids", [])):
            failures.append(f"unresolved target {entry.get('target_id')}: basis/evidence missing")
    inspected = sum(1 for entry in canonical_ledger.values() if entry.get("readable"))
    if ledger.get("inspected_count") != inspected:
        failures.append("ledger inspected_count mismatch")
    if ledger.get("unreadable_count") != sum(1 for entry in canonical_ledger.values() if entry.get("inspection_result") == "unreadable"):
        failures.append("ledger unreadable_count mismatch")
    if ledger.get("binary_count") != sum(1 for entry in canonical_ledger.values() if entry.get("content_type") == "binary"):
        failures.append("ledger binary_count mismatch")
    if ledger.get("zero_edge_count") != sum(1 for entry in canonical_ledger.values() if entry.get("edge_count") == 0):
        failures.append("ledger zero_edge_count mismatch")
    return {"status": "pass" if not failures else "fail", "failures": failures, "canonical_inspected": inspected, "candidate_dispositions": dispositions}


def check_graph(graph: dict, evidence: list[dict], canonical: dict, candidates: dict, additional: dict) -> dict:
    failures = []
    nodes = graph.get("nodes", {})
    edges = graph.get("edges", [])
    evidence_by_id = {record["id"]: record for record in evidence}
    if len(evidence_by_id) != len(evidence):
        failures.append("evidence IDs are not unique")
    for node_id, node in nodes.items():
        if node.get("id") != node_id:
            failures.append(f"node key/id mismatch: {node_id}")
        if not node_id or not isinstance(node.get("node_type"), str):
            failures.append(f"node {node_id}: invalid type")
    for path in canonical:
        if "file:" + path not in nodes:
            failures.append(f"canonical file node missing: {path}")
    for path in candidates:
        if "file:" + path not in nodes:
            failures.append(f"candidate file node missing: {path}")
    relations = graph.get("relation_vocabulary", {})
    resolutions = graph.get("resolution_vocabulary", {})
    edge_ids = set()
    for edge in edges:
        edge_id = edge.get("id")
        if not edge_id or edge_id in edge_ids:
            failures.append(f"duplicate/missing edge ID: {edge_id}")
        edge_ids.add(edge_id)
        for key in ("source", "relation", "target", "resolution", "evidence_ids"):
            if key not in edge:
                failures.append(f"edge {edge_id}: missing {key}")
        if edge.get("source") not in nodes or edge.get("target") not in nodes:
            failures.append(f"edge {edge_id}: invalid endpoint")
        if edge.get("relation") not in relations:
            failures.append(f"edge {edge_id}: relation not documented")
        if edge.get("resolution") not in resolutions:
            failures.append(f"edge {edge_id}: resolution not documented")
        if not edge.get("evidence_ids"):
            failures.append(f"edge {edge_id}: no evidence")
        for eid in edge.get("evidence_ids", []):
            record = evidence_by_id.get(eid)
            if record is None:
                failures.append(f"edge {edge_id}: missing evidence {eid}")
            elif record.get("record_type") != "source_observation":
                failures.append(f"edge {edge_id}: non-source evidence {eid}")
        origin = edge.get("origin", {})
        source = nodes.get(edge.get("source"), {})
        if origin.get("upstream_sha") != UPSTREAM_SHA or origin.get("path") != source.get("path"):
            failures.append(f"edge {edge_id}: origin identity mismatch")
        if not origin.get("git_blob_sha1") or not origin.get("line_range") or not origin.get("source_location"):
            failures.append(f"edge {edge_id}: incomplete origin")
        if edge.get("runtime_enforcement") != "not_asserted":
            failures.append(f"edge {edge_id}: runtime enforcement asserted without proof")
    counts = graph.get("counts", {})
    if counts.get("nodes") != len(nodes) or counts.get("edges") != len(edges):
        failures.append("graph counts mismatch")
    return {"status": "pass" if not failures else "fail", "failures": failures, "nodes": len(nodes), "edges": len(edges)}


def check_evidence(evidence: list[dict], expected_paths: set[str], require_runs: bool) -> dict:
    failures = []
    ids = [record.get("id") for record in evidence]
    if len(ids) != len(set(ids)):
        failures.append("evidence IDs are not unique")
    inspections = {}
    runs = []
    for record in evidence:
        kind = record.get("record_type")
        if kind == "file_inspection":
            inspections[record.get("path")] = record
        elif kind == "source_observation":
            for key in ("upstream_sha", "path", "git_blob_sha1", "line_start", "line_end", "line_range", "source_location"):
                if record.get(key) is None:
                    failures.append(f"source evidence {record.get('id')}: missing {key}")
            if record.get("upstream_sha") != UPSTREAM_SHA:
                failures.append(f"source evidence {record.get('id')}: wrong upstream SHA")
            path = record.get("path", "")
            full = SNAPSHOT_ROOT / path
            if full.is_file():
                lines = full.read_text(encoding="utf-8", errors="replace").splitlines()
                start, end = record.get("line_start"), record.get("line_end")
                if not isinstance(start, int) or not isinstance(end, int) or start < 1 or end < start or end > len(lines):
                    failures.append(f"source evidence {record.get('id')}: invalid line range")
                elif record.get("excerpt") != "\n".join(lines[start - 1:end]):
                    failures.append(f"source evidence {record.get('id')}: excerpt/line range mismatch")
        elif kind == "validation_run":
            runs.append(record)
            for key in ("timestamp", "command", "exit_status", "raw_output"):
                if key not in record:
                    failures.append(f"validation run {record.get('id')}: missing {key}")
            try:
                dt.datetime.fromisoformat(str(record.get("timestamp", "")).replace("Z", "+00:00"))
            except ValueError:
                failures.append(f"validation run {record.get('id')}: invalid timestamp")
            if not isinstance(record.get("exit_status"), int):
                failures.append(f"validation run {record.get('id')}: exit_status is not integer")
    if set(inspections) != expected_paths:
        failures.append(f"file inspection paths differ: missing={sorted(expected_paths-set(inspections))[:5]} extra={sorted(set(inspections)-expected_paths)[:5]}")
    if require_runs and not runs:
        failures.append("no timestamped validation runs recorded")
    return {"status": "pass" if not failures else "fail", "failures": failures, "evidence_records": len(evidence), "file_inspections": len(inspections), "validation_runs": len(runs)}


def run_checks(api_enabled: bool, require_runs: bool) -> dict:
    inventory, canonical, candidates, additional = expected_records()
    manifest = load_json(PASS_DIR / "SOURCE_MANIFEST.json")
    graph = load_json(PASS_DIR / "DEPENDENCY_GRAPH.json")
    ledger = load_json(PASS_DIR / "COVERAGE_LEDGER.json")
    evidence = load_evidence(PASS_DIR / "EVIDENCE.jsonl")
    evidence_ids = {record["id"] for record in evidence}
    snapshot = snapshot_audit(canonical, candidates, additional)
    followed = {
        node["path"]: {
            "path": node["path"], "mode": node.get("mode"),
            "size": node.get("size"), "git_blob_sha1": node.get("git_blob_sha1"),
        }
        for node in graph.get("nodes", {}).values()
        if node.get("node_type") == "file" and node.get("scope") == "additional_upstream"
    }
    api = api_audit(canonical, candidates, additional, followed) if api_enabled else None
    expected_paths = set(canonical) | set(candidates) | set(additional) | set(followed)
    checks = {
        "inventory": check_inventory(manifest, inventory, canonical, candidates, additional, snapshot, api),
        "ledger": check_ledger(ledger, graph, evidence_ids, canonical, candidates, additional),
        "graph": check_graph(graph, evidence, canonical, candidates, additional),
        "evidence": check_evidence(evidence, expected_paths, require_runs),
    }
    return {
        "status": "pass" if all(check["status"] == "pass" for check in checks.values()) else "fail",
        "upstream_sha": UPSTREAM_SHA, "pstack_tree": PSTACK_TREE_SHA,
        "checks": checks,
        "counts": {
            "canonical": len(canonical), "adjacent_candidates": len(candidates),
            "additional_vendored": len(additional), "graph_nodes": len(graph.get("nodes", {})),
            "graph_edges": len(graph.get("edges", [])), "evidence_records": len(evidence),
        },
    }


def append_run(command: str, exit_status: int, raw_output: str, label: str) -> dict:
    timestamp = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    record = {
        "id": "ev-validation-" + stable_id([timestamp, command, exit_status, raw_output, label]),
        "record_type": "validation_run", "timestamp": timestamp, "label": label,
        "command": command, "exit_status": exit_status, "raw_output": raw_output,
    }
    with (PASS_DIR / "EVIDENCE.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    return record


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--extract", action="store_true", help="rerun the static extractor before checking")
    parser.add_argument("--api", action="store_true", help="reconcile against the live pinned GitHub tree")
    parser.add_argument("--record", action="store_true", help="append timestamped validation runs to EVIDENCE.jsonl")
    parser.add_argument("--require-validation-runs", action="store_true")
    args = parser.parse_args()
    validate_relative = PASS_DIR.relative_to(REPO_ROOT) / "helpers" / "validate.py"
    check_command = "python3 " + shlex.quote(str(validate_relative))
    if args.extract:
        extract_relative = PASS_DIR.relative_to(REPO_ROOT) / "helpers" / "extract.py"
        command = "python3 " + shlex.quote(str(extract_relative)) + " --fetch-tree"
        completed = subprocess.run(command, cwd=REPO_ROOT, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if args.record:
            append_run(command, completed.returncode, completed.stdout, "extraction")
        if completed.returncode != 0:
            print(completed.stdout, end="")
            return completed.returncode
    full_command = check_command + (" --api" if args.api else "") + (" --record" if args.record else "") + (" --require-validation-runs" if args.require_validation_runs else "")
    try:
        summary = run_checks(args.api, args.require_validation_runs)
        output = json.dumps(summary, indent=2, sort_keys=True) + "\n"
        print(output, end="")
        if args.record:
            append_run(full_command, 0 if summary["status"] == "pass" else 1, output, "integrity_check")
        return 0 if summary["status"] == "pass" else 1
    except Exception as exc:
        output = json.dumps({"status": "fail", "error": f"{type(exc).__name__}: {exc}"}, indent=2, sort_keys=True) + "\n"
        print(output, end="")
        if args.record:
            append_run(full_command, 1, output, "integrity_check")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
