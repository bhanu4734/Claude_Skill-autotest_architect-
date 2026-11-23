"""Developer helper: run the full discovery + architecture + documentation pipeline on one project.

Usage: python tests/run_pipeline.py <project> <output> [explanations yes|no] [diagram path]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from autotest_architect.config import Config  # noqa: E402
from autotest_architect.orchestrator import Orchestrator  # noqa: E402

if __name__ == "__main__":
    project, output = Path(sys.argv[1]), Path(sys.argv[2])
    explanations = len(sys.argv) > 3 and sys.argv[3] == "yes"
    diagram = Path(sys.argv[4]) if len(sys.argv) > 4 else None
    result = Orchestrator(Config(project_root=project, output_dir=output, resume=False,
                                 explanations=explanations, diagram_path=diagram)).run()
    kb = result.kb
    print("components:", [(c.name, c.layer, c.confidence) for c in kb.components])
    print("relations:", [(r.source, r.target, r.label, r.confidence) for r in kb.relations])
    print("diagrams:", sorted(kb.diagrams))
    print("findings:")
    for f in kb.architecture_findings:
        print("  ", f["category"], "|", f["item"], "|", f["confidence"])
    print("explanations:", len(kb.explanations))
