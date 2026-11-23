# Architecture diagram template

Use this to describe an existing architecture in a form AutoTest Architect can read. Mermaid is recommended.

```mermaid
flowchart LR
  UI[React web app] -->|HTTPS JSON| API[Orders API]
  API -->|SQL| DB[(PostgreSQL)]
  API -->|HTTPS| PAY[Payment gateway]
```

Guidance:

- One node per deployable component, labelled with the name the team uses in code (for example, "Orders API" should match the service name).
- Label each arrow with the protocol or purpose (HTTPS JSON, SQL, events).
- Mark a component that lives in another repository with its own name; the comparison will list it as unverified, not as wrong.
- If you only have an image, keep it: AutoTest Architect embeds it in the workbook, and Claude can record the components it can see.

Manual reading file (used when the supplied diagram is an image). Save as `AutoTest_Report/technical/diagrams/existing_diagram_manual.json`:

```json
{
  "components": ["React web app", "Orders API", "PostgreSQL", "Payment gateway"],
  "relations": [
    ["React web app", "Orders API", "HTTPS JSON"],
    ["Orders API", "PostgreSQL", "SQL"],
    ["Orders API", "Payment gateway", "HTTPS"]
  ],
  "notes": ["Arrow labels on the right are unreadable and were not recorded."]
}
```
