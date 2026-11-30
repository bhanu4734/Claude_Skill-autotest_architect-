"""Test case generator.

Test cases are derived from discovered evidence only. Each module is processed in turn, and every
case records its traceability links (feature, field, API, rule, workflow, entity, integration).
Expected results describe the behaviour implied by the evidence. Where the source does not state the
behaviour (for example, the response to an unauthenticated request on an endpoint with no auth evidence), the case
is marked Requires Clarification and an open question is recorded. Nothing is executed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from autotest_architect.knowledge_base import KnowledgeBase
from autotest_architect.models.test_case import EXECUTION_STATUS_DEFAULT, TestCase
from autotest_architect.test_design.test_design_methods import (
    Case, boundary_cases, injection_case, pairwise_rows, text_partitions,
)

TEST_SHEET = "5 Test Cases"  # every test case lives on one sheet; filter by Test Category
# Identifier families that are numbered across the whole workbook (the rest use the module code).
ID_FAMILY_BY_CATEGORY = {
    "API": "API", "API negative": "API", "Database": "DB", "E2E": "E2E", "Workflow": "E2E",
    "Integration": "INT", "Authentication": "AUTH", "Authorization": "AUTH",
    "Injection": "SEC", "Security": "SEC",
}


@dataclass
class _Ctx:
    kb: KnowledgeBase
    module: dict
    rec: dict
    features: list[dict] = field(default_factory=list)


def _file_of(ref: str) -> str:
    return ref.rsplit(":", 1)[0] if ":" in ref else ref


def _steps(*lines: str) -> str:
    return "\n".join(f"{i}. {line}" for i, line in enumerate(lines, start=1))


def _feature_for_file(rec: dict, file: str) -> dict | None:
    for feature in rec.get("features", []):
        if any(_file_of(r) == file for r in feature.get("source_refs", [])):
            return feature
    return None


def _feature_for_api(rec: dict, api_id: str) -> dict | None:
    return next((f for f in rec.get("features", []) if api_id in f.get("api_ids", [])), None)


def generate_test_cases(kb: KnowledgeBase) -> tuple[list[TestCase], int]:
    """Return (test cases with final IDs, number of exact duplicate candidates prevented)."""
    tests: list[TestCase] = []
    signatures: set[tuple] = set()
    prevented = 0

    def add(tc: TestCase) -> None:
        nonlocal prevented
        signature = (tc.module_id, tc.feature_id, tc.test_category, tc.test_scenario.lower(),
                     tc.related_api, tc.source_reference)
        if signature in signatures:
            prevented += 1
            return
        signatures.add(signature)
        tests.append(tc)

    for module in kb.modules:
        rec = kb.module_records.get(module.key, {})
        if not rec or (not rec.get("features") and not rec.get("entities") and not rec.get("client_calls")):
            continue
        ctx = _Ctx(kb=kb, module={"id": module.module_id, "name": module.name, "code": module.code}, rec=rec,
                   features=rec.get("features", []))
        for tc in _screen_tests(ctx):
            add(tc)
        for tc in _component_prop_tests(ctx):
            add(tc)
        for tc in _api_tests(ctx):
            add(tc)
        for tc in _client_call_tests(ctx):
            add(tc)
        for tc in _field_tests(ctx):
            add(tc)
        for tc in _pairwise_tests(ctx):
            add(tc)
        for tc in _entity_tests(ctx):
            add(tc)
        for tc in _rule_tests(ctx):
            add(tc)
        for tc in _workflow_tests(ctx):
            add(tc)
        for tc in _integration_tests(ctx):
            add(tc)

    _assign_ids(tests, kb)
    return tests, prevented


CONTROLLER_LIKE = ("Controller", "Service", "Resource", "Handler")


def _form_step(form_name: str) -> str:
    """A form is a page. A controller or service is not: its inputs are request parameters, so the step says so."""
    if form_name.endswith(CONTROLLER_LIKE):
        return f"Prepare the request that {form_name} receives."
    return f"Open the form {form_name}."


def _entity_feature(ctx: _Ctx, entity_name: str) -> dict | None:
    return next((f for f in ctx.features if f.get("kind") == "Data entity" and entity_name in f.get("entity_names", [])), None)


def _base(ctx: _Ctx, *, scenario: str, category: str, priority: str, severity: str, steps: list[str],
          expected: str, source: str, feature: dict | None = None, preconditions: str = "",
          test_data: str = "", related_api: str = "", rule: str = "", feasibility: str = "Medium",
          links: dict | None = None, questions: list[str] | None = None) -> TestCase:
    # every test traces to a feature: fall back to the module's first feature when nothing more specific applies
    feature = feature or (ctx.features[0] if ctx.features else None)
    feature_id = feature["feature_id"] if feature else ""
    feature_name = feature["name"] if feature else ctx.module["name"]
    submodule = (feature or {}).get("submodule") or ctx.module["name"]
    return TestCase(
        test_case_id="", module=ctx.module["name"], submodule=submodule, feature_id=feature_id,
        feature_name=feature_name, test_scenario=scenario,
        preconditions=preconditions or "Application is running against a test database with synthetic data.",
        test_data=test_data or "Synthetic values only.", detailed_steps=_steps(*steps),
        expected_result=expected, test_category=category, priority=priority, severity=severity,
        source_reference=source, related_api=related_api, business_rule=rule,
        automation_feasibility=feasibility, execution_status=EXECUTION_STATUS_DEFAULT,
        module_id=ctx.module["id"], sheet=TEST_SHEET,
        open_questions=questions or [],
        links=_with_feature(links or {"features": [], "fields": [], "apis": [], "rules": [],
                                      "workflows": [], "entities": [], "integrations": []}, feature_id),
    )


def _with_feature(links: dict, feature_id: str) -> dict:
    """The Feature ID column and the feature link must agree, including when a fallback feature was used."""
    if feature_id and feature_id not in links.get("features", []):
        links = {**links, "features": [*links.get("features", []), feature_id]}
    return links


# ----------------------------------------------------------------------------- screens
def _screen_tests(ctx: _Ctx) -> list[TestCase]:
    out: list[TestCase] = []
    nav = {n["path"]: n["label"] for n in ctx.rec.get("screens_nav", [])}
    for feature in ctx.features:
        if feature.get("kind") != "Screen":
            continue
        path = feature["name"].rsplit(" ", 1)[-1]
        source = feature["source_refs"][0] if feature.get("source_refs") else ""
        linked = feature.get("api_ids", [])
        consumer_text = (", ".join(f"{a['method']} {a['path']}" for a in ctx.rec.get("apis", []) if a["api_id"] in linked)
                         or "")
        guard = feature.get("guard", "")
        if guard and re.search(r"Public|Guest|Anonymous", guard):
            sign_in = f"Open the browser without signing in (the route guard {guard} allows visitors)."
        elif guard:
            sign_in = f"Sign in as a synthetic user that the route guard {guard} lets through."
        else:
            sign_in = "Sign in if the screen requires it (no route guard was found in the code)."
        out.append(_base(ctx, scenario=f"Verify screen {path} loads and shows its data",
                         category="Functional", priority="High", severity="Medium",
                         steps=[sign_in, f"Navigate to {path}.",
                                "Observe the displayed content and any loading state."],
                         expected=(f"Screen {path} renders without errors and shows the data returned by: {consumer_text}."
                                   if consumer_text else
                                   f"Screen {path} renders without errors. No data call is found in its source, so only rendering is checked."),
                         source=source, feature=feature, feasibility="Medium",
                         related_api=consumer_text if linked else ""))
        if guard and not re.search(r"Public|Guest|Anonymous", guard):
            out.append(_base(ctx, scenario=f"Verify screen {path} is not shown to a visitor who is not signed in",
                             category="Authentication", priority="High", severity="High",
                             steps=["Sign out, or open a private browser window.", f"Navigate to {path}."],
                             expected=f"The route guard {guard} does not show {path}; the visitor is sent to the "
                                      "sign-in screen or sees an access message.",
                             source=source, feature=feature, feasibility="High"))
        label = nav.get(path)
        if label:
            out.append(_base(ctx, scenario=f"Verify navigation link '{label}' opens {path}",
                             category="Functional", priority="Low", severity="Low",
                             steps=["Open a page that contains the navigation menu.", f"Click '{label}'."],
                             expected=f"The browser opens {path} and the screen title or content matches the feature.",
                             source=source, feature=feature, feasibility="Medium"))
        if any(op in ("Create", "Update", "Delete", "Approve", "Reject", "Cancel") for op in feature.get("operations", [])):
            for op in [o for o in feature.get("operations", []) if o in ("Create", "Update", "Delete", "Approve", "Reject", "Cancel")]:
                out.append(_base(ctx, scenario=f"Verify {op} action on {path} completes and updates the UI",
                                 category="Functional", priority="High", severity="High",
                                 steps=[f"Navigate to {path}.", f"Trigger the {op.lower()} action with valid synthetic data.",
                                        "Observe the confirmation and the refreshed list or detail view."],
                                 expected=f"The {op.lower()} operation completes; the UI reflects the change without a page error.",
                                 source=source, feature=feature, feasibility="Medium"))
    return out


# ----------------------------------------------------------------------------- APIs
def _api_tests(ctx: _Ctx) -> list[TestCase]:
    out: list[TestCase] = []
    for api in ctx.rec.get("apis", []):
        endpoint = f"{api['method']} {api['path']}"
        source = api.get("source_ref", "")
        feature = _feature_for_api(ctx.rec, api["api_id"])
        status = api.get("status_code")
        mutating = api["method"] in ("POST", "PUT", "PATCH", "DELETE", "ANY")
        roles = api.get("roles", [])
        auth = api.get("auth_required", "Not evidenced")
        # denyAll(): nobody may call it, so there is no successful call, no payload check and no allowed role to test
        denied = bool(api.get("denied"))
        if auth == "No":
            sign_in = "No sign-in is needed: send the request without a session token."
        elif roles:
            sign_in = f"Sign in as a synthetic user with role {' or '.join(roles)} and keep its session token."
        elif auth == "Yes":
            sign_in = "Sign in as any synthetic user and keep its session token."
        else:
            sign_in = "Sign in as a synthetic user if the endpoint requires it (the code does not say)."
        expected_success = (f"Request to {endpoint} is accepted and returns status {status} with the expected body."
                            if status else f"Request to {endpoint} is accepted and returns a 2xx success response. "
                                            "The exact status code is not declared in source; confirm it.")
        test_data = "Synthetic payload that satisfies every mandatory field." if mutating else "No request body."
        if not denied:
            out.append(_base(ctx, scenario=f"Verify {endpoint} accepts a valid request", category="API",
                             priority="High", severity="High",
                             steps=[sign_in, f"Send {endpoint} with the synthetic payload.",
                                    "Check the status code and response body."],
                             expected=expected_success, source=source, feature=feature,
                             related_api=endpoint, test_data=test_data, feasibility="High",
                             links={"features": [feature["feature_id"]] if feature else [], "fields": [],
                                    "apis": [api["api_id"]], "rules": [], "workflows": [], "entities": [],
                                    "integrations": []}))
        if mutating and ctx.rec.get("fields") and not denied:
            out.append(_base(ctx, scenario=f"Verify {endpoint} rejects an invalid payload", category="API negative",
                             priority="High", severity="High",
                             steps=[sign_in,
                                    f"Send {endpoint} with a payload missing a mandatory field or with a wrong data type.",
                                    "Check the status code and whether any record changed."],
                             expected=f"Request to {endpoint} is rejected with a client error (4xx) and no data is changed.",
                             source=source, feature=feature, related_api=endpoint,
                             test_data="Synthetic payload with one mandatory field omitted.", feasibility="High",
                             links={"features": [feature["feature_id"]] if feature else [], "fields": [],
                                    "apis": [api["api_id"]], "rules": [], "workflows": [], "entities": [],
                                    "integrations": []}))
        if api["auth_required"] == "Yes":
            out.append(_base(ctx, scenario=f"Verify {endpoint} rejects an unauthenticated request", category="Authentication",
                             priority="Critical", severity="Critical",
                             steps=[f"Send {endpoint} without any session token.", "Check the status code and whether data changed."],
                             expected=f"Request to {endpoint} without a token is rejected with 401 Unauthorized, and no data is changed.",
                             source=source, feature=feature, related_api=endpoint, feasibility="High",
                             links={"features": [feature["feature_id"]] if feature else [], "fields": [],
                                    "apis": [api["api_id"]], "rules": [], "workflows": [], "entities": [], "integrations": []}))
        elif api["auth_required"] == "No":
            rule_at = f" (public by the rule at {api['auth_source']})" if api.get("auth_source") else ""
            out.append(_base(ctx, scenario=f"Verify {endpoint} works without signing in", category="Authentication",
                             priority="High", severity="High",
                             steps=[f"Send a valid {endpoint} request without any session token.",
                                    "Check the status code and the response body."],
                             expected=f"Request to {endpoint} is accepted without a token{rule_at}; the response is the "
                                      f"same as for a signed-in user, and no 401 or 403 is returned.",
                             source=source, feature=feature, related_api=endpoint, feasibility="High",
                             links={"features": [feature["feature_id"]] if feature else [], "fields": [],
                                    "apis": [api["api_id"]], "rules": [], "workflows": [], "entities": [], "integrations": []}))
        else:
            question = (f"{endpoint}: no authentication evidence in source; confirm expected status for an "
                        f"unauthenticated request.")
            out.append(_base(ctx, scenario=f"Verify {endpoint} authentication behaviour", category="Authentication",
                             priority="High", severity="High",
                             steps=[f"Send {endpoint} without any session token.", "Record the status code returned."],
                             expected="Requires clarification: the expected response for an unauthenticated request "
                                      "is not evidenced in the source.",
                             source=source, feature=feature, related_api=endpoint, feasibility="High",
                             questions=[question],
                             links={"features": [feature["feature_id"]] if feature else [], "fields": [],
                                    "apis": [api["api_id"]], "rules": [], "workflows": [], "entities": [], "integrations": []}))
        if denied:
            out.append(_base(ctx, scenario=f"Verify {endpoint} is refused to every user", category="Authorization",
                             priority="Critical", severity="Critical",
                             steps=["Sign in as a synthetic user with the widest role available.", f"Send {endpoint}."],
                             expected=f"Request to {endpoint} is rejected with 403 Forbidden for every user (denyAll).",
                             source=source, feature=feature, related_api=endpoint, feasibility="High",
                             links={"features": [feature["feature_id"]] if feature else [], "fields": [],
                                    "apis": [api["api_id"]], "rules": [], "workflows": [], "entities": [], "integrations": []}))
        if roles and not denied:  # any one of the listed roles is allowed, so the refused user is one with none of them
            allowed = " or ".join(roles)
            out.append(_base(ctx, scenario=f"Verify {endpoint} rejects a signed-in user who is not {allowed}",
                             category="Authorization", priority="Critical", severity="Critical",
                             steps=[f"Sign in as a synthetic user whose role is none of: {', '.join(roles)}.",
                                    f"Send {endpoint}.", "Check the status code."],
                             expected=f"Request to {endpoint} is rejected with 403 Forbidden because the user is not "
                                      f"{allowed}, and no data is changed.",
                             source=source, feature=feature, related_api=endpoint, feasibility="High",
                             links={"features": [feature["feature_id"]] if feature else [], "fields": [],
                                    "apis": [api["api_id"]], "rules": [], "workflows": [], "entities": [], "integrations": []}))
    return out


# ----------------------------------------------------------------------------- fields
STYLE_PROPS = frozenset({"style", "className", "class", "sx", "css", "ref", "key", "variant", "size", "color"})


def _component_prop_tests(ctx: _Ctx) -> list[TestCase]:
    """One functional test per prop a UI component receives: the value passed in must be the value shown."""
    out: list[TestCase] = []
    for feature in ctx.features:
        component = feature.get("component") or feature.get("name", "component")
        source = (feature.get("source_refs") or [""])[0]
        for prop in feature.get("props", []):
            if prop in STYLE_PROPS:
                continue  # styling props change the look, not a value a tester can read
            if prop.startswith("on") and prop[2:3].isupper():  # an event handler: it must be called, once
                scenario = f"Verify {component} calls '{prop}' when the user acts on it"
                steps = [f"Render {component} with a test function as '{prop}'.", "Perform the user action once."]
                expected = f"The function passed as '{prop}' is called exactly once."
                data = f"A test function for '{prop}'."
            elif prop == "children":
                scenario = f"Verify {component} renders the content placed inside it"
                steps = [f"Render {component} with synthetic text inside it.", "Check the rendered output."]
                expected = f"{component} shows the synthetic text that was placed inside it."
                data = "Synthetic text as children."
            else:
                scenario = f"Verify {component} shows the value of prop '{prop}'"
                steps = [f"Render {component} with a synthetic value for '{prop}'.", "Check the rendered output."]
                expected = f"{component} renders the value passed in '{prop}' in its output."
                data = f"Synthetic value for '{prop}'."
            out.append(_base(ctx, scenario=scenario, category="Functional", priority="Medium", severity="Medium",
                             steps=steps, expected=expected, source=source, feature=feature,
                             test_data=data, feasibility="High"))
    return out


def _client_call_tests(ctx: _Ctx) -> list[TestCase]:
    """One request test per call the app makes to an API outside this repository. The test checks only what the app
    sends; the response belongs to that API and is outside this analysis."""
    out: list[TestCase] = []
    for call in ctx.rec.get("client_calls", []):
        request = f"{call['method']} {call['path']}"
        owner = call.get("owner") or "the app"
        out.append(_base(ctx, scenario=f"Verify {owner} sends {request}", category="API", priority="Medium",
                         severity="Medium",
                         steps=[f"Trigger the action in {owner} that makes this call.",
                                "Capture the outgoing request.", "Check its method, path and parameters."],
                         expected=f"The app sends {request} to its configured API base URL.",
                         source=call["source_ref"], related_api=request,
                         preconditions="The app is configured with its API base URL.",
                         test_data="Synthetic input for the parameters of this action.", feasibility="High"))
    return out


def _field_feature(ctx: _Ctx, field_: dict) -> dict | None:
    """Screen that renders the field's form: the route whose component is the form's file (InvoiceForm.jsx),
    else any feature from the same file, else the module's first feature."""
    file = _file_of(field_.get("source_ref", ""))
    stem = file.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    by_component = next((f for f in ctx.features if f.get("component") and f["component"] == stem), None)
    return by_component or _feature_for_file(ctx.rec, file) or (ctx.features[0] if ctx.features else None)


