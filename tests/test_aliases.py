"""Frontend and backend names for one business area merge into one module; unrelated names stay apart."""
from autotest_architect.config import Config
from autotest_architect.orchestrator import Orchestrator

CONTROLLER = """package com.example.auth;

import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/auth")
public class AuthController {
    private final AuthService authService;

    public AuthController(AuthService authService) { this.authService = authService; }

    @PostMapping("/login")
    public Object login(@RequestBody Object body) {
        return authService.login(body);
    }
}
"""

SERVICE = """package com.example.auth;

public class AuthService {
    public Object login(Object body) { return null; }
}
"""

LOGIN_PAGE = """import api from '../services/api';

export default function LoginPage() {
  const submit = () => api.post('/auth/login', { user: 'x' });
  return <form onSubmit={submit}><input name="user" /></form>;
}
"""

API_CLIENT = """import axios from 'axios';
const api = axios.create({ baseURL: '/api' });
export default api;
"""

APP = """import { Routes, Route } from 'react-router-dom';
import LoginPage from './pages/LoginPage';
export default function App() {
  return <Routes><Route path="/login" element={<LoginPage />} /></Routes>;
}
"""


def _write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_login_page_and_auth_controller_form_one_module(tmp_path):
    project = tmp_path / "app"
    _write(project, "backend/src/main/java/com/example/auth/AuthController.java", CONTROLLER)
    _write(project, "backend/src/main/java/com/example/auth/AuthService.java", SERVICE)
    _write(project, "frontend/src/pages/LoginPage.jsx", LOGIN_PAGE)
    _write(project, "frontend/src/services/api.js", API_CLIENT)
    _write(project, "frontend/src/App.jsx", APP)
    result = Orchestrator(Config(project_root=project, output_dir=tmp_path / "out", resume=False)).run()
    keys = [m.key for m in result.kb.modules]
    assert "login" not in keys, keys
    assert "auth" in keys, keys
    auth = next(m for m in result.kb.modules if m.key == "auth")
    assert "Frontend" in auth.layers and "Backend" in auth.layers, auth.layers


def test_unrelated_names_are_not_merged(tmp_path):
    project = tmp_path / "app"
    _write(project, "backend/src/main/java/com/example/auth/AuthController.java", CONTROLLER)
    _write(project, "backend/src/main/java/com/example/auth/AuthService.java", SERVICE)
    result = Orchestrator(Config(project_root=project, output_dir=tmp_path / "out", resume=False)).run()
    assert [m.key for m in result.kb.modules] == ["auth"]


ENTITY = """package com.example.patients;

import jakarta.persistence.*;

@Entity
@Table(name = "patients")
public class Patient {
    @Id
    private Long id;
    private String fullName;
}
"""


def test_structure_only_jpa_entity_is_a_catalogue_table(tmp_path):
    project = tmp_path / "app"
    _write(project, "backend/src/main/java/com/example/patients/Patient.java", ENTITY)
    result = Orchestrator(Config(project_root=project, output_dir=tmp_path / "out", resume=False)).run()
    tables = [c for c in result.kb.catalogue if c["type"] == "Table"]
    assert any(c["name"] == "patients" for c in tables), [c["name"] for c in tables]
    table = next(c for c in tables if c["name"] == "patients")
    # Spring Boot stores the field fullName in the column full_name (its default physical naming)
    assert any(col["name"] == "full_name" for col in table["details"]["columns"])
