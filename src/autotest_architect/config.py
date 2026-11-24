"""Run configuration for AutoTest Architect."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


# One folder holds everything the user needs. Top level: the interactive report, the workbook and a README.
# Everything the tool needs to resume or audit a run lives in the technical/ subfolder.
OUTPUT_DIR_NAME = "AutoTest_Report"
WORKBOOK_NAME = "AutoTest_Architect_QA_Report.xlsx"
REPORT_NAME = "index.html"
README_NAME = "README.txt"
DOCUMENT_NAME = "AutoTest_Architect_Documentation.docx"
TECHNICAL_DIR_NAME = "technical"

# Directories that are never analysed (dependencies, build output, VCS, tooling, and our own output).
EXCLUDED_DIRS = frozenset({
    ".git", ".hg", ".svn", "node_modules", "bower_components", "venv", ".venv", "env", ".env_dir",
    "__pycache__", ".pytest_cache", ".mypy_cache", "site-packages", "dist", "build", "out", "target",
    "bin", "obj", ".idea", ".vscode", ".vs", "coverage", ".next", ".nuxt", ".angular", ".gradle",
    ".mvn", "vendor", "packages", OUTPUT_DIR_NAME,
})

# Directories that hold tests. They are inventoried but not used as application evidence.
TEST_DIRS = frozenset({"test", "tests", "__tests__", "spec", "specs", "cypress", "e2e", "playwright", "__mocks__"})

MAX_FILE_BYTES = 1_000_000


@dataclass
class Config:
    """Settings for one analysis run against one application repository."""

    project_root: Path
    output_dir: Path | None = None
    diagram_path: Path | None = None
    explanations: bool = False
    resume: bool = True
    read_env: bool = False   # .env files hold secrets: read their contents only when the user says yes
    max_file_bytes: int = MAX_FILE_BYTES
    extra_excluded_dirs: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        self.project_root = Path(self.project_root).resolve()
        if not self.project_root.is_dir():
            raise FileNotFoundError(f"Project directory not found: {self.project_root}")
        if self.output_dir is None:
            self.output_dir = self.project_root / OUTPUT_DIR_NAME
        self.output_dir = Path(self.output_dir).resolve()
        if self.output_dir == self.project_root:
            raise ValueError("Output directory must not be the project root.")
        if self.diagram_path is not None:
            self.diagram_path = Path(self.diagram_path).resolve()

    @property
    def excluded_dirs(self) -> frozenset[str]:
        return EXCLUDED_DIRS | frozenset(self.extra_excluded_dirs)

    @property
    def workbook_path(self) -> Path:
        return self.output_dir / WORKBOOK_NAME

    @property
    def report_path(self) -> Path:
        return self.output_dir / REPORT_NAME

    @property
    def document_path(self) -> Path:
        return self.output_dir / DOCUMENT_NAME

    @property
    def readme_path(self) -> Path:
        return self.output_dir / README_NAME

    @property
    def technical_dir(self) -> Path:
        return self.output_dir / TECHNICAL_DIR_NAME

    @property
    def architecture_dir(self) -> Path:
        """Diagram sources and images. A manual reading of an image diagram is read from here too."""
        return self.technical_dir / "diagrams"

    @property
    def logs_dir(self) -> Path:
        return self.technical_dir / "logs"