def _field_tests(ctx: _Ctx) -> list[TestCase]:
    out: list[TestCase] = []
    seen_fields: set[tuple[str, str]] = set()
    for f in ctx.rec.get("fields", []):
        key = (f["form_name"], f["name"])
        if key in seen_fields:
            continue
        seen_fields.add(key)
        feature = _field_feature(ctx, f)
        label = f.get("label") or f["name"]
        source = f.get("source_ref", "")
        field_link = {"features": [feature["feature_id"]] if feature else [], "fields": [f["field_id"]],
                      "apis": [], "rules": [], "workflows": [], "entities": [], "integrations": []}
        from_frontend = f.get("source") == "Frontend form"
        if from_frontend:  # backend DTO/schema fields share the same concept; their positive case would duplicate the form's
            out.append(_base(ctx, scenario=f"Verify '{label}' accepts a valid value in {f['form_name']}",
                             category="Field validation", priority="Medium", severity="Medium",
                             steps=[_form_step(f['form_name']), f"Enter a valid synthetic value in '{label}'.",
                                    "Submit the form."],
                             expected=f"Value is accepted; no validation message is shown for '{label}'.",
                             source=source, feature=feature, feasibility="High", links=field_link,
                             test_data=_sample_value(f)))
        if f.get("required") == "Yes":
            out.append(_base(ctx, scenario=f"Verify mandatory field '{label}' blocks submission when empty",
                             category="Negative", priority="High", severity="Medium",
                             steps=[_form_step(f['form_name']), f"Leave '{label}' empty.", "Submit the form."],
                             expected=f"Form is not submitted and a required-field message is shown for '{label}'.",
                             source=source, feature=feature, feasibility="High", links=field_link,
                             test_data="Empty value."))
        for case in text_partitions(f):
            if case.valid:
                continue
            out.append(_negative_case(ctx, f, label, case, source, feature, field_link))
        for case in boundary_cases(f):
            out.append(_boundary_case(ctx, f, label, case, source, feature, field_link))
        if from_frontend and f.get("html_type", "text") in ("text", "textarea", "email"):
            inj = injection_case()
            out.append(_base(ctx, scenario=f"Verify '{label}' handles script and SQL metacharacters safely",
                             category="Injection", priority="High", severity="High",
                             steps=[_form_step(f['form_name']), f"Enter the synthetic payload in '{label}'.",
                                    "Submit and observe the response and the stored value."],
                             expected=f"The script and SQL text in '{label}' are rejected or stored as plain text; no script runs and no database error is shown.",
                             source=source, feature=feature, feasibility="Medium", links=field_link,
                             test_data=inj.value))
    return out


