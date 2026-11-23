# Changelog

## Unreleased
- Removed dead code: unused constants, a test-only helper, an unused state flag, a never-set `disposition` field and branch, the `technique` label, and the unused `ProgressManager.summary`.
- Workbook cells: control characters that Excel refuses are stripped; over-long text is truncated.
- Discovery fixes found by difficult cases: byte-order-marked files, blueprint `url_prefix` at registration, nested Express mounts, lazily loaded Vue route components, multi-line Spring annotations, Spring auth windows, controller resource as the module, and environment-variable placeholders not reported as secrets.
- Explanations-not-requested sheet validates regardless of module count.
- Each per-file analysis is guarded: a failing file is recorded as a limitation naming the file, and the run continues.
- Performance: style copying and traceability indexing cut a 150-module run from 49 to 27 seconds.

## 1.0.0
Initial release.

- Discovery of repository structure, languages and frameworks; configuration and secrets (masked).
- Frontend, backend, database and workflow evidence for Python, JavaScript/TypeScript, Vue, HTML, Java, Kotlin, C#, SQL and Prisma.
- Sequential module processing with a progress manifest; completed, unchanged modules are reused on resume.
- Architecture model, Mermaid sources and PNG renders; comparison with a supplied diagram.
- Module and submodule explanations (20 parts), generated only when requested.
- Test design: equivalence partitions, boundaries, pairwise combinations, state transitions, traceability.
- Coverage statuses, metrics, quality checks, gap list.
- Consolidated 17-worksheet Excel workbook, with embedded images, formatting, and validation after writing.
- Claude Code skill `/autotest-architect` with reference documents and an installer.
