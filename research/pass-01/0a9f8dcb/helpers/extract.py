#!/usr/bin/env python3
"""Build the Pass 01 ground-truth artifacts from the pinned source snapshot.

This is deliberately a static extractor.  It records source declarations and
references; it does not execute P-Stack or infer runtime enforcement.  The
only network operations are GitHub API reads for the pinned tree and for an
upstream blob that is referenced but was not vendored in this research repo.
"""
from __future__ import annotations

import argparse
import base64
import collections
import datetime as _datetime
import fnmatch
import hashlib
import json
import os
import posixpath
import re
import sys
import urllib.request
from pathlib import Path

AGENT_ID = "0a9f8dcb"
PASS_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = PASS_DIR.parents[2]
INVENTORY_PATH = REPO_ROOT / "UPSTREAM_INVENTORY.json"
SNAPSHOT_ROOT = REPO_ROOT / "upstream" / "source"
UPSTREAM_REPO = "cursor/plugins"
REQUESTED_RESEARCH_SHA = "f3f15b98040c602e778f39db0d3c5a9a8857e114"
SNAPSHOT_RESEARCH_SHA = "52ede4575f5a45deb2d5b3598d72977568dd0708"
API_ROOT = f"https://api.github.com/repos/{UPSTREAM_REPO}"

# These are the adjacent files whose own behavior is useful to Pass 02.  The
# generated harness copies are inspected and dispositioned, but are not
# re-extracted as independent implementations.
NON_HARNESS_CANDIDATES = {
    ".github/workflows/validate-plugins.yml",
    "cursor-team-kit/skills/control-cli/SKILL.md",
    "cursor-team-kit/skills/control-ui/SKILL.md",
    "cursor-team-kit/skills/deslop/SKILL.md",
    "scripts/check-pstack-docs.mjs",
    "scripts/generate-pstack-harness-trees.mjs",
}

RELATIONS = {
    "links_to": "A documentation hyperlink or explicit source link; it does not by itself assert execution.",
    "reads": "The source declares that a file, directory, module, URL, or capability is read or retrieved.",
    "invokes": "The source declares an executable call, command, skill, agent, or host action; instruction-only edges do not assert runtime enforcement.",
    "imports": "A static source-language module import or an explicit language module dependency.",
    "requires_capability": "The source declares a positive host/tool capability requirement or configuration; this is not a claim that the capability is enforced at runtime.",
    "mentions_capability": "The source names, maps, makes optional, or prohibits a host/tool capability without asserting that it is required; this is not a claim of runtime enforcement.",
    "generates": "The source declares creation, writing, copying, or generation of a target.",
    "validates": "The source declares a check or validation of a target.",
    "declares": "A manifest or configuration declaration names a target.",
    "configures": "A configuration value selects or parameterizes a target.",
    "references": "An explicit named reference that does not, by itself, establish an invocation or read.",
}
RESOLUTIONS = {
    "resolved": "The target path or object was found in the pinned tree and inspected when vendored.",
    "resolved_glob": "A computed glob was expanded against the pinned tree; the expression is retained on the edge.",
    "pattern_retained": "A computed path or glob reference is retained without expanding it into dependencies, such as a CI trigger pattern.",
    "external_boundary": "The target is outside the P-Stack source tree (tool, service, package, host capability, or user-local path).",
    "computed_unresolved": "The target depends on a runtime expression; the expression and origin are retained and no concrete target is claimed.",
    "unresolved": "The reference was observed but could not be resolved to an inspected target; the reason is recorded.",
    "unresolved_access": "The pinned tree names the target but its blob could not be retrieved.",
}

KNOWN_EXTERNAL_COMMANDS = {
    "add-plugin", "autopilot", "automate", "create-skill", "in-cloud", "loop", "plugin", "pstack",
    "babysit", "claude", "cursor", "gh", "git", "node", "npm", "npx", "bun",
    "bunx", "pnpm", "yarn", "python", "python3", "tmux", "rg", "jq", "curl",
    "lake", "lean", "elan", "java", "taskkill", "kill", "ssh", "scp", "rsync",
    "docker", "brew", "apt", "sudo", "make", "cargo", "go", "pytest", "uv",
}
KNOWN_EXECUTABLES = KNOWN_EXTERNAL_COMMANDS | {
    "bash", "sh", "zsh", "fish", "env", "cat", "grep", "egrep", "fgrep", "sed",
    "awk", "find", "xargs", "chmod", "rm", "mkdir", "cp", "mv", "ln", "touch",
    "date", "printf", "echo", "read", "shift", "set", "export", "local", "case",
    "while", "for", "if", "then", "else", "fi", "do", "done", "command", "du",
    "df", "ps", "top", "htop", "lsof", "strace", "perf", "valgrind", "gdb",
    "lldb", "clang", "gcc", "cmake", "ninja", "tsc", "tsx", "esbuild", "vite",
    "playwright", "cypress", "chromium", "google-chrome", "firefox", "expect",
    "script", "stdbuf", "timeout", "watch", "sort", "head", "tail", "wc", "tr",
    "cut", "paste", "tee", "mktemp", "stat", "file", "unzip", "tar", "gzip",
    "openssl", "sha256sum", "sha1sum", "base64", "curl", "wget", "git", "gh",
    "origin", "gt", "code", "code-insiders", "cursor", "claude", "npm", "npx",
    "bun", "bunx", "pnpm", "yarn", "node", "python", "python3", "java", "lake",
    "lean", "elan", "sany", "tlc", "tla2tools", "mermaid", "dot", "neato",
    "fd", "rg", "jq", "yq", "tmux", "screen", "tmux", "ssh", "scp", "rsync",
    "docker", "podman", "kubectl", "helm", "terraform", "tofu", "brew", "apt",
    "apt-get", "sudo", "systemctl", "service", "kill", "pkill", "nohup", "jobs",
}
FILE_VERBS = re.compile(
    r"\b(read|follow|write|create|generate|copy|edit|open|use|path|file|output|save|commit|run|execute|validate|check|test|load|fetch|download|spawn|invoke|route|apply)\b",
    re.I,
)
COMPUTED_PROJECT_FILES = {
    "report.md", "chart.mmd", "proof.mmd", "lemmas.mmd", "facts.json",
    "lean-toolchain", "lakefile.lean", "lakefile.toml", "ChartRun.tla",
    "ChartBound.tla", "tlc.out", "graph.dot", "view.mjs", "setup.json",
    "facts.ndjson", "expected.exit", "verdict-1.out", "verdict-2.out",
}
READ_VERBS = re.compile(r"\b(read|follow|open|load|fetch|download|inspect|examine)\b", re.I)
WRITE_VERBS = re.compile(r"\b(write|create|generate|copy|output|save|produce|emit|install)\b", re.I)
VALIDATE_VERBS = re.compile(r"\b(validate|check|test|verify|assert)\b", re.I)
INVOKE_VERBS = re.compile(r"\b(run|execute|invoke|spawn|delegate|route|apply|use|pick|ask|type|install)\b", re.I)


def sha1_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def stable_hash(*parts: object, length: int = 20) -> str:
    raw = json.dumps(parts, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()[:length]


def line_col(text: str, offset: int) -> tuple[int, int]:
    line = text.count("\n", 0, offset) + 1
    last = text.rfind("\n", 0, offset)
    return line, offset - last


def offset_of_line(text: str, line: int) -> int:
    if line <= 1:
        return 0
    pos = -1
    for _ in range(line - 1):
        pos = text.find("\n", pos + 1)
        if pos < 0:
            return len(text)
    return pos + 1


def is_binary_name(path: str) -> bool:
    return path.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".gz"))


def decode_text(data: bytes) -> str | None:
    if b"\0" in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def github_blob_url(sha: str, path: str, line_start: int | None = None, line_end: int | None = None) -> str:
    url = f"https://github.com/{UPSTREAM_REPO}/blob/{sha}/{path}"
    if line_start is not None and line_end is not None:
        url += f"#L{line_start}-L{line_end}" if line_start != line_end else f"#L{line_start}"
    return url


def mask_non_code(text: str) -> str:
    """Blank comments and string/template contents while preserving offsets.

    This is a lexical aid, not a parser.  Call sites are read from the original
    text after their offsets have been found in this mask.
    """
    chars = list(text)
    i = 0
    n = len(chars)
    state = "code"
    quote = ""
    while i < n:
        c = chars[i]
        d = chars[i + 1] if i + 1 < n else ""
        if state == "code":
            if c == "/" and d == "/":
                chars[i] = chars[i + 1] = " "
                i += 2
                state = "line_comment"
                continue
            if c == "/" and d == "*":
                chars[i] = chars[i + 1] = " "
                i += 2
                state = "block_comment"
                continue
            if c in ("'", '"', "`"):
                quote = c
                chars[i] = " "
                i += 1
                state = "string"
                continue
            i += 1
            continue
        if state == "line_comment":
            if c == "\n":
                state = "code"
            else:
                chars[i] = " "
            i += 1
            continue
        if state == "block_comment":
            if c == "*" and d == "/":
                chars[i] = chars[i + 1] = " "
                i += 2
                state = "code"
            else:
                if c != "\n":
                    chars[i] = " "
                i += 1
            continue
        if state == "string":
            if c == "\\":
                chars[i] = " "
                if i + 1 < n:
                    if chars[i + 1] != "\n":
                        chars[i + 1] = " "
                    i += 2
                else:
                    i += 1
                continue
            if c == quote:
                chars[i] = " "
                i += 1
                state = "code"
                continue
            if c != "\n":
                chars[i] = " "
            i += 1
    return "".join(chars)


def mask_shell_line(line: str) -> str:
    """Blank shell comments and quoted text while preserving byte columns."""
    chars = list(line)
    quote = ""
    escaped = False
    i = 0
    while i < len(chars):
        c = chars[i]
        if quote:
            if escaped:
                escaped = False
            elif c == "\\":
                escaped = True
                chars[i] = " "
            elif c == quote:
                chars[i] = " "
                quote = ""
            elif c != "\n":
                chars[i] = " "
            i += 1
            continue
        if c in ("'", '"'):
            quote = c
            chars[i] = " "
            i += 1
            continue
        if c == "#" and (i == 0 or line[i - 1].isspace()):
            for j in range(i, len(chars)):
                chars[j] = " "
            break
        i += 1
    return "".join(chars)


def shell_command_position(masked: str, start: int) -> bool:
    prefix = masked[:start]
    if not prefix.strip():
        return True
    if prefix.rstrip().endswith(("$(", "`", "(", "|", ";", "&")):
        return True
    segment = re.split(r"[;|&()]", prefix)[-1]
    if not segment.strip():
        return True
    # Shell keywords and assignment prefixes can precede the command itself;
    # an arbitrary argument such as `command -v origin` does not qualify.
    if re.search(r"(?:^|\s)(?:if|then|elif|else|while|until|do|time|command|env|sudo|!)\s*$", segment):
        return True
    if re.fullmatch(r"\s*(?:[A-Za-z_][A-Za-z0-9_]*=\S+\s*)*", segment):
        return True
    return False


def split_top_level(text: str, delimiter: str = ",") -> list[str]:
    """Split a JS-like argument list without splitting nested expressions."""
    result: list[str] = []
    start = 0
    stack: list[str] = []
    quote = ""
    escaped = False
    i = 0
    pairs = {")": "(", "]": "[", "}": "{"}
    while i < len(text):
        c = text[i]
        if quote:
            if escaped:
                escaped = False
            elif c == "\\":
                escaped = True
            elif c == quote:
                quote = ""
            i += 1
            continue
        if c in ("'", '"', "`"):
            quote = c
        elif c in "([{":
            stack.append(c)
        elif c in ")]}" and stack and stack[-1] == pairs[c]:
            stack.pop()
        elif c == delimiter and not stack:
            result.append(text[start:i].strip())
            start = i + 1
        i += 1
    result.append(text[start:].strip())
    return result