def _invalid_sample(f: dict) -> str:
    """One invalid synthetic value for a field: empty when mandatory, else the first invalid partition or boundary."""
    if f.get("required") == "Yes":
        return ""
    for case in boundary_cases(f) + text_partitions(f):
        if not case.valid:
            return case.value
    return ""


def _pairwise_tests(ctx: _Ctx) -> list[TestCase]:
    """Pairwise combinations of valid and invalid values per frontend form (at most six fields per form)."""
    out: list[TestCase] = []
    by_form: dict[str, list[dict]] = {}
    for f in ctx.rec.get("fields", []):
        if f.get("source") == "Frontend form":
            by_form.setdefault(f["form_name"], []).append(f)
    for form_name, fields_ in by_form.items():
        fields_ = fields_[:6]
        if len(fields_) < 2:
            continue
        feature = _field_feature(ctx, fields_[0])
        source = fields_[0].get("source_ref", "")
        for row in pairwise_rows(len(fields_)):
            names = [f.get("label") or f["name"] for f in fields_]
            states = ", ".join(f"'{names[i]}' {'valid' if bit else 'invalid'}" for i, bit in enumerate(row))
            data = "; ".join(f"{names[i]}={_sample_value(fields_[i]) if bit else (_invalid_sample(fields_[i]) or '(empty)')!s}"
                             for i, bit in enumerate(row))
            all_valid = all(row)
            link = {"features": [feature["feature_id"]] if feature else [],
                    "fields": [f["field_id"] for f in fields_], "apis": [], "rules": [], "workflows": [],
                    "entities": [], "integrations": []}
            out.append(_base(
                ctx, scenario=f"Verify form {form_name} combination: {states}",
                category="Functional" if all_valid else "Negative", priority="Medium",
                severity="Medium",
                steps=[_form_step(form_name), f"Enter the values: {data}.", "Submit the form."],
                expected=(f"Form {form_name} is submitted and the record is saved." if all_valid else
                          f"Form {form_name} is not saved. Each invalid field shows its validation message; valid fields keep their values."),
                source=source, feature=feature, feasibility="High", links=link, test_data=data))
    return out


