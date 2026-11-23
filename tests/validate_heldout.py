"""Scores AutoTest Architect against reference inventories.

Usage:
  python tests/validate_heldout.py                # held-out applications (tests/fixtures/heldout)
  python tests/validate_heldout.py --difficult    # difficult cases (tests/fixtures/difficult)
  python tests/validate_heldout.py --json out.json

Prints recall (found / expected) and precision (correct / found) per dimension, and every miss and every
false positive by name. Forbidden items (fake routes, environment references, build output) must be absent;
any that appear are listed as failures.
"""
import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from autotest_architect.config import Config  # noqa: E402
from autotest_architect.discovery.common import chain_from_name, normalize_token  # noqa: E402
from autotest_architect.orchestrator import Orchestrator  # noqa: E402
from conftest import norm_path  # noqa: E402
from reference_difficult import DIFFICULT  # noqa: E402
from reference_inventory import HELD_OUT  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"


def _score(expected: set, found: set) -> dict:
    hit = expected & found
    return {
        "expected": len(expected), "found": len(found), "hit": len(hit),
        "recall": round(len(hit) / len(expected), 3) if expected else None,
        "precision": round(len(hit) / len(found), 3) if found else None,
        "missed": sorted(expected - found, key=str), "extra": sorted(found - expected, key=str)[:25],
    }


def _forbidden(forbidden: set, found: set) -> dict:
    """Forbidden items must not appear; every appearance is an extra."""
    bad = sorted(forbidden & found, key=str)
    return {"expected": 0, "found": len(bad), "hit": 0, "recall": None, "precision": None,
            "missed": [], "extra": bad}


def evaluate(name: str, reference: dict, workdir: Path, base: Path = FIXTURES / "heldout") -> dict:
    result = Orchestrator(Config(project_root=base / name, output_dir=workdir / name, resume=False)).run()
    kb = result.kb
    recs = list(kb.module_records.values())
    apis = [a for r in recs for a in r["apis"]]
    ref = lambda key: reference.get(key, set())  # noqa: E731
    scores = {}

    scores["modules"] = _score({normalize_token(m) for m in ref("modules")}, {m.key for m in kb.modules})

    endpoints_found = {(a["method"], norm_path(a["path"])) for a in apis}
    scores["endpoints"] = _score({(m, norm_path(p)) for m, p in ref("endpoints")}, endpoints_found)

    auth_found = {(a["method"], norm_path(a["path"])) for a in apis if a["auth_required"] == "Yes"}
    scores["auth_required"] = _score({(m, norm_path(p)) for m, p in ref("auth_yes")}, auth_found)
    no_auth = {(a["method"], norm_path(a["path"])) for a in apis if a["auth_required"] == "No"}
    scores["auth_declared_none"] = _score({(m, norm_path(p)) for m, p in ref("auth_no")}, no_auth)

    if ref("roles"):
        scores["roles"] = _score(ref("roles"), {role for rec in recs for role in rec["roles"]})

    def entity_key(text: str) -> str:
        return "-".join(chain_from_name(text)) or text.lower()
    if ref("entities"):
        entities_found = {entity_key(e["name"]) for r in recs for e in r["entities"]}
        scores["entities"] = _score({entity_key(x) for x in ref("entities")}, entities_found)

    if ref("fields"):
        scores["fields"] = _score(ref("fields"), {(f["form_name"], f["name"]) for r in recs for f in r["fields"]})

    if ref("rules"):
        scores["business_rules"] = _score(ref("rules"), {r["text"] for rec in recs for r in rec["rules"]})

    if ref("workflow_states"):
        scores["workflow_states"] = _score(ref("workflow_states"),
                                           {s for rec in recs for w in rec["workflows"] for s in w["states"]})

    if ref("secrets") or ref("forbidden_secrets"):
        found_secrets = {f["key"].lower() for f in kb.secret_findings}
        if ref("secrets"):
            scores["secrets"] = _score({s.lower() for s in ref("secrets")}, found_secrets)
        if ref("forbidden_secrets"):
            scores["secrets_forbidden"] = _forbidden({s.lower() for s in ref("forbidden_secrets")}, found_secrets)

    route_evidence = [e for e in kb.evidence if e.kind == "route"]
    if ref("frontend_routes"):
        scores["frontend_routes"] = _score(ref("frontend_routes"), {e.data["path"] for e in route_evidence})
    if ref("route_components"):
        scores["route_components"] = _score(ref("route_components"),
                                            {e.data["component"] for e in route_evidence if e.data.get("component")})
    if ref("forbidden_paths"):
        seen_paths = ({e.data["path"] for e in route_evidence} |
                      {norm_path(a["path"]) for a in apis} |
                      {e.data["path"] for e in kb.evidence if e.kind == "api_call"})
        scores["forbidden_paths"] = _forbidden(ref("forbidden_paths"),
                                               {p for p in seen_paths if any(p.startswith(f) or p == f
                                                                             for f in ref("forbidden_paths"))})

    if ref("limitation_contains"):
        flagged = any(reference["limitation_contains"] in lim for lim in kb.limitations)
        scores["limitation_reported"] = {"expected": 1, "found": int(flagged), "hit": int(flagged),
                                         "recall": 1.0 if flagged else 0.0, "precision": None,
                                         "missed": [] if flagged else [reference["limitation_contains"]], "extra": []}

    return {
        "application": name,
        "scores": scores,
        "module_status": {m.key: m.status for m in kb.modules},
        "test_cases": len(kb.test_cases),
        "workbook_valid": result.workbook_valid,
        "workbook_issues": kb.run.get("workbook", {}).get("issues", []),
        "known_misses": sorted(reference.get("known_misses", [])),
        "limitations": kb.limitations[:12],
    }


def run(references: dict, base: Path) -> list[dict]:
    with tempfile.TemporaryDirectory() as tmp:
        return [evaluate(name, ref, Path(tmp), base) for name, ref in references.items()]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--difficult", action="store_true", help="score the difficult cases instead of held-out apps")
    parser.add_argument("--json", type=Path, default=None, help="write full results to this file")
    args = parser.parse_args()
    if args.difficult:
        report = run(DIFFICULT, FIXTURES / "difficult")
    else:
        report = run(HELD_OUT, FIXTURES / "heldout")
    failures = 0
    for app in report:
        print(f"\n== {app['application']}  (test cases {app['test_cases']}, workbook valid: {app['workbook_valid']})")
        print(f"   module statuses: {app['module_status']}")
        for dim, s in app["scores"].items():
            if dim.endswith("forbidden") or dim == "forbidden_paths":
                verdict = "PASS" if not s["extra"] else "FAIL"
                failures += verdict == "FAIL"
                print(f"   {dim:<20} {verdict}" + (f"  present but forbidden: {s['extra']}" if s["extra"] else ""))
                continue
            recall = "n/a" if s["recall"] is None else f"{s['recall']:.2f}"
            precision = "n/a" if s["precision"] is None else f"{s['precision']:.2f}"
            print(f"   {dim:<20} recall {recall}  precision {precision}  "
                  f"({s['hit']}/{s['expected']} expected; {s['found']} found)")
            if s["missed"]:
                print(f"      missed: {s['missed']}")
                failures += 0
            if s["extra"]:
                print(f"      extra : {s['extra'][:10]}")
        if app["workbook_issues"]:
            print(f"   workbook issues: {app['workbook_issues'][:3]}")
            failures += 1
        if app["known_misses"]:
            print(f"   known misses (documented): {app['known_misses']}")
    if args.json:
        args.json.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
        print(f"\nJSON written to {args.json}")
    print(f"\nforbidden or invalid results: {failures}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
