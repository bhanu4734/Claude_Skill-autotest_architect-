"""Flutter / Dart discovery: screens, HTTP calls, base URLs, and the limitations that must stay visible."""
from pathlib import Path

from autotest_architect.config import Config
from autotest_architect.discovery.common import singular
from autotest_architect.orchestrator import Orchestrator

API_SERVICE = """import 'package:http/http.dart' as http;

class ApiService {
  static String baseUrl = 'https://clinic-api.example.com/api';

  static Future<List<dynamic>> fetchPatients(String clinicId) async {
    final uri = Uri.parse('$baseUrl/clinics/$clinicId/patients');
    final response = await http.get(uri);
    return [];
  }

  static Future<void> approve(String id) async {
    String url = '$baseUrl/approvals/approve?id=$id';
    url += '&force=true';
    final uri = Uri.parse(url);
    await http.post(uri);
  }

  static Future<void> external() async {
    await http.get(Uri.parse('https://maps.example.org/route/data'));
  }

  static Future<void> built() async {
    final unused = Uri.parse('$baseUrl/never/sent');
  }
}
"""

LOGIN_SCREEN = """import 'package:flutter/material.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});
  @override
  State<LoginScreen> createState() => _LoginScreenState();
}
"""

SHARED_BUTTON = """import 'package:flutter/material.dart';

class PrimaryButton extends StatelessWidget {
  const PrimaryButton({super.key});
  @override
  Widget build(BuildContext context) => const SizedBox();
}
"""


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "app"
    _write(project, "pubspec.yaml", "name: app\ndependencies:\n  http: ^1.2.0\n")
    _write(project, "lib/services/api_service.dart", API_SERVICE)
    _write(project, "lib/features/auth/screens/login_screen.dart", LOGIN_SCREEN)
    _write(project, "lib/core/widgets/primary_button.dart", SHARED_BUTTON)
    return project


def _calls(result):
    return {(e.data["method"], e.data["path"]): e for e in result.kb.evidence if e.kind == "api_call"}


def test_http_calls_resolve_base_url_placeholders_and_variables(tmp_path):
    result = Orchestrator(Config(project_root=_project(tmp_path), output_dir=tmp_path / "out", resume=False)).run()
    calls = _calls(result)
    assert ("GET", "/api/clinics/{clinicId}/patients") in calls
    assert ("POST", "/api/approvals/approve") in calls, sorted(calls)
    assert calls[("GET", "/api/clinics/{clinicId}/patients")].data["owner"] == "ApiService"


def test_absolute_urls_keep_their_own_path_and_unsent_urls_are_ignored(tmp_path):
    result = Orchestrator(Config(project_root=_project(tmp_path), output_dir=tmp_path / "out", resume=False)).run()
    paths = {p for _m, p in _calls(result)}
    assert "/route/data" in paths
    assert "/api/never/sent" not in paths


def test_the_api_host_is_reported_as_unverified_external(tmp_path):
    result = Orchestrator(Config(project_root=_project(tmp_path), output_dir=tmp_path / "out", resume=False)).run()
    hosts = [e for e in result.kb.evidence if e.kind == "external" and e.data.get("unverified")]
    assert any(e.data["name"] == "clinic-api.example.com" for e in hosts)


def test_screens_become_modules_and_shared_widgets_do_not(tmp_path):
    result = Orchestrator(Config(project_root=_project(tmp_path), output_dir=tmp_path / "out", resume=False)).run()
    keys = [m.key for m in result.kb.modules]
    assert "auth" in keys
    assert "primary" not in keys and "button" not in keys


def test_plural_words_that_are_already_singular_are_kept():
    assert singular("analytics") == "analytics"
    assert singular("clinics") == "clinic"
    assert singular("employees") == "employee"


def test_each_outside_call_gets_a_request_test_and_no_response_claim(tmp_path):
    result = Orchestrator(Config(project_root=_project(tmp_path), output_dir=tmp_path / "out", resume=False)).run()
    cases = [t for t in result.kb.test_cases if "sends GET /api/clinics/{clinicId}/patients" in t["test_scenario"]]
    assert cases, "the outside call must produce a request-level test"
    assert cases[0]["test_category"] == "API"
    assert "configured API base URL" in cases[0]["expected_result"]
    for t in result.kb.test_cases:
        text = (t["test_scenario"] + " " + t["expected_result"]).lower()
        assert "verified" not in text, t["test_case_id"]
    assert not any(t["test_category"] == "API" and "returns" in t["expected_result"].lower()
                   and "patients" in t["test_scenario"] for t in result.kb.test_cases)


FORM_SCREEN = """import 'package:flutter/material.dart';

class CheckoutScreen extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    return Form(
      child: Column(children: [
        TextFormField(
          decoration: InputDecoration(labelText: 'Email address'),
          keyboardType: TextInputType.emailAddress,
          maxLength: 50,
          validator: (value) {
            if (value == null || value.isEmpty) {
              return 'Enter a valid email';
            }
            return null;
          },
        ),
        ElevatedButton(
          onPressed: () => Navigator.pushNamed(context, '/cart'),
          child: Text('Next'),
        ),
      ]),
    );
  }
}
"""


def test_dart_form_fields_navigation_and_messages_are_found(tmp_path):
    project = tmp_path / "shop"
    _write(project, "pubspec.yaml", "name: shop\ndependencies:\n  flutter:\n    sdk: flutter\n")
    _write(project, "lib/features/checkout/screens/checkout_screen.dart", FORM_SCREEN)
    result = Orchestrator(Config(project_root=project, output_dir=tmp_path / "out", resume=False)).run()
    fields = [e for e in result.kb.evidence if e.kind == "field"]
    assert any(f.data["label"] == "Email address" and f.data["html_type"] == "email" and f.data["max_length"] == 50
               and f.data["required"] == "Yes" for f in fields), [f.data for f in fields]
    assert any(e.kind == "nav" and e.data["path"] == "/cart" for e in result.kb.evidence)
    assert any(e.kind == "rule" and "Enter a valid email" in e.data["text"] for e in result.kb.evidence)
    assert any("email" in f["name"].lower()
               for rec in result.kb.module_records.values() for f in rec.get("fields", []))