def _sample_value(f: dict) -> str:
    return "qa.user@example.com" if f.get("html_type") == "email" else "QA sample"


def _negative_case(ctx, f, label, case, source, feature, link) -> TestCase:
    return _base(ctx, scenario=f"Verify '{label}' rejects {case.label}", category="Negative", priority="Medium",
                 severity="Medium",
                 steps=[_form_step(f['form_name']), f"Enter '{case.value}' in '{label}'.", "Submit the form."],
                 expected=f"Value is rejected with a validation message for '{label}'; the form is not submitted.",
                 source=source, feature=feature, feasibility="High", links=link, test_data=case.value)


def _boundary_case(ctx, f, label, case: Case, source, feature, link) -> TestCase:
    category = "Boundary"
    expected = (f"'{label}' accepts the value and saves it." if case.valid
                else f"Value is rejected or truncated by the form for '{label}'; the form does not accept the out-of-range value.")
    shown = case.value if len(case.value) <= 60 else f"{case.value[:10]}... ({len(case.value)} characters, synthetic)"
    return _base(ctx, scenario=f"Verify '{label}' boundary: {case.label}", category=category,
                 priority="Medium", severity="Medium",
                 steps=[_form_step(f['form_name']), f"Enter {shown} in '{label}'.", "Submit the form."],
                 expected=expected, source=source, feature=feature, feasibility="High", links=link,
                 test_data=shown)


