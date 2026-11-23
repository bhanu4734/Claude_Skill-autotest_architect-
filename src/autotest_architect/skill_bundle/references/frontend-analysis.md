# Frontend analysis

Source: `src/autotest_architect/discovery/frontend_discovery.py`

## Evidence collected
- **Routes and screens:** `path:` / `path=` values next to a router reference (React Router, Angular, Vue Router).
  The component is taken from the same route block when it is named.
- **Navigation:** `<a href="/x">label</a>`, `routerLink`, and `to=` links with a visible label.
- **Forms and fields:** `<input>`, `<select>`, `<textarea>` and common component tags (TextField, InputNumber,
  DatePicker, mat-select, p-dropdown, and others). Name comes from `name`, `formControlName`, `v-model`
  (including `v-model.number`), `ngModel`, or `id`.
- **Constraints:** `required`, `maxlength`, `minlength`, `min`, `max`, `pattern`, and `type` (email, number, date).
- **Reactive-form validators** in TypeScript: `Validators.required`, `maxLength(n)`, `min(n)`, and similar.
- **Buttons and actions** with visible labels, classified as create, update, delete, approve, search, and so on.
- **Client API calls:** `fetch`, `axios.<verb>`, and HTTP-client calls with a literal or template path.
- **Relative imports:** used to show module dependencies.
- **Role checks** in client code (for example `role === 'admin'`).

## Rules
- A form belongs to the resource it submits to: `<form action="/api/orders">` maps its fields to the `order` module.
  Without an action, the file's folder decides.
- Angular TypeScript files are treated as frontend evidence. Their HTTP calls are never read as server routes.
- Labels come from `<label for>`, a preceding label, `aria-label`, or the placeholder.

## Known limits
- Components built from parameters or spread props may not expose their fields statically.
- Dynamic routes assembled at runtime are not found.
