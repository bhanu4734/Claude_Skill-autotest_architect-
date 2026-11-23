"""Architecture intelligence: builds the component and relationship model from repository evidence.

Every component and relationship carries a confidence value:
  Confirmed  - directly evidenced in source, manifests or configuration
  Inferred   - derived from a heuristic (for example a database inferred from entity definitions alone)
Nothing is added without evidence. Missing layers are simply absent, never invented.
"""
from __future__ import annotations

from collections import defaultdict

from autotest_architect.discovery.common import Evidence, normalize_token
from autotest_architect.discovery.repository_discovery import ProjectInventory
from autotest_architect.knowledge_base import KnowledgeBase
from autotest_architect.logger import get_logger
from autotest_architect.models.architecture import ArchComponent, ArchRelation

log = get_logger("architecture")

SYSTEM_LAYERS = ("Frontend", "Backend", "Database", "External", "Infrastructure")


def _unique_names(items: list[Evidence], key: str) -> list[tuple[str, Evidence]]:
    seen: dict[str, Evidence] = {}
    for item in items:
        name = item.data.get(key, "")
        if name and name not in seen:
            seen[name] = item
    return list(seen.items())


def build_architecture(kb: KnowledgeBase, inventory: ProjectInventory) -> None:
    evidence = kb.evidence
    kinds = defaultdict(list)
    for item in evidence:
        kinds[item.kind].append(item)

    components: list[ArchComponent] = []
    relations: list[ArchRelation] = []

    def add_component(name: str, ctype: str, layer: str, confidence: str, refs: list[str]) -> ArchComponent:
        comp = ArchComponent(component_id=f"ARC-{len(components) + 1:03d}", name=name, component_type=ctype,
                             layer=layer, confidence=confidence, evidence=refs[:8])
        components.append(comp)
        return comp

    def add_relation(src: ArchComponent, dst: ArchComponent, label: str, confidence: str, refs: list[str]) -> None:
        relations.append(ArchRelation(relation_id=f"REL-{len(relations) + 1:03d}", source=src.name, target=dst.name,
                                      label=label, confidence=confidence, evidence=refs[:8]))

    frameworks = inventory.frameworks
    fe_fw = next((f for f in frameworks if f["layer"] == "Frontend"), None)
    be_fw = next((f for f in frameworks if f["layer"] == "Backend"), None)

    frontend = None
    if kinds["route"] or kinds["nav"] or kinds["field"] or kinds["action"]:
        refs = sorted({f"{i.file}:{i.line}" for i in kinds["route"] + kinds["nav"]})[:8]
        frontend = add_component(
            fe_fw["name"] if fe_fw else "Frontend application",
            "Frontend app", "Frontend",
            "Confirmed" if fe_fw else "Inferred",
            refs or sorted({i.file for i in kinds["field"]}),
        )

    backend = None
    if kinds["endpoint"] or kinds["service"]:
        refs = sorted({f"{i.file}:{i.line}" for i in kinds["endpoint"]})[:8]
        backend = add_component(
            be_fw["name"] + " API" if be_fw else "Backend API",
            "Backend service", "Backend",
            "Confirmed" if be_fw else "Inferred",
            refs,
        )

    db_components: list[ArchComponent] = []
    db_names = [d for d in inventory.databases if d not in ("RabbitMQ", "Kafka", "Elasticsearch")]
    for name in sorted(set(db_names)):
        refs = [f"{f}" for f in inventory.config_files + inventory.manifest_files][:6]
        db_components.append(add_component(name, "Database", "Database", "Confirmed", refs))
    if kinds["entity"] and not db_components:
        techs = sorted({e.data.get("technology", "") for e in kinds["entity"]} - {""})
        db_components.append(add_component("Relational database" if not techs else f"Database ({', '.join(techs)})",
                                           "Database", "Database", "Inferred",
                                           sorted({f"{e.file}:{e.line}" for e in kinds["entity"]})[:8]))

    external_components: list[ArchComponent] = []
    for name, item in _unique_names(kinds["external"], "name"):
        external_components.append(add_component(name, "External service", "External",
                                                 "Confirmed", [f"{item.file}:{item.line}"]))

    for svc in inventory.compose_services:
        if svc.get("technology") in ("PostgreSQL", "MySQL", "MariaDB", "MongoDB", "SQL Server", "Oracle") \
                or not svc.get("image"):
            continue
        add_component(f"{svc['service']} ({svc['image']})", "Infrastructure", "Infrastructure", "Confirmed",
                      [svc["file"]])
    if any(name.lower().startswith("dockerfile") for name in [f.rel.split("/")[-1] for f in inventory.files]):
        add_component("Container image (Dockerfile)", "Infrastructure", "Infrastructure", "Confirmed",
                      [f.rel for f in inventory.files if f.rel.split("/")[-1].lower().startswith("dockerfile")][:4])

    # system relationships ---------------------------------------------------------------
    if frontend and backend:
        calls = kinds["api_call"]
        if calls:
            add_relation(frontend, backend, f"HTTP API calls ({len(calls)} call sites)", "Confirmed",
                         sorted({f"{c.file}:{c.line}" for c in calls}))
        else:
            add_relation(frontend, backend, "API relationship (no client call sites found)", "Inferred", [])
    for db in db_components:
        if backend:
            confidence = "Confirmed" if kinds["entity"] else "Inferred"
            refs = sorted({f"{e.file}:{e.line}" for e in kinds["entity"]})[:8]
            add_relation(backend, db, "persists data (ORM / SQL)" if kinds["entity"] else "database connection (dependency evidence only)",
                         confidence, refs)
    for ext in external_components:
        if backend:
            add_relation(backend, ext, "calls external service", "Confirmed",
                         [f"{i.file}:{i.line}" for name, i in _unique_names(kinds["external"], "name") if name == ext.name])

    # module relationships ---------------------------------------------------------------
    module_by_key = {m.key: m for m in kb.modules}
    module_components = {}
    for module in kb.modules:
        module_components[module.key] = add_component(module.name, "Module", "Module", "Confirmed",
                                                      module.source_files[:6])
    seen_pairs: set[tuple[str, str, str]] = set()
    for item in kinds["import"]:
        src_key, dst_key = item.module_key, item.chain[0] if item.chain else ""
        if src_key in module_components and dst_key in module_components and src_key != dst_key:
            key = (src_key, dst_key, "imports")
            if key not in seen_pairs:
                seen_pairs.add(key)
                add_relation(module_components[src_key], module_components[dst_key], "imports code",
                             "Confirmed", [f"{item.file}:{item.line}"])
    for entity in kinds["entity"]:
        for fk in entity.data.get("foreign_keys", []):
            ref = fk.get("ref_table", "")
            dst_key = next((k for k in module_by_key if k == _singular_key(ref)), "")
            if dst_key and entity.module_key and dst_key != entity.module_key and entity.module_key in module_components:
                key = (entity.module_key, dst_key, "foreign key")
                if key not in seen_pairs:
                    seen_pairs.add(key)
                    add_relation(module_components[entity.module_key], module_components[dst_key],
                                 f"foreign key ({fk.get('column', '')} -> {ref})", "Confirmed",
                                 [f"{entity.file}:{entity.line}"])

    kb.components = components
    kb.relations = relations
    log.info("Architecture: %d components, %d relationships", len(components), len(relations))


def _singular_key(table: str) -> str:
    return normalize_token(table.split("_")[0]) if table else ""


def system_components(kb: KnowledgeBase) -> list[ArchComponent]:
    return [c for c in kb.components if c.layer in SYSTEM_LAYERS]


def module_relations(kb: KnowledgeBase) -> list[ArchRelation]:
    names = {c.name for c in kb.components if c.layer == "Module"}
    return [r for r in kb.relations if r.source in names and r.target in names]


def system_relations(kb: KnowledgeBase) -> list[ArchRelation]:
    names = {c.name for c in system_components(kb)}
    return [r for r in kb.relations if r.source in names and r.target in names]