# ----------------------------------------------------------------------------- database
def _entity_tests(ctx: _Ctx) -> list[TestCase]:
    out: list[TestCase] = []
    for e in ctx.rec.get("entities", []):
        source = e.get("source_ref", "")
        table = e.get("table", e["name"])
        link = {"features": [], "fields": [], "apis": [], "rules": [], "workflows": [],
                "entities": [e["entity_id"]], "integrations": []}
        pks = e.get("primary_keys", [])
        if pks:
            out.append(_db_case(ctx, f"Verify primary key of {table} rejects duplicates", table, source,
                                f"Insert two rows into {table} with the same primary key value ({', '.join(pks)}).",
                                f"The second insert into {table} is rejected by the primary key ({', '.join(pks)}).", link))
        for col in e.get("not_null_columns", []):
            if col in pks:
                continue
            out.append(_db_case(ctx, f"Verify NOT NULL on {table}.{col}", table, source,
                                f"Insert a row into {table} with NULL in {col}.",
                                f"The insert is rejected because {col} is NOT NULL.", link))
        for col in e.get("unique_columns", []):
            out.append(_db_case(ctx, f"Verify UNIQUE constraint on {table}.{col}", table, source,
                                f"Insert two rows into {table} with the same value in {col}.",
                                f"The second insert into {table} is rejected by the unique constraint on {col}.", link))
        for fk in e.get("foreign_keys", []):
            out.append(_db_case(ctx, f"Verify foreign key {table}.{fk['column']} -> {fk['ref_table']}",
                                table, source,
                                f"Insert a row into {table} whose {fk['column']} references a missing {fk['ref_table']} row.",
                                f"The insert into {table} is rejected: {fk['column']} must match an existing {fk['ref_table']} row.", link))
    return out


