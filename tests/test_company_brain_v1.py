"""Business-behavior tests for Company Brain V1 (scripts/company_brain_v1.py)."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import yaml

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "company_brain_v1.py"
AS_OF = "2026-08-15"


def run(*args):
    proc = subprocess.run([sys.executable, str(SCRIPT), *args, "--json"],
                          capture_output=True, text=True)
    return proc.returncode, json.loads(proc.stdout)


def fact(**over):
    base = {"id": "f1", "subject": "acme", "predicate": "operates_in_industry",
            "value": "Widgets", "basis": "source", "status": "current",
            "confidence": "high", "as_of": "2026-08-01", "source_ids": ["s1"]}
    base.update(over)
    return base


def base_facts(scope_id="acme-client", kind="client", dataset="company-acme"):
    return {
        "schema_version": 1,
        "scope": {"id": scope_id, "kind": kind, "dataset": dataset,
                  "visibility": "private", "allowed_shared_scopes": []},
        "identity": {"name": "Acme Co"},
        "lifecycle": {"created": "2026-01-01", "updated": "2026-08-01",
                      "review_cadence": "monthly", "freshness_window_days": 90},
        "facts": [fact()],
        "knowledge_gaps": [],
    }


def base_sources(scope_id="acme-client", **source_over):
    source = {"id": "s1", "type": "file", "locator": "/private/acme/CONTEXT.md",
              "authority": "internal", "captured_at": "2026-08-01",
              "sensitivity": "internal"}
    source.update(source_over)
    return {"schema_version": 1, "scope_id": scope_id, "sources": [source]}


def write_brain(root, name="acme", facts=None, sources=None):
    brain = root / name
    brain.mkdir(parents=True)
    if facts is None:
        facts = base_facts()
    if sources is None:
        sources = base_sources()
    (brain / "FACTS.yaml").write_text(yaml.safe_dump(facts, sort_keys=False))
    (brain / "SOURCES.yaml").write_text(yaml.safe_dump(sources, sort_keys=False))
    return brain


def validate(brain):
    return run("validate", str(brain), "--as-of", AS_OF)


def lint(root):
    return run("lint", str(root), "--as-of", AS_OF)


# --- baseline and structure -------------------------------------------------

def test_valid_client_brain(tmp_path):
    code, out = validate(write_brain(tmp_path))
    assert code == 0 and out["ok"] and not out["errors"] and not out["warnings"]


def test_unknown_status_accepted(tmp_path):
    facts = base_facts()
    facts["facts"][0].update(status="unknown", confidence="medium", basis="inference")
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 0 and not out["errors"]


def test_optional_commercial_measurement_accepted(tmp_path):
    facts = base_facts()
    facts["commercial_measurement"] = {"qualified_enquiry": "Form enquiry naming a service"}
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 0 and not out["errors"]


def test_commercial_measurement_values_must_be_strings(tmp_path):
    facts = base_facts()
    facts["commercial_measurement"] = {"enquiry_value": 42}
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 1 and any("schema" in e for e in out["errors"])


def test_scope_mismatch_rejected(tmp_path):
    code, out = validate(write_brain(tmp_path, sources=base_sources(scope_id="other")))
    assert code == 1 and any("scope_id" in e for e in out["errors"])


def test_duplicate_yaml_key_rejected(tmp_path):
    brain = write_brain(tmp_path)
    (brain / "FACTS.yaml").write_text(
        "schema_version: 1\nidentity:\n  name: A\n  name: B\n")
    code, out = validate(brain)
    assert code == 1 and any("duplicate key" in e for e in out["errors"])


# --- citations and basis rules ----------------------------------------------

def test_citation_failure_rejected(tmp_path):
    facts = base_facts()
    facts["facts"][0]["source_ids"] = ["s-missing"]
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 1 and any("s-missing" in e for e in out["errors"])


def test_model_hypothesis_requires_low_confidence(tmp_path):
    facts = base_facts()
    facts["facts"][0].update(basis="model_hypothesis", status="unknown", confidence="medium")
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 1 and any("low confidence" in e for e in out["errors"])


def test_model_hypothesis_never_current(tmp_path):
    facts = base_facts()
    facts["facts"][0].update(basis="model_hypothesis", status="current", confidence="low")
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 1 and any("never be current" in e for e in out["errors"])


def test_model_hypothesis_low_unknown_accepted(tmp_path):
    facts = base_facts()
    facts["facts"][0].update(basis="model_hypothesis", status="unknown", confidence="low")
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 0 and not out["errors"]


def test_high_confidence_requires_source_or_research(tmp_path):
    facts = base_facts()
    facts["facts"][0].update(basis="inference", confidence="high")
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 1 and any("high confidence" in e for e in out["errors"])


def test_high_confidence_research_accepted(tmp_path):
    facts = base_facts()
    facts["facts"][0].update(basis="research", confidence="high")
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 0 and not out["errors"]


# --- freshness and market rules ---------------------------------------------

def test_current_fact_requires_a_date(tmp_path):
    facts = base_facts()
    del facts["facts"][0]["as_of"]
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 1 and any("need observed_at or as_of" in e for e in out["errors"])


def test_stale_current_fact_warns_but_passes(tmp_path):
    facts = base_facts()
    facts["facts"][0]["as_of"] = "2026-01-01"
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 0 and any("freshness" in w for w in out["warnings"])


def test_fresh_current_fact_has_no_warning(tmp_path):
    facts = base_facts()
    facts["facts"][0]["as_of"] = "2026-07-01"
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 0 and not out["warnings"]


def test_market_fact_requires_source_or_research_basis(tmp_path):
    facts = base_facts(kind="market", dataset="market-widgets")
    facts["facts"][0].update(basis="inference", confidence="medium")
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 1 and any("source or research" in e for e in out["errors"])


def test_market_fact_requires_non_model_source(tmp_path):
    facts = base_facts(kind="market", dataset="market-widgets")
    sources = base_sources(authority="model")
    code, out = validate(write_brain(tmp_path, facts=facts, sources=sources))
    assert code == 1 and any("non-model source" in e for e in out["errors"])


def test_market_fact_with_stale_source_evidence_rejected(tmp_path):
    facts = base_facts(kind="market", dataset="market-widgets")
    sources = base_sources(captured_at="2026-01-01")
    code, out = validate(write_brain(tmp_path, facts=facts, sources=sources))
    assert code == 1 and any("freshness window" in e for e in out["errors"])


def test_market_fact_stale_real_plus_fresh_model_rejected(tmp_path):
    facts = base_facts(kind="market", dataset="market-widgets")
    facts["facts"][0]["source_ids"] = ["s-real", "s-model"]
    sources = base_sources()
    sources["sources"][0]["id"] = "s-real"
    sources["sources"][0]["captured_at"] = "2026-01-01"
    sources["sources"].append({"id": "s-model", "type": "file",
                                "locator": "/x/llm.md", "authority": "model",
                                "captured_at": "2026-08-01", "sensitivity": "internal"})
    code, out = validate(write_brain(tmp_path, facts=facts, sources=sources))
    assert code == 1 and any("cannot mask stale non-model" in e for e in out["errors"])


def test_market_fact_with_fresh_real_source_accepted(tmp_path):
    facts = base_facts(kind="market", dataset="market-widgets")
    sources = base_sources(captured_at="2026-07-01")
    code, out = validate(write_brain(tmp_path, facts=facts, sources=sources))
    assert code == 0 and not out["errors"] and not out["warnings"]


# --- supersedes --------------------------------------------------------------

def test_valid_supersede_pair_accepted(tmp_path):
    facts = base_facts()
    old = fact(id="f0", status="superseded", confidence="medium", as_of="2026-01-01")
    facts["facts"] = [old, fact(supersedes="f0")]
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 0 and not out["errors"]


def test_supersedes_unknown_target_rejected(tmp_path):
    facts = base_facts()
    facts["facts"][0]["supersedes"] = "f-ghost"
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 1 and any("unknown fact" in e for e in out["errors"])


def test_supersedes_self_reference_rejected(tmp_path):
    facts = base_facts()
    facts["facts"][0]["supersedes"] = "f1"
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 1 and any("supersedes itself" in e for e in out["errors"])


def test_supersedes_two_node_cycle_rejected(tmp_path):
    facts = base_facts()
    facts["facts"] = [
        fact(id="f1", status="superseded", confidence="medium", as_of="2026-01-01",
             supersedes="f2"),
        fact(id="f2", status="superseded", confidence="medium", as_of="2026-02-01",
             supersedes="f1"),
    ]
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 1 and any("supersession cycle" in e for e in out["errors"])


def test_supersedes_three_node_cycle_rejected(tmp_path):
    facts = base_facts()
    facts["facts"] = [
        fact(id="f1", status="superseded", confidence="medium", as_of="2026-01-01",
             supersedes="f3"),
        fact(id="f2", status="superseded", confidence="medium", as_of="2026-02-01",
             supersedes="f1"),
        fact(id="f3", status="superseded", confidence="medium", as_of="2026-03-01",
             supersedes="f2"),
    ]
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 1 and any("supersession cycle" in e for e in out["errors"])


def test_superseded_fact_cannot_stay_current(tmp_path):
    facts = base_facts()
    facts["facts"] = [fact(), fact(id="f2", predicate="positioning_policy", supersedes="f1")]
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 1 and any("still current" in e for e in out["errors"])


# --- secrets and hostile inputs (trusted-local threat model) ------------------

def test_direct_symlink_input_rejected(tmp_path):
    brain = write_brain(tmp_path)
    real = tmp_path / "real.yaml"
    real.write_text("schema_version: 1\n")
    (brain / "FACTS.yaml").unlink()
    (brain / "FACTS.yaml").symlink_to(real)
    code, out = validate(brain)
    assert code == 1 and any("symlink" in e for e in out["errors"])


def test_secret_like_key_rejected_without_echoing_value(tmp_path):
    facts = base_facts()
    facts["commercial_measurement"] = {"api_key": "super-secret-value"}
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 1 and any("secret-like key" in e for e in out["errors"])
    assert all("super-secret-value" not in e for e in out["errors"])


def test_secret_like_value_rejected_without_echoing_value(tmp_path):
    facts = base_facts()
    facts["facts"][0]["value"] = "-----BEGIN RSA PRIVATE KEY-----"
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 1 and any("secret-like value" in e for e in out["errors"])
    assert all("PRIVATE KEY" not in e for e in out["errors"])


# --- repo lint ---------------------------------------------------------------

def test_lint_rejects_duplicate_scope_ids(tmp_path):
    write_brain(tmp_path, name="a", facts=base_facts())
    write_brain(tmp_path, name="b", facts=base_facts(dataset="company-b"))
    code, out = lint(tmp_path)
    assert code == 1 and any("duplicate scope id" in e for e in out["errors"])


def test_lint_rejects_duplicate_datasets(tmp_path):
    write_brain(tmp_path, name="a", facts=base_facts())
    write_brain(tmp_path, name="b", facts=base_facts(scope_id="beta-client"))
    code, out = lint(tmp_path)
    assert code == 1 and any("duplicate dataset" in e for e in out["errors"])


def test_lint_rejects_shared_scope_target_of_client_kind(tmp_path):
    write_brain(tmp_path, name="a", facts=base_facts())
    facts = base_facts(scope_id="beta-client", dataset="company-beta")
    facts["scope"]["allowed_shared_scopes"] = ["acme-client"]
    write_brain(tmp_path, name="b", facts=facts)
    code, out = lint(tmp_path)
    assert code == 1 and any("shared/public market or playbook" in e for e in out["errors"])


def test_lint_warns_on_unknown_shared_scope_target(tmp_path):
    facts = base_facts()
    facts["scope"]["allowed_shared_scopes"] = ["market-ghost"]
    write_brain(tmp_path, facts=facts)
    code, out = lint(tmp_path)
    assert code == 0 and any("not found" in w for w in out["warnings"])


def test_lint_accepts_public_market_shared_scope_target(tmp_path):
    market = base_facts(scope_id="market-widgets", kind="market", dataset="market-widgets")
    market["scope"]["visibility"] = "public"
    write_brain(tmp_path, name="market", facts=market,
                sources=base_sources(scope_id="market-widgets"))
    facts = base_facts()
    facts["scope"]["allowed_shared_scopes"] = ["market-widgets"]
    write_brain(tmp_path, name="client", facts=facts)
    code, out = lint(tmp_path)
    assert code == 0 and out["brains"] == 2 and not out["errors"] and not out["warnings"]


# --- v1 fix: identity and date integrity -------------------------------------

def test_duplicate_fact_ids_rejected(tmp_path):
    facts = base_facts()
    facts["facts"].append(fact(id="f1", predicate="positioning_policy"))
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 1 and any("duplicate fact id" in e for e in out["errors"])


def test_duplicate_source_ids_rejected(tmp_path):
    sources = base_sources()
    sources["sources"].append(dict(sources["sources"][0]))
    code, out = validate(write_brain(tmp_path, sources=sources))
    assert code == 1 and any("duplicate source id" in e for e in out["errors"])


def test_lifecycle_rejects_non_calendar_date_strings(tmp_path):
    facts = base_facts()
    facts["lifecycle"].update(created="2026-02-30", updated="2026-99-99")
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 1 and any("lifecycle.created: invalid date" in e for e in out["errors"]) \
        and any("lifecycle.updated: invalid date" in e for e in out["errors"])


def test_lifecycle_updated_before_created_rejected(tmp_path):
    facts = base_facts()
    facts["lifecycle"].update(created="2026-08-10", updated="2026-01-01")
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 1 and any("updated is earlier than created" in e for e in out["errors"])


def test_lifecycle_date_after_as_of_rejected(tmp_path):
    facts = base_facts()
    facts["lifecycle"].update(created="2026-01-01", updated="2026-12-31")
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 1 and any("lifecycle.updated" in e and "later than as-of" in e
                            for e in out["errors"])


def test_source_non_calendar_date_rejected(tmp_path):
    sources = base_sources(captured_at="2026-13-01")
    code, out = validate(write_brain(tmp_path, sources=sources))
    assert code == 1 and any("captured_at: invalid date" in e for e in out["errors"])


def test_source_captured_after_as_of_rejected(tmp_path):
    sources = base_sources(captured_at="2026-12-25")
    code, out = validate(write_brain(tmp_path, sources=sources))
    assert code == 1 and any("captured_at" in e and "later than as-of" in e
                            for e in out["errors"])


def test_source_published_after_captured_rejected(tmp_path):
    sources = base_sources(captured_at="2026-08-01", published_at="2026-09-01")
    code, out = validate(write_brain(tmp_path, sources=sources))
    assert code == 1 and any("published_at is later than captured_at" in e
                            for e in out["errors"])


def test_fact_date_after_as_of_rejected(tmp_path):
    facts = base_facts()
    facts["facts"][0]["as_of"] = "2026-09-30"
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 1 and any("fact f1: as_of" in e and "later than as-of" in e
                            for e in out["errors"])


def test_fact_non_calendar_date_rejected(tmp_path):
    facts = base_facts()
    facts["facts"][0]["as_of"] = "2026-13-45"
    code, out = validate(write_brain(tmp_path, facts=facts))
    assert code == 1 and any("fact f1: as_of: invalid date" in e for e in out["errors"])


def test_source_published_on_captured_date_accepted(tmp_path):
    sources = base_sources(captured_at="2026-08-01", published_at="2026-08-01")
    code, out = validate(write_brain(tmp_path, sources=sources))
    assert code == 0 and not out["errors"]


# --- bundle ------------------------------------------------------------------

def bundle(brain, out):
    return run("bundle", str(brain), "--out", str(out), "--as-of", AS_OF)


def test_bundle_deterministic_with_manifest_checksums(tmp_path):
    brain = write_brain(tmp_path)
    out1, out2 = tmp_path / "b1", tmp_path / "b2"
    assert bundle(brain, out1)[0] == 0 and bundle(brain, out2)[0] == 0
    for name in ("facts.json", "sources.json", "manifest.json"):
        assert (out1 / name).read_bytes() == (out2 / name).read_bytes()
    manifest = json.loads((out1 / "manifest.json").read_text())
    for name in ("facts.json", "sources.json"):
        digest = hashlib.sha256((out1 / name).read_bytes()).hexdigest()
        assert manifest["files"][name]["sha256"] == digest
    assert manifest["brain"] == "acme-client"


def test_bundle_refuses_existing_target(tmp_path):
    brain = write_brain(tmp_path)
    out = tmp_path / "bundle"
    assert bundle(brain, out)[0] == 0
    code, payload = bundle(brain, out)
    assert code == 1 and any("already exists" in m for m in payload["messages"])


def test_bundle_requires_existing_parent(tmp_path):
    brain = write_brain(tmp_path)
    code, payload = bundle(brain, tmp_path / "missing" / "bundle")
    assert code == 1 and any("parent" in m for m in payload["messages"])


def test_bundle_refuses_invalid_brain(tmp_path):
    facts = base_facts()
    facts["facts"][0]["source_ids"] = ["s-missing"]
    brain = write_brain(tmp_path, facts=facts)
    code, payload = bundle(brain, tmp_path / "out")
    assert code == 1 and any("does not validate" in m for m in payload["messages"])
    assert not (tmp_path / "out").exists()
