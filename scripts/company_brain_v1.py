#!/usr/bin/env python3
"""Company Brain V1: validate, lint, and bundle two-file FACTS/SOURCES brains.

Trusted single-operator local workspace: we reject obvious direct-file
symlinks and obvious secret values, and do not defend kernel races,
ancestor swaps, hardlinks, or malicious concurrent writers. No network.
"""
import argparse
import hashlib
import json
import re
import sys
from datetime import date
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = REPO_ROOT / "schemas" / "company-brain-v1.schema.json"
SECRET_KEY_RE = re.compile(
    r"(pass(word)?|secret|token|api[_-]?key|private[_-]?key|credential|bearer)", re.I)
SECRET_VALUE_RES = [re.compile(p) for p in (
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----", r"\bghp_[A-Za-z0-9]{20,}",
    r"\bsk-[A-Za-z0-9]{20,}", r"\bAKIA[0-9A-Z]{16}\b",
    r"\bxox[baprs]-[A-Za-z0-9-]{10,}", r"\bya29\.[A-Za-z0-9_-]{10,}")]


class _Loader(yaml.SafeLoader):
    """Duplicate-key-safe, timestamp-preserving (dates stay strings) loader."""


def _no_dup(loader, node, deep=False):
    seen = set()
    for key_node, _ in node.value:
        key = key_node.value if isinstance(key_node, yaml.ScalarNode) else str(key_node)
        if key in seen:
            raise ValueError(f"duplicate key {key!r} near line {node.start_mark.line + 1}")
        seen.add(key)
    return yaml.SafeLoader.construct_mapping(loader, node, deep)


_Loader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _no_dup)
_Loader.yaml_implicit_resolvers = {
    key: [(tag, regexp) for tag, regexp in resolvers if tag != "tag:yaml.org,2002:timestamp"]
    for key, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()}


def parse_date(text):
    try:
        return date.fromisoformat(str(text))
    except (TypeError, ValueError):
        return None


def scan_secrets(doc, where, errors):
    """Walk the document; flag secret-like keys/values without echoing values."""
    def walk(node, path):
        if isinstance(node, dict):
            for key, value in node.items():
                if SECRET_KEY_RE.search(str(key)):
                    errors.append(f"{where}: secret-like key at {path}.{key} (value not shown)")
                walk(value, f"{path}.{key}")
        elif isinstance(node, list):
            for i, item in enumerate(node):
                walk(item, f"{path}[{i}]")
        elif isinstance(node, str):
            for pattern in SECRET_VALUE_RES:
                if pattern.search(node):
                    errors.append(f"{where}: secret-like value at {path} (value not shown)")
                    return

    walk(doc, "$")


def load_brain_file(path, errors):
    """Load one brain YAML file, rejecting direct symlink inputs."""
    if path.is_symlink():
        errors.append(f"{path.name}: is a symlink; refusing to read")
        return None
    try:
        text = path.read_text(encoding="utf-8")
        return yaml.load(text, Loader=_Loader)
    except (OSError, yaml.YAMLError, ValueError) as exc:
        errors.append(f"{path.name}: failed to parse ({exc})")
        return None


def structural_check(facts, sources, errors):
    validator = Draft202012Validator(json.loads(SCHEMA_PATH.read_text(encoding="utf-8")))
    bundle = {"facts_document": facts, "sources_document": sources}
    for err in sorted(validator.iter_errors(bundle), key=lambda e: list(e.absolute_path)):
        loc = "/".join(str(p) for p in err.absolute_path) or "<root>"
        errors.append(f"schema: {loc}: {err.message}")


def fact_date(fact):
    return parse_date(fact.get("as_of")) or parse_date(fact.get("observed_at"))


def check_date(where, value, as_of, errors):
    """Validate one date field: real calendar date, not later than as-of."""
    when = parse_date(value)
    if when is None:
        errors.append(f"{where}: invalid date {value!r}")
    elif as_of and when > as_of:
        errors.append(f"{where}: date {when.isoformat()} is later than as-of {as_of.isoformat()}")
    return when