def _db_case(ctx, scenario, table, source, step, expected, link, feature=None) -> TestCase:
    if feature is None:
        entity = next((e for e in ctx.rec.get("entities", []) if e["entity_id"] in link.get("entities", [])), None)
        feature = _entity_feature(ctx, entity["name"]) if entity else None
    return _base(ctx, scenario=scenario, category="Database", priority="High", severity="High", feature=feature,
                 steps=["Connect to the test database with a synthetic account.", step,
                        "Check the database error and the table row count."],
                 expected=expected, source=source, feasibility="High", links=link,
                 preconditions=f"Test database contains table {table}; no conflicting synthetic rows exist.",
                 test_data="Synthetic values only.")


# ----------------------------------------------------------------------------- business rules
def _rule_tests(ctx: _Ctx) -> list[TestCase]:
    out: list[TestCase] = []
    for rule in ctx.rec.get("rules", []):
        source = rule.get("source_ref", "")
        is_exception = rule.get("kind") == "Exception"
        text = rule["text"].strip().rstrip(":. ")  # display form: "Email already registered:" -> "Email already registered"
        link = {"features": [], "fields": [], "apis": [], "rules": [rule["rule_id"]], "workflows": [],
                "entities": [], "integrations": []}
        out.append(_base(ctx, scenario=f"Verify business rule: {text}",
                         category="Negative" if is_exception else "Functional",
                         priority="High" if is_exception else "Medium", severity="High" if is_exception else "Medium",
                         steps=[f"Prepare a synthetic input that breaks the rule: {text}",
                                "Submit it through the API or UI.",
                                "Check the error and that no change is stored."],
                         expected=(f"Input that breaks the rule ('{text}') is rejected, and no change is stored. "
                                   "Valid input is still accepted." if is_exception else
                                   f"Input that meets the rule ('{text}') is accepted; input that breaks it is rejected."),
                         source=source, feature=_feature_for_file(ctx.rec, _file_of(source)), rule=rule["text"],
                         feasibility="High", links=link))
    return out