def first_argument(text: str, open_paren: int) -> tuple[str, int, int]:
    """Return the first argument and its offsets for a call at open_paren."""
    start = open_paren + 1
    stack: list[str] = []
    quote = ""
    escaped = False
    pairs = {")": "(", "]": "[", "}": "{"}
    i = start
    while i < len(text):
        c = text[i]
        if quote:
            if escaped:
                escaped = False
            elif c == "\\":
                escaped = True
            elif c == quote:
                quote = ""
            i += 1
            continue
        if c in ("'", '"', "`"):
            quote = c
        elif c in "([{":
            stack.append(c)
        elif c in ")]}" and stack and stack[-1] == pairs[c]:
            stack.pop()
        elif c == ")" and not stack:
            return text[start:i].strip(), start, i
        elif c == "," and not stack:
            return text[start:i].strip(), start, i
        i += 1
    return text[start:].strip(), start, len(text)


def string_literal(expr: str) -> str | None:
    expr = expr.strip()
    if len(expr) >= 2 and expr[0] in ("'", '"', "`") and expr[-1] == expr[0]:
        body = expr[1:-1]
        if expr[0] == "`" and ("${" in body or "\\" in body):
            return None
        # The source files use simple string literals for paths.  Handle the
        # common escapes without evaluating any source code.
        return (body.replace("\\n", "\n").replace("\\r", "\r").replace("\\t", "\t")
                .replace("\\'", "'").replace('\\"', '"').replace("\\`", "`"))
    return None