def semantic_checks(facts, sources, as_of, errors, warnings):
    scope = facts["scope"]
    window = scope and facts["lifecycle"]["freshness_window_days"]
    if sources["scope_id"] != facts["scope"]["id"]:
        errors.append(f"sources scope_id {sources['scope_id']!r} does not match facts scope.id {facts['scope']['id']!r}")
    lifecycle = facts["lifecycle"]
    created = check_date("lifecycle.created", lifecycle["created"], as_of, errors)
    updated = check_date("lifecycle.updated", lifecycle["updated"], as_of, errors)
    if created and updated and updated < created:
        errors.append("lifecycle: updated is earlier than created")
    seen_source_ids = set()
    for src in sources["sources"]:
        sid = src["id"]
        if sid in seen_source_ids:
            errors.append(f"source {sid}: duplicate source id")
        seen_source_ids.add(sid)
        captured = check_date(f"source {sid}: captured_at", src["captured_at"], as_of, errors)
        published = check_date(f"source {sid}: published_at", src["published_at"], as_of, errors) \
            if "published_at" in src else None
        if captured and published and published > captured:
            errors.append(f"source {sid}: published_at is later than captured_at")
    by_id = {s["id"]: s for s in sources["sources"]}
    fact_ids = {f["id"] for f in facts["facts"]}
    superseded = set()
    supersedes_edges = {}
    seen_fact_ids = set()
    for fact in facts["facts"]:
        fid = fact["id"]
        if fid in seen_fact_ids:
            errors.append(f"fact {fid}: duplicate fact id")
        seen_fact_ids.add(fid)
        for field in ("observed_at", "as_of"):
            if field in fact:
                check_date(f"fact {fid}: {field}", fact[field], as_of, errors)
        for sid in fact["source_ids"]:
            if sid not in by_id:
                errors.append(f"fact {fid}: cites unknown source_id {sid!r}")
        if fact["basis"] == "model_hypothesis":
            if fact["confidence"] != "low":
                errors.append(f"fact {fid}: model_hypothesis must be low confidence")
            if fact["status"] == "current":
                errors.append(f"fact {fid}: model_hypothesis must never be current")
        if fact["confidence"] == "high" and fact["basis"] not in ("source", "research"):
            errors.append(f"fact {fid}: high confidence requires basis source or research")
        when = fact_date(fact)
        if fact["status"] == "current":
            if when is None:
                errors.append(f"fact {fid}: current facts need observed_at or as_of")
            elif as_of and (as_of - when).days > window:
                warnings.append(f"fact {fid}: current but older than freshness window ({when})")
            if scope["kind"] == "market":
                market_checks(fact, by_id, when, window, errors, warnings)
        for target in [fact.get("supersedes")] if isinstance(fact.get("supersedes"), str) \
                else (fact.get("supersedes") or []):
            if target == fid:
                errors.append(f"fact {fid}: supersedes itself")
            elif target not in fact_ids:
                errors.append(f"fact {fid}: supersedes unknown fact {target!r}")
            else:
                superseded.add(target)
                supersedes_edges.setdefault(fid, []).append(target)
    for fact in facts["facts"]:
        if fact["id"] in superseded and fact["status"] == "current":
            errors.append(f"fact {fact['id']}: superseded by another fact but still current")
    # supersession must be acyclic: 1 = on current chain, 2 = fully checked
    state = {}

    def visit(node):
        if state.get(node) == 1:
            errors.append(f"fact {node}: supersession cycle detected")
            return
        if state.get(node) == 2:
            return
        state[node] = 1
        for target in supersedes_edges.get(node, ()):
            visit(target)
        state[node] = 2

    for start in supersedes_edges:
        visit(start)


def market_checks(fact, sources_by_id, when, window, errors, warnings):
    """Current market facts need one citation that is BOTH non-model and fresh."""
    fid = fact["id"]
    if fact["basis"] not in ("source", "research"):
        errors.append(f"fact {fid}: current market facts require basis source or research")
    cited = [sources_by_id[s] for s in fact["source_ids"] if s in sources_by_id]

    def fresh(src):
        src_date = parse_date(src.get("published_at")) or parse_date(src.get("captured_at"))
        return bool(when and src_date and (when - src_date).days <= window)

    if not any(s["authority"] != "model" for s in cited):
        errors.append(f"fact {fid}: current market facts must cite at least one non-model source")
    elif not any(s["authority"] != "model" and fresh(s) for s in cited):
        if any(fresh(s) for s in cited):
            errors.append(f"fact {fid}: fresh model source cannot mask stale non-model evidence")
        else:
            warnings.append(f"fact {fid}: no cited source evidence within freshness window")


def validate_brain(brain_dir, as_of, errors, warnings):
    """Validate one brain directory; returns (facts, sources) or (None, None)."""
    facts = load_brain_file(brain_dir / "FACTS.yaml", errors)
    sources = load_brain_file(brain_dir / "SOURCES.yaml", errors)
    if facts is None or sources is None:
        return None, None
    structural_check(facts, sources, errors)
    scan_secrets(facts, "FACTS.yaml", errors)
    scan_secrets(sources, "SOURCES.yaml", errors)
    if any(e.startswith("schema:") for e in errors):
        return None, None
    semantic_checks(facts, sources, as_of, errors, warnings)
    return facts, sources


def find_brains(root):
    return sorted(p.parent for p in root.rglob("FACTS.yaml"))