# ----------------------------------------------------------------------------- workflows
def _workflow_tests(ctx: _Ctx) -> list[TestCase]:
    out: list[TestCase] = []
    for wf in ctx.rec.get("workflows", []):
        source = (wf.get("source_refs") or [""])[0]
        workflow_feature = next((f for f in ctx.features if f["name"] == f"Workflow: {wf['name']}"), None)
        link = {"features": [workflow_feature["feature_id"]] if workflow_feature else [], "fields": [], "apis": [],
                "rules": [], "workflows": [wf["workflow_id"]], "entities": [], "integrations": []}
        states = wf.get("states", [])
        if states:
            out.append(_base(ctx, scenario=f"Verify lifecycle of {wf['name']} through states {', '.join(states)}",
                             category="E2E", priority="High", severity="High",
                             steps=["Create a synthetic record in its initial state.",
                                    "Apply each evidenced transition in order.",
                                    "Check the state after each step."],
                             expected=f"Record moves through the evidenced states ({' -> '.join(states)}); "
                                      "each transition is applied only from a permitted state.",
                             source=source, feature=None, feasibility="Low", links=link))
        for transition in wf.get("transitions", [])[:12]:
            verb = transition.split(" -> ")[0]
            target = transition.split(" -> ")[1].split(" (")[0] if " -> " in transition else "not evidenced"
            if target == "not evidenced":
                question = f"{wf['name']}: target state for '{verb}' is not evidenced; confirm the lifecycle."
                out.append(_base(ctx, scenario=f"Verify transition '{verb}' in {wf['name']}", category="E2E",
                                 priority="High", severity="High",
                                 steps=[f"Apply '{verb}' to a synthetic record in a permitted source state.", "Check the resulting state."],
                                 expected="Requires clarification: the resulting state is not evidenced in source.",
                                 source=source, feasibility="Low", links=link, questions=[question]))
                continue
            out.append(_base(ctx, scenario=f"Verify transition '{verb}' moves the record to {target}",
                             category="E2E", priority="High", severity="High",
                             steps=[f"Put a synthetic record in a state that permits '{verb}'.",
                                    f"Apply '{verb}'.", "Check the state."],
                             expected=f"Record state becomes {target}.", source=source, feasibility="Medium", links=link))
            out.append(_base(ctx, scenario=f"Verify '{verb}' is refused from a state that does not permit it",
                             category="Workflow", priority="High", severity="Medium",
                             steps=[f"Put a synthetic record in a state that does not permit '{verb}'.",
                                    f"Apply '{verb}'.", "Check the error and the state."],
                             expected=f"Transition '{verb}' is refused and the record state is unchanged.",
                             source=source, feasibility="Medium", links=link))
    return out


