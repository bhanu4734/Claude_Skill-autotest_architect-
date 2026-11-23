# Repository discovery

Source: `src/autotest_architect/discovery/repository_discovery.py`

## What is inventoried
- Every file under the project root, except excluded directories (`.git`, `node_modules`, `venv`, `dist`,
  `build`, `bin`, `obj`, `target`, `vendor`, and the output folder itself).
- Files are classified as `source`, `test`, `config`, `doc`, `ci`, `deployment`, `image`, `diagram-source`, or `other`.
  Test files are inventoried but never used as application evidence.
- Languages by file extension. Analysed: Python, JavaScript, TypeScript, Vue, HTML, Java, Kotlin, C#, SQL, Prisma.
  Detected but not analysed: Go, Ruby, PHP, Rust, Dart, Swift. These are reported as limitations.

## Stack detection
- Manifests: `package.json`, `requirements*.txt`, `pyproject.toml`, `Pipfile`, `pom.xml`, `build.gradle(.kts)`, `*.csproj`.
- Source imports as a fallback (for example `from django`, `@angular/core`, `org.springframework`).
- Docker compose services give database and infrastructure technologies.

## Configuration and secrets
- `.env` files: variable **names** only. Values are never read into the report.
- Application code: `process.env.X`, `os.environ`, `System.getenv`, `@Value("${x}")` give names.
- Credential-like settings (password, secret, api key, token, private key, connection-string password) are
  reported by file, line and key with the value masked as `********`.

## Entry points, CI and deployment
- Entry points by name (`main.py`, `manage.py`, `server.js`, `Program.cs`, `*Application.java`).
- CI files (`.github/workflows`, `.gitlab-ci.yml`, `Jenkinsfile`) and deployment files (Dockerfile, compose, k8s, Helm).

## Architecture diagram candidates
Image and diagram-source files whose names suggest architecture (`architecture`, `diagram`, `erd`, `data-flow`) are
listed. They are not used automatically; the user decides whether one is the existing diagram.

## Limitations to expect
- Oversized files (over the configured size limit) are skipped and listed.
- Files that cannot be read are listed, not silently ignored.