class Research:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.generated_at = args.timestamp or _datetime.datetime.now(_datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        self.inventory = json.loads(INVENTORY_PATH.read_text())
        self.upstream_sha = self.inventory["commit"]
        self.pstack_tree_sha = self.inventory["upstream_pstack_tree"]
        self.canonical = {x["path"]: dict(x) for x in self.inventory["files"]}
        self.candidates = {x["path"]: dict(x) for x in self.inventory["related_candidates"]}
        self.records: dict[str, dict] = {}
        self.scopes: dict[str, str] = {}
        for path, rec in self.canonical.items():
            self.records[path] = dict(rec)
            self.scopes[path] = "canonical"
        for path, rec in self.candidates.items():
            self.records[path] = dict(rec)
            self.scopes[path] = "adjacent_candidate"
        # The vendor manifest has one additional license outside the candidate
        # inventory.  It is inspected and tracked separately, not silently
        # added to either the 643 or 636 counts.
        vendor = json.loads((REPO_ROOT / "UPSTREAM_VENDOR_MANIFEST.json").read_text())
        for rec in vendor.get("additional_files", []):
            self.records[rec["path"]] = dict(rec)
            self.scopes[rec["path"]] = "additional_vendored"
        self.blob_meta: dict[str, dict] = {}
        self.tree_meta: dict[str, dict] = {}
        self.tree_entries: list[dict] = []
        self.tree_status = "not_requested"
        self.tree_error: str | None = None
        self.bytes: dict[str, bytes] = {}
        self.texts: dict[str, str] = {}
        self.content_types: dict[str, str] = {}
        self.access: dict[str, str] = {}
        self.inspections: dict[str, dict] = {}
        self.inspection_evidence: dict[str, str] = {}
        self.nodes: dict[str, dict] = {}
        self.edges: list[dict] = []
        self.edge_map: dict[tuple, dict] = {}
        self.evidence: list[dict] = []
        self.evidence_ids: set[str] = set()
        self.additional: dict[str, dict] = {}
        self.queue: collections.deque[str] = collections.deque()
        self.processed: set[str] = set()
        self.markdown_spans: dict[str, list[tuple[int, int]]] = collections.defaultdict(list)
        self.url_spans: dict[str, set[tuple[int, int]]] = collections.defaultdict(set)
        self.fetch_errors: list[dict] = []
        self.skill_paths = {
            path.split("/")[2]: path for path in self.canonical
            if re.fullmatch(r"pstack/skills/[^/]+/SKILL\.md", path)
        }
        self.agent_paths = {
            path.split("/")[2][:-3]: path for path in self.canonical
            if re.fullmatch(r"pstack/agents/[^/]+\.md", path)
        }
        self.teamkit_paths = {
            path.split("/")[2]: path for path in self.candidates
            if re.fullmatch(r"cursor-team-kit/skills/[^/]+/SKILL\.md", path)
        }
        self.vendored_paths = set(self.records)
        for path in self.records:
            self.ensure_file_node(path)
        self.load_tree()
        self.reconcile_inventory()
        self.load_vendored_bytes()

    # ---- pinned tree and source access -------------------------------------------------
    def fetch_json(self, url: str) -> dict:
        request = urllib.request.Request(url, headers={"User-Agent": "pstack-pass01-research/1.0", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(request, timeout=45) as response:
            return json.load(response)

    def load_tree(self) -> None:
        if not self.args.fetch_tree:
            # Offline extraction can still reconcile the vendored snapshot and
            # inventory, but must not claim an API tree comparison.
            self.tree_status = "offline_inventory_only"
            for path, rec in self.records.items():
                self.blob_meta[path] = {"path": path, "mode": rec["mode"], "sha": rec["git_blob_sha1"], "size": rec["size"], "type": "blob"}
            return
        try:
            data = self.fetch_json(f"{API_ROOT}/git/trees/{self.upstream_sha}?recursive=1")
            if data.get("truncated"):
                raise RuntimeError("GitHub returned a truncated recursive tree")
            self.tree_entries = data.get("tree", [])
            for entry in self.tree_entries:
                if entry["type"] == "blob":
                    self.blob_meta[entry["path"]] = entry
                elif entry["type"] == "tree":
                    self.tree_meta[entry["path"]] = entry
            self.tree_status = "verified"
            # Add any vendored records not present in the API response to the
            # local metadata only through reconciliation, never as a substitute
            # for a missing pinned-tree record.
        except Exception as exc:  # network failures become explicit evidence
            self.tree_status = "unavailable"
            self.tree_error = f"{type(exc).__name__}: {exc}"
            self.fetch_errors.append({"operation": "recursive_tree", "error": self.tree_error})
            for path, rec in self.records.items():
                self.blob_meta[path] = {"path": path, "mode": rec["mode"], "sha": rec["git_blob_sha1"], "size": rec["size"], "type": "blob"}

    def reconcile_inventory(self) -> None:
        api_canonical = {p for p in self.blob_meta if p.startswith("pstack/")}
        inventory_canonical = set(self.canonical)
        api_candidates = set(self.candidates)
        # Candidate paths are checked against the same full pinned tree.
        def mismatch(paths: set[str]) -> list[dict]:
            out = []
            for path in sorted(paths):
                expected = self.records[path]
                actual = self.blob_meta.get(path)
                if not actual:
                    out.append({"path": path, "issue": "missing_from_pinned_tree"})
                    continue
                for field, actual_field in (("mode", "mode"), ("size", "size"), ("git_blob_sha1", "sha")):
                    if expected[field] != actual.get(actual_field):
                        out.append({"path": path, "issue": "mismatch", "field": field, "inventory": expected[field], "pinned_tree": actual.get(actual_field)})
            return out
        self.reconciliation = {
            "upstream_commit": self.upstream_sha,
            "pstack_tree": self.pstack_tree_sha,
            "tree_api_status": self.tree_status,
            "tree_api_error": self.tree_error,
            "tree_entry_count": len(self.tree_entries) if self.tree_entries else None,
            "tree_truncated": False if self.tree_entries else None,
            "canonical": {
                "expected_count": len(inventory_canonical),
                "pinned_blob_count": len(api_canonical) if self.tree_status == "verified" else None,
                "missing": sorted(inventory_canonical - api_canonical) if self.tree_status == "verified" else [],
                "extra": sorted(api_canonical - inventory_canonical) if self.tree_status == "verified" else [],
                "duplicates": sorted(p for p, n in collections.Counter(x["path"] for x in self.inventory["files"]).items() if n > 1),
                "mismatched": mismatch(inventory_canonical) if self.tree_status == "verified" else [],
            },
            "adjacent_candidates": {
                "expected_count": len(api_candidates),
                "pinned_blob_count": len(api_candidates & set(self.blob_meta)) if self.tree_status == "verified" else None,
                "missing": sorted(api_candidates - set(self.blob_meta)) if self.tree_status == "verified" else [],
                "extra": [],
                "duplicates": sorted(p for p, n in collections.Counter(x["path"] for x in self.inventory["related_candidates"]).items() if n > 1),
                "mismatched": mismatch(api_candidates) if self.tree_status == "verified" else [],
            },
        }

    def snapshot_path(self, path: str) -> Path:
        return SNAPSHOT_ROOT / path

    def load_vendored_bytes(self) -> None:
        for path in self.records:
            source = self.snapshot_path(path)
            if source.is_file():
                data = source.read_bytes()
                self.bytes[path] = data
                self.access[path] = "vendored_snapshot"
                self.content_types[path] = "binary" if is_binary_name(path) or decode_text(data) is None else "text"
                if decode_text(data) is not None:
                    self.texts[path] = decode_text(data) or ""
            else:
                self.content_types[path] = "unreadable"
                self.access[path] = "missing_from_snapshot"
                self.fetch_errors.append({"operation": "snapshot_read", "path": path, "error": "missing"})
            self.inspect(path)

    def fetch_blob(self, path: str) -> bool:
        meta = self.blob_meta.get(path)
        if not meta:
            return False
        try:
            data = self.fetch_json(f"{API_ROOT}/git/blobs/{meta['sha']}")
            raw = base64.b64decode(data.get("content", ""))
            if len(raw) != meta.get("size", len(raw)) or sha1_blob(raw) != meta["sha"]:
                raise RuntimeError("fetched blob identity does not match pinned tree metadata")
            self.bytes[path] = raw
            self.access[path] = "github_api_blob"
            self.content_types[path] = "binary" if is_binary_name(path) or decode_text(raw) is None else "text"
            text = decode_text(raw)
            if text is not None:
                self.texts[path] = text
            self.inspect(path)
            return True
        except Exception as exc:
            self.fetch_errors.append({"operation": "blob_fetch", "path": path, "error": f"{type(exc).__name__}: {exc}"})
            self.content_types[path] = "unreadable"
            self.access[path] = "fetch_failed"
            self.inspect(path)
            return False

    def ensure_file(self, path: str) -> bool:
        if path in self.records:
            return path in self.bytes or self.access.get(path) == "missing_from_snapshot"
        meta = self.blob_meta.get(path)
        if not meta:
            return False
        rec = {"path": path, "mode": meta["mode"], "git_blob_sha1": meta["sha"], "size": meta.get("size")}
        self.records[path] = rec
        self.scopes[path] = "additional_upstream"
        self.ensure_file_node(path)
        if self.args.fetch_tree:
            self.fetch_blob(path)
        else:
            self.content_types[path] = "unreadable"
            self.access[path] = "not_vendored_offline"
            self.inspect(path)
        # Directly invoked upstream code is followed recursively.  Data files
        # and plugin catalogs are inspected for identity but are not new graph
        # roots; otherwise a CI trigger such as **/plugin.json would expand the
        # whole monorepo rather than the P-Stack research scope.
        if (path in self.texts and path not in self.processed
                and path.lower().endswith((".ts", ".tsx", ".js", ".mjs", ".sh"))):
            self.queue.append(path)
        return True

    def ensure_tree(self, path: str) -> bool:
        if path in self.tree_meta:
            meta = self.tree_meta[path]
            node_id = "tree:" + path
            if node_id not in self.nodes:
                self.nodes[node_id] = {
                    "id": node_id, "node_type": "tree", "path": path,
                    "git_tree_sha1": meta["sha"], "mode": meta.get("mode", "040000"),
                    "scope": "canonical_tree" if path == "pstack" or path.startswith("pstack/") else "upstream_tree",
                    "inspected": True, "inspection": "pinned_tree_metadata",
                }
            self.additional.setdefault(node_id, {
                "target_id": node_id, "kind": "git_tree", "path": path,
                "disposition": "confirmed", "inspection_result": "pinned_tree_metadata_inspected",
                "basis": "Recursive Git tree entry at the pinned upstream commit.",
                "evidence_ids": [],
            })
            return True
        return False

    # ---- nodes, evidence, and edges ---------------------------------------------------
    def ensure_file_node(self, path: str) -> str:
        node_id = "file:" + path
        if node_id not in self.nodes:
            rec = self.records.get(path, {})
            self.nodes[node_id] = {
                "id": node_id, "node_type": "file", "path": path,
                "scope": self.scopes.get(path, "additional_upstream"),
                "mode": rec.get("mode"), "size": rec.get("size"),
                "git_blob_sha1": rec.get("git_blob_sha1"),
                "inspected": path in self.inspections,
                "canonical": self.scopes.get(path) == "canonical",
                "adjacent_candidate": self.scopes.get(path) == "adjacent_candidate",
            }
        return node_id

    def ensure_external(self, kind: str, value: str, **fields) -> str:
        if kind == "executable":
            node_id = "external:executable:" + value
        elif kind == "capability":
            node_id = "capability:" + value
        else:
            node_id = f"external:{kind}:" + stable_hash(value, length=20)
        if node_id not in self.nodes:
            node = {"id": node_id, "node_type": "external" if kind != "capability" else "capability", "name": value}
            if kind == "url":
                node["url"] = value
            elif kind == "package":
                node["package"] = value
            elif kind == "command":
                node["command"] = value
            elif kind == "path":
                node["path"] = value
                node["path_scope"] = "outside_upstream_repository"
            elif kind == "action":
                node["action"] = value
            elif kind == "agent":
                node["agent"] = value
            elif kind == "module":
                node["module"] = value
            node.update(fields)
            self.nodes[node_id] = node
        return node_id

    def ensure_computed(self, expression: str, source_path: str, line: int, kind: str = "path") -> str:
        node_id = "computed:" + kind + ":" + stable_hash(expression, source_path, line, length=20)
        if node_id not in self.nodes:
            self.nodes[node_id] = {
                "id": node_id, "node_type": "computed", "kind": kind,
                "expression": expression, "origin_path": source_path, "origin_line": line,
                "remaining_unresolved": "runtime expression; no concrete target asserted",
            }
        return node_id

    def ensure_unresolved(self, reference: str, reason: str) -> str:
        node_id = "unresolved:" + stable_hash(reference, reason, length=20)
        if node_id not in self.nodes:
            self.nodes[node_id] = {
                "id": node_id, "node_type": "unresolved", "reference": reference,
                "reason": reason, "remaining_unresolved": reason,
            }
        return node_id

    def origin(self, path: str, line_start: int | None, line_end: int | None, column_start: int | None = None, column_end: int | None = None, excerpt: str | None = None) -> dict:
        rec = self.records.get(path, {})
        text = self.texts.get(path, "")
        lines = text.splitlines()
        if excerpt is None and line_start is not None and line_end is not None and lines:
            excerpt = "\n".join(lines[line_start - 1:line_end])
        return {
            "upstream_sha": self.upstream_sha,
            "path": path,
            "git_blob_sha1": rec.get("git_blob_sha1"),
            "line_start": line_start,
            "line_end": line_end,
            "line_range": None if line_start is None or line_end is None else (str(line_start) if line_start == line_end else f"{line_start}-{line_end}"),
            "column_start": column_start,
            "column_end": column_end,
            "excerpt": excerpt,
            "source_location": github_blob_url(self.upstream_sha, path, line_start, line_end) if rec.get("git_blob_sha1") else None,
        }

    def add_evidence(self, path: str, line_start: int | None, line_end: int | None, observation: dict, column_start: int | None = None, column_end: int | None = None, excerpt: str | None = None, record_type: str = "source_observation", prefix: str = "ev-src") -> str:
        origin = self.origin(path, line_start, line_end, column_start, column_end, excerpt)
        identity = [self.upstream_sha, path, origin["git_blob_sha1"], line_start, line_end, column_start, column_end, observation, record_type]
        evidence_id = prefix + "-" + stable_hash(*identity, length=24)
        if evidence_id in self.evidence_ids:
            return evidence_id
        record = {"id": evidence_id, "record_type": record_type, **origin, "observation": observation}
        if origin["git_blob_sha1"] is None and path in self.bytes:
            record["object_identity"] = {"type": "blob", "sha1": sha1_blob(self.bytes[path]), "size": len(self.bytes[path])}
        self.evidence.append(record)
        self.evidence_ids.add(evidence_id)
        return evidence_id

    def inspect(self, path: str) -> None:
        if path in self.inspections:
            return
        data = self.bytes.get(path)
        if data is None:
            result = {
                "path": path, "inspection_result": "unreadable", "readable": False,
                "content_type": self.content_types.get(path, "unreadable"),
                "access": self.access.get(path, "unavailable"), "bytes_read": 0,
                "edge_count": 0, "zero_edge_basis": "Source bytes were not available; no reference extraction was possible.",
            }
            self.inspections[path] = result
            ev = self.add_evidence(path, None, None, {"inspection": "unreadable", "access": result["access"], "error": "source bytes unavailable"}, record_type="file_inspection", prefix="ev-inspect")
            self.inspection_evidence[path] = ev
            result["evidence_ids"] = [ev]
            return
        text = self.texts.get(path)
        binary = self.content_types.get(path) == "binary"
        lines = text.splitlines() if text is not None else []
        line_start = None if binary or text is None else (1 if lines else None)
        line_end = None if binary or text is None else (len(lines) if lines else None)
        excerpt = None
        if text is not None and lines:
            excerpt = lines[0][:500]
        observation = {
            "inspection": "binary_asset_hashed" if binary else "full_file_bytes_read",
            "bytes_read": len(data), "content_sha256": hashlib.sha256(data).hexdigest(),
            "lines_read": len(lines) if text is not None else None,
            "text_decode": "utf-8" if text is not None else None,
            "access": self.access.get(path),
        }
        ev = self.add_evidence(path, line_start, line_end, observation, excerpt=excerpt, record_type="file_inspection", prefix="ev-inspect")
        result = {
            "path": path,
            "inspection_result": "inspected_binary" if binary else "inspected",
            "readable": True, "content_type": self.content_types.get(path),
            "access": self.access.get(path), "bytes_read": len(data),
            "lines_read": len(lines) if text is not None else None,
            "content_sha256": observation["content_sha256"],
            "edge_count": 0, "evidence_ids": [ev],
            "zero_edge_basis": None,
        }
        self.inspections[path] = result
        self.inspection_evidence[path] = ev
        node_id = self.ensure_file_node(path)
        self.nodes[node_id]["inspected"] = True
        self.nodes[node_id]["content_type"] = result["content_type"]

    def add_edge(self, source_path: str, relation: str, target: str, resolution: str, reference: str, line_start: int | None, line_end: int | None, assertion_kind: str, column_start: int | None = None, column_end: int | None = None, target_path: str | None = None, computed_expression: str | None = None, extra: dict | None = None) -> None:
        if relation not in RELATIONS:
            raise ValueError(f"unknown relation {relation}")
        if resolution not in RESOLUTIONS:
            raise ValueError(f"unknown resolution {resolution}")
        if target not in self.nodes:
            raise ValueError(f"target node {target} does not exist for {source_path}")
        observation = {
            "relation": relation, "reference": reference, "target_id": target,
            "resolution": resolution, "assertion_kind": assertion_kind,
        }
        if computed_expression is not None:
            observation["computed_expression"] = computed_expression
        ev = self.add_evidence(source_path, line_start, line_end, observation, column_start, column_end)
        # Collapse repeated mentions of the same relationship at the same
        # origin, but retain every evidence ID and reference for auditability.
        key = (source_path, relation, target, line_start, line_end, resolution)
        if key in self.edge_map:
            existing = self.edge_map[key]
            if ev not in existing["evidence_ids"]:
                existing["evidence_ids"].append(ev)
            references = existing.setdefault("references", [existing["reference"]])
            if reference not in references:
                references.append(reference)
            assertion_kinds = existing.setdefault("assertion_kinds", [existing["assertion_kind"]])
            if assertion_kind not in assertion_kinds:
                assertion_kinds.append(assertion_kind)
            return
        origin = self.origin(source_path, line_start, line_end, column_start, column_end)
        edge = {
            "id": "edge-" + stable_hash(source_path, relation, target, line_start, line_end, resolution, length=20),
            "source": self.ensure_file_node(source_path),
            "relation": relation,
            "target": target,
            "resolution": resolution,
            "evidence_ids": [ev],
            "reference": reference,
            "references": [reference],
            "assertion_kind": assertion_kind,
            "assertion_kinds": [assertion_kind],
            "runtime_enforcement": "not_asserted",
            "origin": {
                "upstream_sha": self.upstream_sha, "path": source_path,
                "git_blob_sha1": origin["git_blob_sha1"], "line_start": line_start,
                "line_end": line_end, "line_range": origin["line_range"],
                "source_location": origin["source_location"],
            },
        }
        if target_path is not None:
            edge["target_path"] = target_path
        if computed_expression is not None:
            edge["computed_expression"] = computed_expression
        if extra:
            edge.update(extra)
        self.edges.append(edge)
        self.edge_map[key] = edge
        self.inspections.setdefault(source_path, {"path": source_path, "inspection_result": "inspected", "readable": True, "edge_count": 0, "evidence_ids": []})["edge_count"] += 1

    def add_path_edge(self, source_path: str, reference: str, relation: str, line_start: int, line_end: int | None = None, assertion_kind: str = "file_instruction", base: str | None = None, column_start: int | None = None, column_end: int | None = None, allow_glob: bool = True, expand_glob: bool = True) -> None:
        line_end = line_start if line_end is None else line_end
        clean = reference.strip().strip("<>")
        clean = clean.split("#", 1)[0].split("?", 1)[0]
        if not clean:
            return
        if any(token in clean for token in ("${", "<", ">")) or (clean.startswith(("$", "~")) and not clean.startswith("~/")):
            target = self.ensure_computed(clean, source_path, line_start)
            self.add_edge(source_path, relation, target, "computed_unresolved", reference, line_start, line_end, assertion_kind, column_start, column_end, computed_expression=clean)
            return
        # Paths in the user's own repository/home directory are external
        # boundaries, including glob patterns; never expand them against the
        # upstream monorepo.
        if clean.startswith(("~/", "$HOME/", "/tmp/", "/var/", "/Users/", ".cursor/", ".claude/")) or clean.startswith("~"):
            target = self.ensure_external("path", clean)
            self.add_edge(source_path, relation, target, "external_boundary", reference, line_start, line_end, assertion_kind, column_start, column_end, target_path=clean)
            return
        if any(c in clean for c in "*?["):
            matches = self.glob_paths(clean, base) if expand_glob else []
            computed = self.ensure_computed(clean, source_path, line_start, "glob")
            if not expand_glob:
                self.nodes[computed]["remaining_unresolved"] = "trigger/reference pattern retained without expanding it into dependencies"
                self.add_edge(source_path, relation, computed, "pattern_retained", reference, line_start, line_end, assertion_kind, column_start, column_end, computed_expression=clean)
                return
            self.nodes[computed]["remaining_unresolved"] = "none after pinned-tree expansion" if matches else "pattern matched no pinned-tree path"
            self.add_edge(source_path, relation, computed, "resolved_glob" if matches else "unresolved", reference, line_start, line_end, assertion_kind, column_start, column_end, computed_expression=clean)
            for match in matches:
                self.add_resolved_path(source_path, match, relation, reference, line_start, line_end, assertion_kind, column_start, column_end, computed_expression=clean, resolution="resolved_glob")
            return
        resolved = self.resolve_existing(source_path, clean, base)
        if resolved:
            path, kind = resolved
            if kind == "file":
                self.ensure_file(path)
                target = self.ensure_file_node(path)
            else:
                self.ensure_tree(path)
                target = "tree:" + path
            self.add_resolved_path(source_path, path, relation, reference, line_start, line_end, assertion_kind, column_start, column_end, target_override=target, resolution="resolved")
            return
        if posixpath.basename(clean) in COMPUTED_PROJECT_FILES:
            # These names commonly denote a runtime-selected project/output
            # directory rather than a file in the upstream repository.
            target = self.ensure_computed(clean, source_path, line_start, "file")
            self.nodes[target]["remaining_unresolved"] = "project-local or generated-output base directory is runtime-selected"
            self.add_edge(source_path, relation, target, "computed_unresolved", reference, line_start, line_end, assertion_kind, column_start, column_end, target_path=clean, computed_expression=clean)
            return
        # User-local and explicitly external paths are boundaries, not missing
        # files in the upstream repository.
        if clean.startswith(("~/", "$HOME/", "/tmp/", "/var/", "/Users/", ".cursor/", ".claude/")) or clean.startswith("~"):
            target = self.ensure_external("path", clean)
            self.add_edge(source_path, relation, target, "external_boundary", reference, line_start, line_end, assertion_kind, column_start, column_end, target_path=clean)
            return
        target = self.ensure_unresolved(clean, "path not present in the pinned upstream tree")
        self.add_edge(source_path, relation, target, "unresolved", reference, line_start, line_end, assertion_kind, column_start, column_end, target_path=clean)

    def add_resolved_path(self, source_path: str, target_path: str, relation: str, reference: str, line_start: int, line_end: int, assertion_kind: str, column_start: int | None = None, column_end: int | None = None, target_override: str | None = None, computed_expression: str | None = None, resolution: str = "resolved") -> None:
        if target_override is None:
            if target_path in self.records or target_path in self.blob_meta:
                self.ensure_file(target_path)
                target_override = self.ensure_file_node(target_path)
            else:
                self.ensure_tree(target_path)
                target_override = "tree:" + target_path
        self.add_edge(source_path, relation, target_override, resolution, reference, line_start, line_end, assertion_kind, column_start, column_end, target_path=target_path, computed_expression=computed_expression)

    def resolve_existing(self, source_path: str, reference: str, base: str | None = None) -> tuple[str, str] | None:
        ref = reference.strip().strip("<>")
        ref = ref.split("#", 1)[0].split("?", 1)[0]
        if not ref or re.match(r"^[a-z][a-z0-9+.-]*:", ref, re.I):
            return None
        bases = []
        if base is not None:
            bases.append(base)
        else:
            bases.extend([posixpath.dirname(source_path), "pstack", ""])
            parts = source_path.split("/")
            if len(parts) >= 4 and parts[0] == "pstack" and parts[1] == "skills":
                # Playbooks and reference files often use paths relative to
                # their skill root (for example playbooks/... and scripts/...),
                # not relative to the immediate playbooks/ directory.
                bases.insert(1, "/".join(parts[:3]))
        seen = set()
        for b in bases:
            if b in seen:
                continue
            seen.add(b)
            candidate = posixpath.normpath(posixpath.join(b, ref)) if b else posixpath.normpath(ref)
            candidate = candidate.lstrip("/") if not candidate.startswith("../") else candidate
            if candidate in self.blob_meta or candidate in self.records:
                return candidate, "file"
            if candidate in self.tree_meta:
                return candidate, "tree"
        return None

    def glob_paths(self, pattern: str, base: str | None = None) -> list[str]:
        bases = [base] if base is not None else ["", "pstack", posixpath.dirname(self.current_source)]
        found: set[str] = set()
        for b in bases:
            full = posixpath.normpath(posixpath.join(b, pattern)) if b else posixpath.normpath(pattern)
            full = full.lstrip("/")
            for path in self.blob_meta:
                if fnmatch.fnmatchcase(path, full):
                    found.add(path)
            for path in self.tree_meta:
                if fnmatch.fnmatchcase(path, full):
                    found.add(path)
        return sorted(found)

    # ---- source extraction ------------------------------------------------------------
    def process(self) -> None:
        for path in list(self.canonical):
            if path not in self.processed:
                self.queue.append(path)
        for path in sorted(NON_HARNESS_CANDIDATES):
            if path in self.records:
                self.queue.append(path)
        while self.queue:
            path = self.queue.popleft()
            if path in self.processed:
                continue
            self.processed.add(path)
            if path not in self.texts:
                continue
            self.current_source = path
            self.extract_file(path)

    def extract_file(self, path: str) -> None:
        text = self.texts[path]
        lower = path.lower()
        if lower.endswith(".md"):
            self.extract_markdown(path, text)
        if lower.endswith((".ts", ".tsx", ".mjs", ".js")) or (not os.path.splitext(path)[1] and ("import " in text or "export " in text)):
            self.extract_code(path, text)
        if lower.endswith(".json"):
            self.extract_json(path, text)
        if lower.endswith((".yaml", ".yml")):
            self.extract_yaml(path, text)
        if lower.endswith(".sh") or (not os.path.splitext(path)[1] and "import " not in text and "export " not in text):
            self.extract_shell(path, text)
        if lower.endswith(".java"):
            self.extract_java(path, text)
        if lower.endswith(".lean"):
            self.extract_lean(path, text)
        if lower.endswith(".tla"):
            self.extract_tla(path, text)
        self.extract_urls(path, text)
        if path in {"scripts/generate-pstack-harness-trees.mjs", "scripts/check-pstack-docs.mjs"}:
            self.extract_validation_utility(path, text)

    def extract_markdown(self, path: str, text: str) -> None:
        # Markdown links are documentation links, not executable calls.  Image
        # embeds are reads because the renderer retrieves the referenced asset.
        link_re = re.compile(r"(?P<image>!?)\[[^\]]*\]\(\s*<?(?P<href>[^)\s>]+)>?(?:\s+[\"'][^\"']*[\"'])?\s*\)")
        for match in link_re.finditer(text):
            start, end = match.span()
            self.markdown_spans[path].append((start, end))
            line, col = line_col(text, start)
            href = match.group("href")
            is_image = bool(match.group("image"))
            if href.startswith("#"):
                target = self.ensure_file_node(path)
                self.add_edge(path, "links_to", target, "resolved", href, line, line, "documentation_link", col, col + (end - start), target_path=path, extra={"anchor": href[1:]})
                continue
            if re.match(r"^[a-z][a-z0-9+.-]*:", href, re.I):
                if href.startswith(("http://", "https://")):
                    target = self.ensure_external("url", href)
                    self.url_spans[path].add((start, end))
                    self.add_edge(path, "reads" if is_image else "links_to", target, "external_boundary", href, line, line, "markdown_image" if is_image else "documentation_link", col, col + (end - start), target_path=href)
                else:
                    target = self.ensure_external("url", href)
                    self.add_edge(path, "links_to", target, "external_boundary", href, line, line, "documentation_link", col, col + (end - start), target_path=href)
                continue
            self.add_path_edge(path, href, "reads" if is_image else "links_to", line, assertion_kind="markdown_image" if is_image else "documentation_link", column_start=col, column_end=col + (end - start))
        self.extract_markdown_instructions(path, text)
        self.extract_capabilities(path, text)
        self.extract_markdown_file_references(path, text)

    def extract_capabilities(self, path: str, text: str) -> None:
        for number, line in enumerate(text.splitlines(), 1):
            line_offset = offset_of_line(text, number)
            def covered(match: re.Match) -> bool:
                return self.covered_by_markdown(path, line_offset + match.start(), line_offset + match.end())
            # Values are "requires" for a positive declaration and "mention"
            # for a mapping, optional feature, or explicit prohibition.
            capabilities: dict[str, str] = {}
            readonly_pattern = r"readonly\s*:\s*true\b|readonly/Ask|subagent_type\s*:\s*[\"']?Explore\b|read-only\s+(?:workers?|agents?|subagents?)"
            if any(not covered(match) for match in re.finditer(readonly_pattern, line, re.I)):
                capabilities["read_only"] = "requires"
            if any(not covered(match) for match in re.finditer(r"readonly\s*:\s*false\b", line, re.I)):
                capabilities["read_write"] = "requires"
            field_capabilities = {
                "environment": "cloud_worktree",
                "run_in_background": "background_subagents",
                "file_attachments": "file_attachments",
                "cloud_base_branch": "cloud_base_branch",
                "resume": "resume",
            }
            for field, capability in field_capabilities.items():
                field_matches = [match for match in re.finditer(r"(?:`" + re.escape(field) + r"`|\b" + re.escape(field) + r"\s*:)", line) if not covered(match)]
                if field_matches:
                    capabilities[capability] = "mention" if re.search(r"\bOmit\.|\bSkip a step\b|\benvironment\s*:\s*[\"']local", line) else "requires"
            # Tool names are case-sensitive host capabilities.  Require an
            # explicit backticked tool name or a nearby actual call/subagent
            # construction; capitalized words in prose are not capabilities.
            for capability in ("Task", "AskQuestion", "Read", "Grep", "Glob", "Bash", "Agent", "AskUserQuestion", "TodoWrite", "Skill"):
                exact_matches = [match for match in re.finditer(r"(?<![\w])" + re.escape(capability) + r"(?![\w])", line) if not covered(match)]
                if not exact_matches:
                    continue
                exact = exact_matches[0]
                explicit_name = any(not covered(match) for match in re.finditer(r"`" + re.escape(capability) + r"`", line))
                call_context = capability in {"Task", "Agent"} and re.search(
                    r"(?:\b(?:spawn|Spawn)\s+(?:one|all|each|a|an|\w+\s+){0,3}" + re.escape(capability) + r"\b|"
                    r"\b" + re.escape(capability) + r"\s+(?:subagent|tool|call)\b|"
                    r"\b(?:use|Use)\s+(?:the\s+)?" + re.escape(capability) + r"\s+(?:tool|call)\b)", line)
                if not (explicit_name or call_context):
                    continue
                # A table mapping or a explicitly optional/prohibited mention
                # is evidence of a capability boundary, not a requirement.
                # Keep the qualifier tied to this tool; unrelated negations on
                # a long instructional line must not change its status.
                quoted = r"`?" + re.escape(capability) + r"`?"
                tied_mention = re.search(
                    r"(?:do not|don't|never|avoid|refuse[sd]?)\b[^.!?;]{0,180}\buse\s+(?:the\s+)?" + quoted
                    + r"|(?:prefer|unless|otherwise)\b[^.!?;]{0,120}" + quoted
                    + r"|" + quoted + r"\b[^.!?;]{0,100}\b(?:absent|refuses?|optional|not available|offers?|unless)\b",
                    line, re.I)
                mention = "|" in line or bool(tied_mention)
                capabilities[capability] = "mention" if mention else "requires"
            for capability in sorted(capabilities):
                target = self.ensure_external("capability", capability)
                status = capabilities[capability]
                relation = "requires_capability" if status == "requires" else "mentions_capability"
                assertion = "host_capability_declaration" if status == "requires" else "host_capability_mention"
                self.add_edge(path, relation, target, "external_boundary", capability, number, number, assertion, target_path=capability, extra={"capability_status": status})

    def covered_by_markdown(self, path: str, start: int, end: int) -> bool:
        return any(a <= start and end <= b for a, b in self.markdown_spans.get(path, []))

    def extract_markdown_instructions(self, path: str, text: str) -> None:
        lines = text.splitlines()
        fence = False
        fence_lang = ""
        for number, line in enumerate(lines, 1):
            line_offset = offset_of_line(text, number)
            fence_match = re.match(r"^\s*(```|~~~)\s*([^\s`]*)", line)
            if fence_match:
                if not fence:
                    fence = True
                    fence_lang = fence_match.group(2).lower()
                else:
                    fence = False
                    fence_lang = ""
                continue
            example_context = fence
            code_context = fence and fence_lang in {"bash", "sh", "shell", "console", "zsh"}
            imperative = bool(INVOKE_VERBS.search(line)) or code_context
            metadata_line = bool(re.match(r"^\s*(name|description|paths):", line))
            heading = line.lstrip().startswith("#") and not example_context
            # Slash commands are instructions only in an executable/example or
            # nearby imperative context; elsewhere they remain references.
            slash_re = re.compile(r"(?<![\w/<-])/((?:pstack:)?[a-z][a-z0-9-]*(?::[a-z0-9-]+)?)(?![\w/<-])")
            for match in slash_re.finditer(line):
                if self.covered_by_markdown(path, line_offset + match.start(), line_offset + match.end()):
                    continue
                # Do not mistake absolute paths, placeholder path segments, or
                # filename suffixes for slash commands.
                if match.start() > 0 and line[match.start() - 1] == ">":
                    continue
                if match.group(1) in {"tmp", "var", "Users", "home", "etc", "usr"}:
                    continue
                if match.end() < len(line) and re.match(r"\.[A-Za-z0-9_]", line[match.end():]):
                    continue
                raw = match.group(1)
                name = raw.split(":", 1)[1] if raw.startswith("pstack:") else raw
                if name == "name" or (raw == "pstack" and match.end() < len(line) and line[match.end()] == ":"):
                    # The adapter uses /name and /pstack:<name> as placeholders,
                    # not as a concrete command to invoke.
                    expression = "/name" if name == "name" else "/pstack:<name>"
                    target = self.ensure_computed(expression, path, number, "command")
                    self.add_edge(path, "references", target, "computed_unresolved", expression, number, number, "placeholder", match.start() + 1, match.end() + 1, computed_expression=expression)
                    continue
                local_relation = self.file_reference_relation(line, match.start(), match.end())
                if metadata_line or heading:
                    relation, assertion = "references", "command_mention"
                elif code_context:
                    relation, assertion = "invokes", "command_example"
                elif example_context:
                    if not line[:match.start()].strip() or local_relation == "invokes":
                        relation, assertion = "invokes", "command_example"
                    else:
                        relation, assertion = "references", "command_mention"
                elif local_relation in {"invokes", "reads"}:
                    relation, assertion = local_relation, "agent_instruction"
                elif not line[:match.start()].strip() and imperative:
                    relation, assertion = "invokes", "agent_instruction"
                else:
                    relation, assertion = "references", "command_mention"
                if name in self.skill_paths:
                    target_path = self.skill_paths[name]
                    target = self.ensure_file_node(target_path)
                    self.add_edge(path, relation, target, "resolved", "/" + raw, number, number, assertion, match.start() + 1, match.end() + 1, target_path=target_path)
                elif name in self.teamkit_paths:
                    target_path = self.teamkit_paths[name]
                    target = self.ensure_file_node(target_path)
                    self.add_edge(path, relation, target, "resolved", "/" + raw, number, number, assertion, match.start() + 1, match.end() + 1, target_path=target_path)
                elif name in KNOWN_EXTERNAL_COMMANDS:
                    target = self.ensure_external("command", "/" + name)
                    self.add_edge(path, relation, target, "external_boundary", "/" + raw, number, number, "host_command" if relation == "invokes" else assertion, match.start() + 1, match.end() + 1, target_path="/" + name)
                elif relation == "invokes":
                    target = self.ensure_unresolved("/" + name, "slash command is not a canonical P-Stack skill or a listed host command")
                    self.add_edge(path, "invokes", target, "unresolved", "/" + raw, number, number, assertion, match.start() + 1, match.end() + 1)
                else:
                    # An unknown slash command in descriptive text is still an
                    # observed host/user-command boundary, not a missing file.
                    target = self.ensure_external("command", "/" + name)
                    self.add_edge(path, "references", target, "external_boundary", "/" + raw, number, number, "external_command_reference", match.start() + 1, match.end() + 1, target_path="/" + name)
            if re.match(r"^\s*(name|description|paths):", line):
                continue
            if not (FILE_VERBS.search(line) or "skill" in line.lower() or "agent" in line.lower() or "subagent_type" in line):
                continue
            # Explicit subagent fields are agent instructions, including host
            # built-ins.  They are not represented as runtime enforcement.
            for agent_match in re.finditer(r"subagent_type\s*:\s*[\"']?([A-Za-z0-9_-]+)[\"']?", line):
                if self.covered_by_markdown(path, line_offset + agent_match.start(), line_offset + agent_match.end()):
                    continue
                name = agent_match.group(1)
                field_relation = self.file_reference_relation(line, agent_match.start(), agent_match.end())
                relation = "invokes" if code_context or field_relation == "invokes" else "references"
                assertion = "agent_field_instruction" if relation == "invokes" else "agent_field_reference"
                if name in self.agent_paths:
                    target_path = self.agent_paths[name]
                    target = self.ensure_file_node(target_path)
                    self.add_edge(path, relation, target, "resolved", agent_match.group(0), number, number, assertion, agent_match.start() + 1, agent_match.end() + 1, target_path=target_path)
                else:
                    target = self.ensure_external("agent", name)
                    self.add_edge(path, relation, target, "external_boundary", agent_match.group(0), number, number, assertion, agent_match.start() + 1, agent_match.end() + 1, target_path=name)
            # Named skills and agents in prose.  Paths are excluded by the
            # lookarounds, and frontmatter name/description lines are skipped.
            for name, target_path in sorted({**self.skill_paths, **self.teamkit_paths}.items(), key=lambda item: -len(item[0])):
                matches = [
                    match for match in re.finditer(r"(?<![\w/-])" + re.escape(name) + r"(?![\w/-])", line)
                    if not self.covered_by_markdown(path, line_offset + match.start(), line_offset + match.end())
                ]
                if not matches or (name in self.skill_paths and target_path == path):
                    continue
                for match in matches:
                    relation = self.file_reference_relation(line, match.start(), match.end())
                    target = self.ensure_file_node(target_path)
                    self.add_edge(path, relation, target, "resolved", name, number, number, "agent_instruction" if relation == "invokes" else "named_skill_reference", column_start=match.start() + 1, column_end=match.end() + 1, target_path=target_path)
            for name, target_path in self.agent_paths.items():
                matches = [
                    match for match in re.finditer(r"(?<![\w/-])" + re.escape(name) + r"(?![\w/-])", line, re.I)
                    if not self.covered_by_markdown(path, line_offset + match.start(), line_offset + match.end())
                ]
                if not matches or target_path == path:
                    continue
                for match in matches:
                    relation = self.file_reference_relation(line, match.start(), match.end())
                    target = self.ensure_file_node(target_path)
                    self.add_edge(path, relation, target, "resolved", name, number, number, "agent_instruction" if relation == "invokes" else "named_agent_reference", column_start=match.start() + 1, column_end=match.end() + 1, target_path=target_path)
            # A bare SKILL.md often refers to the skill named on the same line
            # or to the parent skill of a reference file.
            if re.search(r"\bSKILL\.md\b", line) and READ_VERBS.search(line):
                named = next((n for n in self.skill_paths if re.search(r"(?<![\w/-])" + re.escape(n) + r"(?![\w/-])", line)), None)
                if named is None:
                    parts = path.split("/")
                    if len(parts) >= 4 and parts[0] == "pstack" and parts[1] == "skills":
                        named = parts[2]
                if named in self.skill_paths:
                    target_path = self.skill_paths[named]
                    self.add_path_edge(path, target_path, "reads", number, assertion_kind="file_instruction")

    def extract_markdown_file_references(self, path: str, text: str) -> None:
        for number, line in enumerate(text.splitlines(), 1):
            if not FILE_VERBS.search(line):
                continue
            line_offset = offset_of_line(text, number)
            spans: list[tuple[int, int, int, int, str]] = []
            for match in re.finditer(r"`([^`\n]+)`", line):
                value = match.group(1).strip()
                if not value or (value.startswith(("http://", "https://", "#", "/")) and not value.startswith("./")):
                    continue
                if not self.looks_like_path(value):
                    continue
                start = line_offset + match.start(1)
                end = line_offset + match.end(1)
                if self.covered_by_markdown(path, start, end):
                    continue
                spans.append((start, end, match.start(1), match.end(1), value))
            # Also catch an unbackticked repo-relative path in an instruction,
            # but never reprocess a Markdown link target as a second relation.
            for match in re.finditer(r"(?<![\w.-])(?:\.\.?/|pstack/|scripts/|cursor-team-kit/|harness/|\.cursor/|\.claude/|~/)[A-Za-z0-9_.*${}/.-]+", line):
                value = match.group(0).rstrip(".,;:")
                start = line_offset + match.start()
                end = start + len(value)
                if self.covered_by_markdown(path, start, end) or not self.looks_like_path(value):
                    continue
                spans.append((start, end, match.start(), match.end(), value))
            seen: set[tuple[int, int, str]] = set()
            for start, end, start_col, end_col, value in spans:
                key = (start, end, value)
                if key in seen or value == "SKILL.md":
                    continue
                seen.add(key)
                relation = self.file_reference_relation(line, start_col, end_col)
                assertion = "file_instruction" if relation != "references" else "named_file_reference"
                self.add_path_edge(path, value, relation, number, assertion_kind=assertion, column_start=start_col + 1, column_end=end_col + 1)

    def file_reference_relation(self, line: str, start_col: int, end_col: int) -> str:
        """Use only a nearby governing verb, not any verb elsewhere on a line."""
        prefix = line[max(0, start_col - 120):start_col]
        prefix = re.sub(r"[`*_~>\[\]()]", " ", prefix)
        # Allow a short instruction phrase such as "read and follow" or
        # "write your model choices to", while leaving descriptive mentions as
        # references.  In particular, "read-only question" is not a read edge.
        if re.search(r"\b(read|follow|open|load|fetch|download)\b(?!-)(?:\s+[\w'-]+){0,5}\s*$", prefix, re.I):
            return "reads"
        if re.search(r"\b(write|create|generate|copy|output|save|produce|emit)\b(?!-)(?:\s+[\w'-]+){0,7}\s*(?:to|into|at)?\s*$", prefix, re.I):
            return "generates"
        if re.search(r"\b(validate|check|test|verify)\b(?!-)(?:\s+[\w'-]+){0,4}\s*$", prefix, re.I):
            return "validates"
        if re.search(r"\b(run|execute|invoke|spawn|delegate|route|apply|use|pick|ask|type|install)\b(?!-)(?:\s+[\w'-]+){0,4}\s*$", prefix, re.I):
            return "invokes"
        return "references"

    def looks_like_path(self, value: str) -> bool:
        if not value or any(c in value for c in (" ", "|", "=>")):
            return False
        if value.startswith(("http://", "https://", "mailto:", "#")):
            return False
        if value.startswith(("./", "../", "~/", "$HOME/", "/tmp/", ".cursor/", ".claude/", "pstack/", "scripts/", "cursor-team-kit/", "harness/")):
            return True
        if "/" in value and re.search(r"\.(?:md|json|jsonl|yaml|yml|ts|tsx|js|mjs|sh|png|jpg|jpeg|lock|tsv|lean|tla|cfg|mmd|dot|out|exit|java)$", value):
            return True
        return value in {"package.json", "bun.lock", "tsconfig.json", "plugin.json", "README.md", "LICENSE", "SKILL.md", "lean-toolchain", "lakefile.lean", "lakefile.toml", "report.md", "chart.mmd", "facts.json", "proof.mmd", "lemmas.mmd", "configuration.example.yaml"}

    def extract_urls(self, path: str, text: str) -> None:
        # Generated expected-output files are data, not declarations to follow.
        if path.endswith((".out", ".exit")) or "/test/corpus/" in path or "/test/lean-corpus/" in path:
            return
        for number, line in enumerate(text.splitlines(), 1):
            line_start = offset_of_line(text, number)
            for match in re.finditer(r"https?://[^\s\]\)<>\"'`]+", line):
                start = line_start + match.start()
                end = line_start + match.end()
                if (start, end) in self.url_spans[path] or self.covered_by_markdown(path, start, end):
                    continue
                raw = match.group(0).rstrip(".,;:")
                actual_end = start + len(raw)
                self.url_spans[path].add((start, actual_end))
                computed = any(token in raw for token in ("${", "{owner}", "{repo}", "{number}", "<", ">"))
                retrieval = bool(re.search(r"fetch|download|request|webhook|api2\.cursor|install\.sh|releases/download|tla2tools|https?://127\.0\.0\.1", line, re.I))
                relation = "invokes" if re.search(r"webhook|curl|POST", line, re.I) else "reads" if retrieval else "links_to"
                assertion = "computed_external_reference" if computed else "external_reference"
                if computed:
                    target = self.ensure_computed(raw, path, number, "url")
                    self.add_edge(path, relation, target, "computed_unresolved", raw, number, number, assertion, match.start() + 1, match.end() + 1, computed_expression=raw)
                else:
                    target = self.ensure_external("url", raw)
                    self.add_edge(path, relation, target, "external_boundary", raw, number, number, assertion, match.start() + 1, match.end() + 1, target_path=raw)

    def extract_code(self, path: str, text: str) -> None:
        mask = mask_non_code(text)
        # Static import/export declarations.  Anchoring at a line start avoids
        # treating Lean source strings inside tests as TypeScript imports.
        patterns = [
            re.compile(r"(?m)^[ \t]*(?:import|export)\b[^;]*?\bfrom\s*[\"'](?P<spec>[^\"']+)[\"'][^;]*;"),
            re.compile(r"(?m)^[ \t]*import\s*[\"'](?P<spec>[^\"']+)[\"']\s*;"),
            re.compile(r"(?<![\w$])(?:import|require)\s*\(\s*[\"'](?P<spec>[^\"']+)[\"']\s*\)"),
        ]
        seen: set[tuple[int, int, str]] = set()
        for pattern in patterns:
            # Match the original text so quoted specifiers remain available;
            # the mask is used only to reject matches inside comments/strings.
            for match in pattern.finditer(text):
                if not mask[match.start():match.end()].strip():
                    continue
                first_code = next((c for c in mask[match.start():match.end()] if not c.isspace()), "")
                if not first_code or first_code != text[match.start() + next(i for i, c in enumerate(text[match.start():match.end()]) if not c.isspace())]:
                    continue
                original = text[match.start():match.end()]
                spec_match = re.search(r"[\"'](?P<spec>[^\"']+)[\"']", original)
                if not spec_match:
                    continue
                spec = spec_match.group("spec")
                key = (match.start(), match.end(), spec)
                if key in seen:
                    continue
                seen.add(key)
                line_start, col = line_col(text, match.start())
                line_end, _ = line_col(text, max(match.start(), match.end() - 1))
                self.add_import(path, spec, line_start, line_end, col, col + (match.end() - match.start()), "dynamic_import" if "import(" in original.replace(" ", "") else "static_import")
        # Dynamic import/require expressions without a literal are computed
        # targets, not silently ignored.
        for match in re.finditer(r"(?<![\w$])import\s*\((?P<expr>[^)]*)\)", mask):
            original = text[match.start():match.end()]
            if re.search(r"[\"']", original):
                continue
            expr = match.group("expr").strip()
            if not expr:
                continue
            line, col = line_col(text, match.start())
            target = self.ensure_computed(expr, path, line, "module")
            self.add_edge(path, "imports", target, "computed_unresolved", original, line, line, "dynamic_import", col + 1, col + len(original), computed_expression=expr)
        self.extract_fs_calls(path, text, mask)
        self.extract_process_calls(path, text, mask)
        # Shebang interpreter is an executable boundary.
        if text.startswith("#!"):
            first = text.splitlines()[0]
            match = re.search(r"/env\s+([A-Za-z0-9_.-]+)", first)
            if match:
                target = self.ensure_external("executable", match.group(1))
                self.add_edge(path, "invokes", target, "external_boundary", first, 1, 1, "executable_declaration", 1, len(first) + 1)

    def add_import(self, path: str, spec: str, line_start: int, line_end: int, col: int, col_end: int, assertion: str) -> None:
        if spec.startswith("node:"):
            target = self.ensure_external("module", spec)
            self.add_edge(path, "imports", target, "external_boundary", spec, line_start, line_end, assertion, col, col_end, target_path=spec)
            return
        if not spec.startswith("."):
            target = self.ensure_external("package", spec)
            self.add_edge(path, "imports", target, "external_boundary", spec, line_start, line_end, assertion, col, col_end, target_path=spec)
            return
        base = posixpath.dirname(path)
        candidates = [spec] + [spec + ext for ext in (".ts", ".tsx", ".js", ".mjs", ".json")] + [spec + "/index.ts", spec + "/index.js"]
        found = None
        for candidate in candidates:
            resolved = posixpath.normpath(posixpath.join(base, candidate))
            if resolved in self.blob_meta or resolved in self.records:
                found = resolved
                break
        if found:
            self.ensure_file(found)
            self.add_resolved_path(path, found, "imports", spec, line_start, line_end, assertion, col, col_end)
        else:
            target = self.ensure_unresolved(spec, "relative import has no matching file in the pinned tree (it may be generated at runtime)")
            self.add_edge(path, "imports", target, "unresolved", spec, line_start, line_end, assertion, col, col_end, target_path=spec)

    def extract_fs_calls(self, path: str, text: str, mask: str) -> None:
        names = ["readFileSync", "writeFileSync", "readFile", "writeFile", "existsSync", "statSync", "readdirSync", "copyFileSync", "cpSync", "renameSync", "openSync"]
        seen: set[tuple[int, int]] = set()
        for name in names:
            for match in re.finditer(r"\b" + re.escape(name) + r"\s*\(", mask):
                if (match.start(), match.end()) in seen:
                    continue
                seen.add((match.start(), match.end()))
                open_paren = mask.find("(", match.start(), match.end())
                expr, arg_start, arg_end = first_argument(text, open_paren)
                if not expr:
                    continue
                line_start, col = line_col(text, match.start())
                line_end, _ = line_col(text, max(match.start(), arg_end))
                relation = "generates" if name in {"writeFileSync", "writeFile", "cpSync", "renameSync"} else "reads"
                if name == "openSync" and re.search(r"[\"'](?:w|a|r\+|w\+|a\+)", text[arg_end:arg_end + 30]):
                    relation = "generates"
                static = self.eval_static_path(expr, path)
                if static is not None:
                    ref, resolved_path = static
                    normalized = posixpath.normpath(resolved_path)
                    if normalized in self.blob_meta or normalized in self.records or normalized in self.tree_meta:
                        # eval_static_path has already accounted for here,
                        # import.meta.dirname, ROOT, and path.join components.
                        self.add_resolved_path(path, normalized, relation, expr, line_start, line_end, "executable_file_operation", col + 1, col + (arg_end - arg_start))
                    else:
                        self.add_path_edge(path, ref, relation, line_start, line_end, "executable_file_operation", column_start=col + 1, column_end=col + (arg_end - arg_start))
                else:
                    target = self.ensure_computed(expr, path, line_start, "file")
                    self.add_edge(path, relation, target, "computed_unresolved", expr, line_start, line_end, "executable_file_operation", col + 1, col + (arg_end - arg_start), computed_expression=expr)

    def eval_static_path(self, expr: str, source_path: str) -> tuple[str, str] | None:
        expr = expr.strip()
        literal = string_literal(expr)
        if literal is not None:
            return literal, literal
        if expr in {"here", "import.meta.dirname", "import.meta.dir", "path.dirname(fileURLToPath(import.meta.url))"}:
            return posixpath.dirname(source_path), posixpath.dirname(source_path)
        match = re.fullmatch(r"(?:path\.)?(join|resolve)\((.*)\)", expr, re.S)
        if not match:
            return None
        args = split_top_level(match.group(2))
        parts: list[str] = []
        base_known = False
        for arg in args:
            arg = arg.strip()
            literal = string_literal(arg)
            if literal is not None:
                parts.append(literal)
                continue
            if arg in {"here", "import.meta.dirname", "import.meta.dir", "path.dirname(fileURLToPath(import.meta.url))"}:
                parts.append(posixpath.dirname(source_path))
                base_known = True
                continue
            if arg in {"ROOT", "process.cwd()"}:
                parts.append("")
                base_known = True
                continue
            if arg == "PSTACK":
                parts.append("pstack")
                base_known = True
                continue
            return None
        if not base_known and not parts:
            return None
        joined = posixpath.join(*parts) if parts else ""
        if not base_known:
            joined = posixpath.join(posixpath.dirname(source_path), joined)
        return joined, posixpath.normpath(joined)

    def extract_process_calls(self, path: str, text: str, mask: str) -> None:
        names = ["spawnSync", "spawn", "execFileSync", "execFile", "execSync", "exec", "Bun.spawnSync", "Bun.spawn"]
        seen: set[tuple[int, int]] = set()
        for name in names:
            for match in re.finditer(r"(?<![\w$.])" + re.escape(name) + r"\s*\(", mask):
                if (match.start(), match.end()) in seen:
                    continue
                seen.add((match.start(), match.end()))
                open_paren = mask.find("(", match.start(), match.end())
                expr, arg_start, arg_end = first_argument(text, open_paren)
                line_start, col = line_col(text, match.start())
                line_end, _ = line_col(text, max(match.start(), arg_end))
                whole = text[match.start():arg_end]
                # Find the closing parenthesis for string/command extraction.
                close = text.find(")", arg_end)
                if close >= 0:
                    whole = text[match.start():close + 1]
                literal = string_literal(expr)
                if literal:
                    self.add_command(path, literal, line_start, line_end, col + 1, col + (arg_end - arg_start), whole)
                elif "process.execPath" in expr or "process.execPath" in whole:
                    target = self.ensure_external("executable", "node")
                    self.add_edge(path, "invokes", target, "external_boundary", "process.execPath", line_start, line_end, "executable_call", col + 1, col + len(whole))
                elif expr.startswith("[") and "process.execPath" in expr:
                    target = self.ensure_external("executable", "node")
                    self.add_edge(path, "invokes", target, "external_boundary", "process.execPath", line_start, line_end, "executable_call", col + 1, col + len(whole))
                else:
                    target = self.ensure_computed(expr or whole, path, line_start, "command")
                    self.add_edge(path, "invokes", target, "computed_unresolved", expr or whole, line_start, line_end, "executable_call", col + 1, col + len(whole), computed_expression=expr or whole)
                # String literals in the complete call can name an internal
                # script or a second executable (for example java/lake).
                for sm in re.finditer(r"[\"']([^\"'\n]+)[\"']", whole):
                    value = sm.group(1)
                    if value in KNOWN_EXECUTABLES:
                        self.add_command(path, value, line_start, line_end, col + sm.start() + 1, col + sm.end() + 1, whole)
                    elif self.looks_like_path(value) and not value.startswith(("http://", "https://")):
                        self.add_path_edge(path, value, "invokes", line_start, line_end, "executable_call", column_start=col + sm.start() + 1, column_end=col + sm.end() + 1)
                # Static path.join(...) arguments in process calls are actual
                # script/path references even when they are nested in arrays.
                for pm in re.finditer(r"(?:path\.)?(?:join|resolve)\([^)]*\)", whole):
                    static = self.eval_static_path(pm.group(0), path)
                    if static:
                        self.add_path_edge(path, static[0], "invokes", line_start, line_end, "executable_call")

    def add_command(self, path: str, command: str, line_start: int, line_end: int, col: int, col_end: int, whole: str) -> None:
        command = command.strip()
        if not command or any(c in command for c in "\n\r"):
            return
        # If the command itself is a script path, resolve it as an internal
        # invocation; otherwise record the executable boundary.
        if self.looks_like_path(command) or command.endswith((".sh", ".ts", ".mjs", ".js")):
            resolved = self.resolve_existing(path, command)
            if resolved:
                target_path, _ = resolved
                self.ensure_file(target_path)
                self.add_resolved_path(path, target_path, "invokes", command, line_start, line_end, "executable_call", col, col_end)
                return
        name = posixpath.basename(command)
        if name in KNOWN_EXECUTABLES or command in KNOWN_EXECUTABLES:
            target = self.ensure_external("executable", name)
            self.add_edge(path, "invokes", target, "external_boundary", command, line_start, line_end, "executable_call", col, col_end, target_path=command)

    def extract_shell(self, path: str, text: str) -> None:
        for number, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            # Commands in shell source are executable declarations.  Restrict
            # command recognition to command positions/known names to avoid
            # turning every argument into a new dependency.
            masked = mask_shell_line(line)
            for match in re.finditer(r"(?<![\w./-])(" + "|".join(sorted((re.escape(x) for x in KNOWN_EXECUTABLES), key=len, reverse=True)) + r")(?=[\s;|&]|$)", masked):
                name = match.group(1)
                # Skip shell keywords and variable assignments; known external
                # commands remain useful boundaries only at command positions.
                if name in {"if", "then", "else", "fi", "do", "done", "while", "for", "case", "esac", "set", "export", "local", "read", "shift"}:
                    continue
                if not shell_command_position(masked, match.start()):
                    continue
                self.add_command(path, name, number, number, match.start() + 1, match.end() + 1, line)
            for match in re.finditer(r"(?<![\w.-])(?:\.\.?/|~/|\$HOME/|/tmp/|[A-Za-z0-9_.-]+/)[A-Za-z0-9_.*${}/.-]+", line):
                value = match.group(0).rstrip(".,;:\"'")
                if self.looks_like_path(value):
                    relation = "generates" if re.search(r">>>?\s*$", line) else "reads"
                    self.add_path_edge(path, value, relation, number, assertion_kind="shell_file_reference", column_start=match.start() + 1, column_end=match.end() + 1)

    def extract_json(self, path: str, text: str) -> None:
        try:
            data = json.loads(text)
        except Exception:
            return
        lines = text.splitlines()
        if isinstance(data, dict):
            for key in ("logo", "skills", "agents"):
                value = data.get(key)
                if isinstance(value, str):
                    line = next((i for i, l in enumerate(lines, 1) if f'"{key}"' in l), 1)
                    relation = "reads" if key == "logo" else "declares"
                    self.add_path_edge(path, value, relation, line, assertion_kind="plugin_declaration")
            for section in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
                values = data.get(section)
                if isinstance(values, dict):
                    for name, version in values.items():
                        line = next((i for i, l in enumerate(lines, 1) if f'"{name}"' in l and str(version) in l), 1)
                        target = self.ensure_external("package", f"{name}@{version}")
                        self.add_edge(path, "declares", target, "external_boundary", f"{name}@{version}", line, line, "package_declaration", target_path=f"{name}@{version}", extra={"dependency_kind": "package"})
            scripts = data.get("scripts")
            if isinstance(scripts, dict):
                for name, command in scripts.items():
                    if not isinstance(command, str):
                        continue
                    line = next((i for i, l in enumerate(lines, 1) if f'"{name}"' in l and command in l), 1)
                    for match in re.finditer(r"(?<![\w./-])(" + "|".join(sorted((re.escape(x) for x in KNOWN_EXECUTABLES), key=len, reverse=True)) + r")(?=[\s;|&]|$)", command):
                        self.add_command(path, match.group(1), line, line, 1, len(command) + 1, command)
                    for match in re.finditer(r"(?:\.\.?/|[A-Za-z0-9_.-]+/)[A-Za-z0-9_.*${}/.-]+", command):
                        value = match.group(0).rstrip(".,;:\"'")
                        if self.looks_like_path(value):
                            self.add_path_edge(path, value, "invokes", line, assertion_kind="package_script", column_start=match.start() + 1, column_end=match.end() + 1)

    def extract_yaml(self, path: str, text: str) -> None:
        for number, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("uses:"):
                value = stripped.split(":", 1)[1].strip().strip("\"'")
                if value:
                    target = self.ensure_external("action", value)
                    self.add_edge(path, "invokes", target, "external_boundary", value, number, number, "ci_action", target_path=value)
            if stripped.startswith("run:"):
                command = stripped.split(":", 1)[1].strip().strip("\"'")
                for match in re.finditer(r"(?<![\w./-])(" + "|".join(sorted((re.escape(x) for x in KNOWN_EXECUTABLES), key=len, reverse=True)) + r")(?=[\s;|&]|$)", command):
                    self.add_command(path, match.group(1), number, number, match.start() + 1, match.end() + 1, command)
                for match in re.finditer(r"(?:\.\.?/|[A-Za-z0-9_.-]+/)[A-Za-z0-9_.*${}/.-]+", command):
                    value = match.group(0).rstrip(".,;:\"'")
                    if self.looks_like_path(value):
                        self.add_path_edge(path, value, "invokes", number, assertion_kind="ci_command", column_start=match.start() + 1, column_end=match.end() + 1)
            # Trigger paths are references to pinned paths/globs, not runtime
            # validation edges.  Direct paths are resolved; globs get a computed
            # node with the pattern and its expansion status.
            if re.match(r"^\s*-\s+[\"']?", line) and not stripped.startswith("- uses:"):
                value = stripped[1:].strip().strip("\"'")
                if self.looks_like_path(value) or value.startswith(("schemas/", "pstack/", "harness/", "scripts/", ".cursor-plugin/", ".claude-plugin/", ".github/")):
                    self.add_path_edge(path, value, "references", number, assertion_kind="ci_trigger_path", expand_glob=False)
            # Configuration paths such as map_path and feature_map_path are
            # user-repository outputs, not upstream files.
            if re.match(r"^\s*[A-Za-z_][A-Za-z0-9_]*:\s*", line):
                value = line.split(":", 1)[1].strip().strip("\"'")
                if value.startswith((".cursor/", ".claude/", "~/", "$HOME/")):
                    self.add_path_edge(path, value, "generates", number, assertion_kind="configuration_output")

    def extract_java(self, path: str, text: str) -> None:
        for number, line in enumerate(text.splitlines(), 1):
            match = re.match(r"\s*import\s+(?:static\s+)?([A-Za-z0-9_.]+)", line)
            if match:
                target = self.ensure_external("module", match.group(1))
                self.add_edge(path, "imports", target, "external_boundary", match.group(1), number, number, "static_import", target_path=match.group(1))

    def extract_lean(self, path: str, text: str) -> None:
        for number, line in enumerate(text.splitlines(), 1):
            match = re.match(r"\s*import\s+([A-Za-z0-9_.]+)", line)
            if match:
                target = self.ensure_external("module", match.group(1))
                self.add_edge(path, "imports", target, "external_boundary", match.group(1), number, number, "static_import", target_path=match.group(1))

    def extract_tla(self, path: str, text: str) -> None:
        for number, line in enumerate(text.splitlines(), 1):
            match = re.match(r"\s*(?:EXTENDS|INSTANCE)\s+([A-Za-z0-9_.]+)", line)
            if match:
                target = self.ensure_external("module", match.group(1))
                self.add_edge(path, "imports", target, "external_boundary", match.group(1), number, number, "static_import", target_path=match.group(1))

    def extract_validation_utility(self, path: str, text: str) -> None:
        # These edges are explicit source declarations in the two adjacent
        # utilities.  They make the candidate's confirmed disposition useful to
        # Pass 02 without inferring behavior from its filename.
        if path == "scripts/generate-pstack-harness-trees.mjs":
            manual = [
                (8, "pstack", "tree", "declares", "PSTACK input root"),
                (9, "pstack/skills", "tree", "reads", "SKILLS input"),
                (11, "harness/pstack", "tree", "generates", "OUT generated tree"),
                (13, "pstack/docs/harness/claude-code.md", "file", "reads", "ADAPTER input"),
                (14, "pstack/docs/guide", "tree", "reads", "GUIDE input"),
                (15, "pstack/plugin.json", "file", "reads", "manifest source"),
                (120, "pstack/skills", "tree", "reads", "copies skills"),
                (122, "pstack/agents", "tree", "reads", "copies agents"),
                (123, "pstack/docs/guide", "tree", "reads", "copies guide"),
                (124, "pstack/docs/harness/claude-code.md", "file", "reads", "copies adapter"),
                (125, "pstack/README.md", "file", "reads", "copies README"),
                (136, "pstack/LICENSE", "file", "reads", "copies license"),
                (137, "pstack/plugin.json", "file", "reads", "copies manifest"),
                (154, "harness/pstack/README.md", "file", "generates", "generated harness README"),
                (157, "harness/pstack/claude-code", "tree", "generates", "generated Claude tree"),
                (168, "harness/pstack", "tree", "reads", "check generated tree"),
            ]
            for line, target_path, kind, relation, label in manual:
                if kind == "tree":
                    if not self.ensure_tree(target_path):
                        continue
                    target = "tree:" + target_path
                else:
                    self.ensure_file(target_path)
                    target = self.ensure_file_node(target_path)
                self.add_edge(path, relation, target, "resolved", label, line, line, "source_declaration", target_path=target_path)
            # The command constant is an executable instruction in the generated
            # README template, and the script itself is a confirmed candidate.
            self.add_path_edge(path, "scripts/generate-pstack-harness-trees.mjs", "invokes", 16, assertion_kind="executable_instruction", base="")
            self.add_edge(path, "invokes", self.ensure_external("executable", "node"), "external_boundary", "node scripts/generate-pstack-harness-trees.mjs", 16, 16, "executable_instruction")
        else:
            manual = [
                (12, "pstack", "tree", "reads", "PSTACK input root"),
                (14, "pstack/skills/setup-pstack/SKILL.md", "file", "reads", "SETUP input"),
                (37, "pstack/skills", "tree", "reads", "skills enumeration"),
                (40, "pstack/skills/poteto-mode/playbooks", "tree", "reads", "playbooks enumeration"),
                (41, "pstack/agents", "tree", "reads", "agents enumeration"),
                (42, "cursor-team-kit/skills", "tree", "reads", "team kit enumeration"),
                (43, "pstack/README.md", "file", "reads", "documentation inventory"),
                (44, "pstack/docs/guide", "tree", "reads", "guide enumeration"),
            ]
            for line, target_path, kind, relation, label in manual:
                if kind == "tree":
                    if not self.ensure_tree(target_path):
                        continue
                    target = "tree:" + target_path
                else:
                    self.ensure_file(target_path)
                    target = self.ensure_file_node(target_path)
                self.add_edge(path, relation, target, "resolved", label, line, line, "source_declaration", target_path=target_path)
            # The loops at lines 127-135 explicitly validate README links for
            # every enumerated skill, playbook, and agent.  Expand the finite
            # pinned enumerations while retaining the computed expression.
            for line, expression, paths in [
                (128, "skills/${skill}/SKILL.md", list(self.skill_paths.values())),
                (131, "skills/poteto-mode/playbooks/${playbook}.md", sorted(p for p in self.canonical if p.startswith("pstack/skills/poteto-mode/playbooks/") and p.endswith(".md"))),
                (134, "agents/${agent}.md", list(self.agent_paths.values())),
            ]:
                for target_path in paths:
                    self.ensure_file(target_path)
                    self.add_edge(path, "validates", self.ensure_file_node(target_path), "resolved_glob", expression, line, line, "validation_rule", target_path=target_path, computed_expression=expression, extra={"enumeration":"pinned_tree"})

    # ---- candidate dispositions and artifact serialization ---------------------
    def generator_evidence(self, line: int = 120) -> str:
        path = "scripts/generate-pstack-harness-trees.mjs"
        if path not in self.inspection_evidence:
            self.inspect(path)
        # Use a source observation at the generator's copy/render declaration,
        # rather than merely citing its inventory record.
        return self.add_evidence(path, line, line, {"disposition_basis": "generated harness copy declaration", "relation": "generates", "target_id": "tree:harness/pstack"}, record_type="source_observation", prefix="ev-candidate")

    def disposition_candidates(self) -> None:
        gen_path = "scripts/generate-pstack-harness-trees.mjs"
        gen_ev = self.generator_evidence(120)
        for path in self.candidates:
            self.inspect(path)
            entry = self.inspections[path]
            disposition = "confirmed"
            basis = ""
            counterpart = None
            evidence = [self.inspection_evidence[path]]
            if path.startswith("harness/"):
                if path == "harness/pstack/README.md":
                    basis = "Generated wrapper README declared by scripts/generate-pstack-harness-trees.mjs lines 19-26 and 154."
                    evidence.append(self.add_evidence(gen_path, 154, 154, {"disposition_basis": basis}, record_type="source_observation", prefix="ev-candidate"))
                else:
                    rel = path[len("harness/pstack/claude-code/"):] if path.startswith("harness/pstack/claude-code/") else None
                    if path == "harness/pstack/claude-code/.claude-plugin/plugin.json":
                        counterpart = "pstack/plugin.json"
                        basis = "Generated manifest copy: the generator maps pstack/plugin.json to both manifest output names (lines 15 and 137)."
                        evidence.append(self.add_evidence(gen_path, 137, 137, {"disposition_basis": basis, "canonical_counterpart": counterpart}, record_type="source_observation", prefix="ev-candidate"))
                    elif rel is not None and "pstack/" + rel in self.canonical:
                        counterpart = "pstack/" + rel
                        same = self.bytes.get(path) == self.bytes.get(counterpart)
                        basis = ("Byte-identical generated copy of " + counterpart + "; generator copy/render declarations at lines 118-157.") if same else ("Generated adapter/link-rewritten copy of " + counterpart + "; generator copy/render declarations at lines 118-157.")
                        evidence.append(gen_ev)
                    else:
                        disposition = "unresolved"
                        basis = "Harness path has no declared canonical counterpart in the vendored inventory."
                entry["canonical_counterpart"] = counterpart
            elif path == ".github/workflows/validate-plugins.yml":
                basis = "Confirmed CI validation adapter: lines 28-38 invoke plugin validation, generated-tree checking, and P-Stack script tests."
                evidence.append(self.add_evidence(path, 28, 38, {"disposition_basis": basis}, record_type="source_observation", prefix="ev-candidate"))
            elif path in {"scripts/generate-pstack-harness-trees.mjs", "scripts/check-pstack-docs.mjs"}:
                basis = "Confirmed validation/generation utility: its source enumerates and checks the canonical P-Stack docs, skills, playbooks, agents, or generated harness tree."
                evidence.append(self.add_evidence(path, 1, min(20, len(self.texts.get(path, "").splitlines())), {"disposition_basis": basis}, record_type="source_observation", prefix="ev-candidate"))
            elif path in self.teamkit_paths.values():
                basis = "Confirmed cursor-team-kit skill referenced by canonical P-Stack docs (README lines 265-269 and skill/playbook routing references)."
                evidence.append(self.add_evidence(path, 1, 3, {"disposition_basis": basis}, record_type="source_observation", prefix="ev-candidate"))
            else:
                disposition = "unresolved"
                basis = "No canonical or generated-source relationship was established during static inspection."
            entry.update({
                "disposition": disposition, "basis": basis,
                "evidence_ids": sorted(set(evidence)),
                "node_id": self.ensure_file_node(path),
            })
            self.nodes[self.ensure_file_node(path)]["disposition"] = disposition

    def add_additional_from_edges(self) -> None:
        # The vendor manifest contains a license outside the 636-candidate
        # inventory.  It has no outgoing edge, but is still an additional
        # inspected target and must not disappear from the ledger.
        for node_id, node in self.nodes.items():
            if node["node_type"] != "file" or node.get("scope") not in {"additional_vendored", "additional_upstream"} or node_id in self.additional:
                continue
            path = node["path"]
            inspection = self.inspections.get(path, {})
            self.additional[node_id] = {
                "target_id": node_id, "kind": "file", "path": path,
                "disposition": "confirmed" if inspection.get("readable") else "unresolved",
                "inspection_result": inspection.get("inspection_result", "unreadable"),
                "basis": "Declared by UPSTREAM_VENDOR_MANIFEST.json outside the canonical and adjacent-candidate inventories; source bytes and Git blob identity inspected." if node.get("scope") == "additional_vendored" else "Referenced upstream blob inspected separately from the canonical and adjacent-candidate inventories.",
                "evidence_ids": inspection.get("evidence_ids", []),
                "resolution": "resolved" if inspection.get("readable") else "unresolved_access",
            }
        for edge in self.edges:
            target = edge["target"]
            if target in self.additional:
                continue
            node = self.nodes[target]
            if node["node_type"] == "file" and node.get("scope") in {"canonical", "adjacent_candidate"}:
                continue
            if node["node_type"] == "tree" and node.get("scope") == "canonical_tree":
                continue
            self.additional[target] = {
                "target_id": target, "kind": node["node_type"],
                "path": node.get("path") or node.get("url") or node.get("package") or node.get("command") or node.get("expression") or node.get("reference"),
                "disposition": "confirmed" if edge["resolution"] in {"resolved", "resolved_glob", "external_boundary", "pattern_retained"} else "unresolved",
                "inspection_result": self.inspections.get(node.get("path", ""), {}).get("inspection_result", "boundary_or_computed_record"),
                "basis": f"Observed at {edge['origin']['path']}:{edge['origin']['line_range']} with resolution {edge['resolution']}.",
                "evidence_ids": edge["evidence_ids"],
                "resolution": edge["resolution"],
            }

    def artifact_manifest(self) -> dict:
        files = {}
        inspected = 0
        binary = 0
        unreadable = 0
        for path in sorted(self.canonical):
            rec = self.records[path]
            inspection = self.inspections.get(path, {})
            if inspection.get("readable"):
                inspected += 1
            if inspection.get("content_type") == "binary":
                binary += 1
            if inspection.get("inspection_result") == "unreadable":
                unreadable += 1
            files[path] = {
                "path": path, "mode": rec["mode"], "size": rec["size"],
                "git_blob_sha1": rec["git_blob_sha1"],
                "snapshot_path": f"upstream/source/{path}",
                "access": self.access.get(path), "content_type": self.content_types.get(path),
                "inspection_result": inspection.get("inspection_result", "unreadable"),
            }
        snapshot_paths = set()
        for root, dirs, names in os.walk(SNAPSHOT_ROOT):
            for name in names:
                full = Path(root) / name
                snapshot_paths.add(full.relative_to(SNAPSHOT_ROOT).as_posix())
        expected_snapshot = set(self.vendored_paths)
        snapshot_missing = sorted(expected_snapshot - snapshot_paths)
        snapshot_extra = sorted(snapshot_paths - expected_snapshot)
        snapshot_mismatch = []
        for path in sorted(expected_snapshot & snapshot_paths):
            if path not in self.bytes:
                continue
            rec = self.records[path]
            data = self.bytes[path]
            if len(data) != rec["size"] or sha1_blob(data) != rec["git_blob_sha1"]:
                snapshot_mismatch.append({"path": path, "expected_size": rec["size"], "actual_size": len(data), "expected_blob": rec["git_blob_sha1"], "actual_blob": sha1_blob(data)})
        return {
            "schema_version": "1.0", "agent_id": AGENT_ID,
            "research": {
                "requested_baseline_commit": REQUESTED_RESEARCH_SHA,
                "direct_requested_baseline_commit": REQUESTED_RESEARCH_SHA,
                "prompt_file_baseline_commit": "2c0f569f0ca6ccea09c038faf6a7cb09dbcc49cb",
                "snapshot_checkout_commit": SNAPSHOT_RESEARCH_SHA,
                "note": "The direct commissioning pin is f3f15; prompts/PASS-01.md names 2c0f; the self-contained snapshot is checked out at 52ede45. These are recorded separately rather than conflated.",
            },
            "upstream": {"repository": UPSTREAM_REPO, "commit": self.upstream_sha, "pstack_tree": self.pstack_tree_sha},
            "source_root": "upstream/source",
            "canonical_count": len(files), "total_bytes": sum(x["size"] for x in files.values()),
            "files": files,
            "reconciliation": {
                **self.reconciliation,
                "snapshot": {
                    "expected_count": len(expected_snapshot), "actual_count": len(snapshot_paths),
                    "missing": snapshot_missing, "extra": snapshot_extra,
                    "duplicates": [], "mismatched": snapshot_mismatch,
                },
                "inspected_count": inspected, "binary_count": binary, "unreadable_count": unreadable,
                "text_count": inspected - binary,
            },
        }

    def artifact_graph(self) -> dict:
        # Stable ordering makes diffs reviewable and IDs independent of dict
        # insertion order during extraction.
        nodes = {key: self.nodes[key] for key in sorted(self.nodes)}
        edges = sorted(self.edges, key=lambda e: (e["source"], e["relation"], e["target"], e["origin"]["path"], e["origin"]["line_start"] or 0, e["reference"]))
        for index, edge in enumerate(edges, 1):
            edge["sequence"] = index
            edge["evidence_ids"] = sorted(set(edge["evidence_ids"]))
            edge["references"] = sorted(set(edge.get("references", [edge["reference"]])))
            edge["assertion_kinds"] = sorted(set(edge.get("assertion_kinds", [edge["assertion_kind"]])))
        return {
            "schema_version": "1.0", "agent_id": AGENT_ID,
            "upstream": {"repository": UPSTREAM_REPO, "commit": self.upstream_sha, "pstack_tree": self.pstack_tree_sha},
            "node_id_scheme": "file:<upstream-path>, tree:<upstream-directory>, external:<kind>:<stable-hash-or-name>, capability:<name>, computed:<kind>:<stable-hash>, unresolved:<stable-hash>",
            "graph_scope": "All 643 canonical files and all 636 adjacent candidates have stable file nodes. Outgoing edges are extracted from canonical files and the six non-harness adjacent utilities; generated harness copies are dispositioned but not duplicated as implementations. Additional upstream blobs are fetched and traced when referenced.",
            "relation_vocabulary": RELATIONS, "resolution_vocabulary": RESOLUTIONS,
            "nodes": nodes, "edges": edges,
            "counts": {"nodes": len(nodes), "edges": len(edges), "canonical_file_nodes": sum(1 for n in nodes.values() if n.get("canonical")), "adjacent_candidate_nodes": sum(1 for n in nodes.values() if n.get("adjacent_candidate")), "external_or_boundary_nodes": sum(1 for n in nodes.values() if n["node_type"] in {"external", "capability"}), "computed_nodes": sum(1 for n in nodes.values() if n["node_type"] == "computed"), "unresolved_nodes": sum(1 for n in nodes.values() if n["node_type"] == "unresolved")},
        }

    def artifact_ledger(self) -> dict:
        canonical_ledger = {}
        for path in sorted(self.canonical):
            entry = dict(self.inspections.get(path, {"path": path, "inspection_result": "unreadable", "readable": False, "edge_count": 0, "evidence_ids": []}))
            outgoing = sorted(e["id"] for e in self.edges if e["source"] == self.ensure_file_node(path))
            entry["outgoing_edge_ids"] = outgoing
            entry["node_id"] = self.ensure_file_node(path)
            if not outgoing and entry.get("zero_edge_basis") is None:
                entry["zero_edge_basis"] = "Inspected; no explicit static reference was extracted. This is not a claim that the file has no runtime behavior."
            canonical_ledger[path] = entry
        candidate_ledger = {}
        for path in sorted(self.candidates):
            candidate_ledger[path] = dict(self.inspections[path])
            candidate_ledger[path]["node_id"] = self.ensure_file_node(path)
        additional = [self.additional[key] for key in sorted(self.additional)]
        unresolved = [a for a in additional if a.get("resolution") in {"unresolved", "unresolved_access", "computed_unresolved"} or (a.get("disposition") == "unresolved" and a.get("resolution") != "pattern_retained")]
        return {
            "schema_version": "1.0", "agent_id": AGENT_ID,
            "canonical_count": len(canonical_ledger),
            "inspected_count": sum(1 for x in canonical_ledger.values() if x.get("readable")),
            "binary_count": sum(1 for x in canonical_ledger.values() if x.get("content_type") == "binary"),
            "unreadable_count": sum(1 for x in canonical_ledger.values() if x.get("inspection_result") == "unreadable"),
            "zero_edge_count": sum(1 for x in canonical_ledger.values() if x.get("edge_count") == 0),
            "canonical_files": canonical_ledger,
            "adjacent_candidate_count": len(candidate_ledger),
            "adjacent_disposition_counts": dict(collections.Counter(x["disposition"] for x in candidate_ledger.values())),
            "adjacent_candidates": candidate_ledger,
            "additional_targets": additional,
            "additional_target_count": len(additional),
            "unresolved_or_computed_targets": unresolved,
            "unresolved_or_computed_target_count": len(unresolved),
            "inspection_method": "Every canonical and adjacent candidate was read as bytes and Git-blob hashed. Text was UTF-8 decoded for static extraction; binary assets were identity-checked without text extraction. Additional upstream blobs were fetched through the pinned Git API when referenced.",
        }

    def write_artifacts(self) -> None:
        self.disposition_candidates()
        self.add_additional_from_edges()
        manifest = self.artifact_manifest()
        graph = self.artifact_graph()
        ledger = self.artifact_ledger()
        # Attach candidate dispositions to graph nodes after the ledger pass.
        for path, entry in ledger["adjacent_candidates"].items():
            self.nodes[self.ensure_file_node(path)]["disposition"] = entry["disposition"]
        graph = self.artifact_graph()
        for name, data in (("SOURCE_MANIFEST.json", manifest), ("DEPENDENCY_GRAPH.json", graph), ("COVERAGE_LEDGER.json", ledger)):
            (PASS_DIR / name).write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
        with (PASS_DIR / "EVIDENCE.jsonl").open("w", encoding="utf-8") as handle:
            for record in sorted(self.evidence, key=lambda r: r["id"]):
                handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        summary = {
            "generated_at": self.generated_at,
            "canonical_files": len(manifest["files"]),
            "canonical_inspected": manifest["reconciliation"]["inspected_count"],
            "adjacent_candidates": len(self.candidates),
            "graph_nodes": len(graph["nodes"]), "graph_edges": len(graph["edges"]),
            "evidence_records": len(self.evidence),
            "additional_targets": len(ledger["additional_targets"]),
            "unresolved_or_computed_targets": ledger["unresolved_or_computed_target_count"],
            "tree_status": self.tree_status,
            "fetch_errors": self.fetch_errors,
        }
        print(json.dumps(summary, indent=2, sort_keys=True))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch-tree", action="store_true", help="Read the pinned recursive tree and referenced upstream blobs from the GitHub API")
    parser.add_argument("--timestamp", help="ISO timestamp for generated_at (defaults to current UTC)")
    args = parser.parse_args()
    if not INVENTORY_PATH.exists():
        print(f"inventory not found: {INVENTORY_PATH}", file=sys.stderr)
        return 2
    research = Research(args)
    research.process()
    research.write_artifacts()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