# ----------------------------------------------------------------------------- integrations
def _integration_tests(ctx: _Ctx) -> list[TestCase]:
    out: list[TestCase] = []
    for ext in ctx.rec.get("external", []):
        source = ext.get("source", "")
        out.append(_base(ctx, scenario=f"Verify integration with {ext.get('name', 'external service')}",
                         category="Integration", priority="Medium", severity="High",
                         steps=["Trigger the feature that calls the external service with synthetic data.",
                                "Observe the outbound call and the response handling."],
                         expected=f"The application calls {ext.get('name')} ({ext.get('category', 'external')}); "
                                  "the success and failure responses are handled as the implementation defines "
                                  "(confirm the expected failure behaviour).",
                         source=source, feasibility="Low",
                         links={"features": [], "fields": [], "apis": [], "rules": [], "workflows": [],
                                "entities": [], "integrations": [ext.get("name", "")]}))
    seen_endpoints: set[str] = set()
    for api in ctx.rec.get("apis", []):
        if not api.get("consumers") or api["api_id"] in seen_endpoints:
            continue
        seen_endpoints.add(api["api_id"])
        endpoint = f"{api['method']} {api['path']}"
        feature = _feature_for_api(ctx.rec, api["api_id"])
        out.append(_base(ctx, scenario=f"Verify client integration with {endpoint}",
                         category="Integration", priority="High", severity="High",
                         steps=[f"Open a screen that calls {endpoint} (called from: {', '.join(api['consumers'][:2])}).",
                                "Trigger the call with synthetic data.", "Check the data shown and any error message."],
                         expected=f"The screen shows the data returned by {endpoint}; a failed response shows an error to the user.",
                         source=api.get("source_ref", ""), feature=feature, related_api=endpoint,
                         feasibility="Medium",
                         links={"features": [feature["feature_id"]] if feature else [], "fields": [],
                                "apis": [api["api_id"]], "rules": [], "workflows": [], "entities": [],
                                "integrations": []}))
    return out


# ----------------------------------------------------------------------------- IDs
def _assign_ids(tests: list[TestCase], kb: KnowledgeBase) -> None:
    """Module-scoped IDs (EMP-001) restart per module; API, DB, E2E, INT, AUTH and SEC are global."""
    module_counter: dict[str, int] = {}
    family_counter: dict[str, int] = {}
    code_by_id = {m.module_id: m.code for m in kb.modules}
    for tc in tests:
        family = ID_FAMILY_BY_CATEGORY.get(tc.test_category)
        if family:
            family_counter[family] = family_counter.get(family, 0) + 1
            tc.test_case_id = f"{family}-{family_counter[family]:03d}"
        else:
            code = code_by_id.get(tc.module_id, "MOD")
            module_counter[code] = module_counter.get(code, 0) + 1
            tc.test_case_id = f"{code}-{module_counter[code]:03d}"