def lint_root(root, as_of, errors, warnings):
    validated = [(d, *validate_brain(d, as_of, errors, warnings)) for d in find_brains(root)]
    live = [(d, f) for d, f, _ in validated if f]
    seen_scopes, seen_datasets = {}, {}
    for brain_dir, facts in live:
        scope = facts["scope"]
        if scope["id"] in seen_scopes:
            errors.append(f"duplicate scope id {scope['id']!r} in {seen_scopes[scope['id']]} and {brain_dir}")
        else:
            seen_scopes[scope["id"]] = brain_dir
        if scope["dataset"] in seen_datasets:
            errors.append(f"duplicate dataset {scope['dataset']!r} in {seen_datasets[scope['dataset']]} and {brain_dir}")
        else:
            seen_datasets[scope["dataset"]] = brain_dir
    for brain_dir, facts in live:
        for target in facts["scope"]["allowed_shared_scopes"]:
            other = next((f for _, f in live if f["scope"]["id"] == target), None)
            if other is None:
                warnings.append(f"{brain_dir}: allowed_shared_scopes target {target!r} not found")
            elif other["scope"]["visibility"] not in ("shared", "public") \
                    or other["scope"]["kind"] not in ("market", "playbook"):
                errors.append(f"{brain_dir}: shared scope target {target!r} must be a shared/public market or playbook")
    return len(live)


def write_json(path, obj):
    data = json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    path.write_bytes(data.encode("utf-8"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def bundle(brain_dir, out_dir, as_of):
    errors, warnings = [], []
    facts, sources = validate_brain(brain_dir, as_of, errors, warnings)
    if errors or facts is None:
        return errors + warnings + ["bundle aborted: brain does not validate"], False
    if not out_dir.parent.is_dir():
        return [f"bundle target parent does not exist: {out_dir.parent}"], False
    if out_dir.exists() or out_dir.is_symlink():
        return [f"bundle target already exists: {out_dir}"], False
    out_dir.mkdir()
    facts_hash = write_json(out_dir / "facts.json", facts)
    sources_hash = write_json(out_dir / "sources.json", sources)
    manifest = {
        "schema_version": 1,
        "brain": facts["scope"]["id"],
        "files": {
            "facts.json": {"sha256": facts_hash},
            "sources.json": {"sha256": sources_hash},
        },
    }
    write_json(out_dir / "manifest.json", manifest)
    return [f"bundled {brain_dir} -> {out_dir} (facts.json, sources.json, manifest.json)"], True


def emit(name, errors, warnings, as_json, extra=None):
    ok = not errors
    if as_json:
        payload = {"ok": ok, "errors": errors, "warnings": warnings}
        if extra:
            payload.update(extra)
        print(json.dumps(payload, indent=2))
    else:
        for line in errors:
            print(f"ERROR: {line}")
        for line in warnings:
            print(f"WARNING: {line}")
        summary = ", ".join([f"{len(errors)} error(s)", f"{len(warnings)} warning(s)"] +
                            ([str(extra)] if extra else []))
        print(f"{'OK' if ok else 'FAILED'}: {name} ({summary})")
    return 0 if ok else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description="Company Brain V1 tool")
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name, **kw):
        p = sub.add_parser(name, **kw)
        p.add_argument("--json", action="store_true", help="JSON output")
        p.add_argument("--as-of", dest="as_of", metavar="YYYY-MM-DD")
        return p

    v = add("validate", help="validate one brain directory")
    v.add_argument("brain_dir", type=Path)
    l = add("lint", help="lint a root of brain directories")
    l.add_argument("root", type=Path)
    b = add("bundle", help="bundle a brain into deterministic JSON files")
    b.add_argument("brain_dir", type=Path)
    b.add_argument("--out", type=Path, required=True)

    args = parser.parse_args(argv)
    as_of = parse_date(args.as_of)
    if args.as_of and as_of is None:
        print(f"invalid --as-of: {args.as_of}", file=sys.stderr)
        return 2
    if args.command == "bundle":
        lines, ok = bundle(args.brain_dir.resolve(), args.out.resolve(), as_of)
        if args.json:
            print(json.dumps({"ok": ok, "messages": lines}, indent=2))
        else:
            for line in lines:
                print(line)
        return 0 if ok else 1
    errors, warnings = [], []
    if args.command == "validate":
        validate_brain(args.brain_dir.resolve(), as_of, errors, warnings)
        return emit(str(args.brain_dir), errors, warnings, args.json)
    count = lint_root(args.root.resolve(), as_of, errors, warnings)
    return emit(f"lint {args.root}", errors, warnings, args.json, {"brains": count})


if __name__ == "__main__":
    sys.exit(main())
