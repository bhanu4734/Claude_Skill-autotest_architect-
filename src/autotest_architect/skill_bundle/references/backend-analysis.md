# Backend analysis

Sources: `src/autotest_architect/discovery/backend_discovery.py`, `go_backend.py`, `structure_analysis.py`

## Endpoints
| Stack | How endpoints are read |
|---|---|
| Flask, FastAPI | Python `ast`: route decorators, `APIRouter(prefix=)`, `Blueprint(url_prefix=)`, verb shortcuts (`bp.get`) |
| Django | `urls.py` `path()` / `re_path()`; DRF `router.register` (CRUD ViewSet) |
| Express | `app/router.<verb>(path)`, mounted prefixes from `app.use('/x', router)` resolved across files |
| NestJS | `@Controller` prefix, verb decorators, global prefix from `app.setGlobalPrefix()` |
| Spring | `@RequestMapping` class prefix, `@GetMapping`, `@PostMapping`, and related annotations |
| ASP.NET Core | `[Route]`, `[controller]` token, `[HttpGet]` and related attributes |
| Go | `mux.HandleFunc("GET /items/{id}", h)` and `HandleFunc("/items", h)`; Gin, Echo and chi style `r.GET("/items", h)` |

`crud_op` is derived from the verb: GET is Read, POST to a collection is Create, PUT/PATCH is Update, DELETE is Delete.
POST to an action path below a resource (`/{id}/approve`) is **Custom action**, not Create.

## Authentication and roles
- `Yes`: an auth decorator or guard is attached to the handler (`login_required`, `@UseGuards(AuthGuard)`,
  `[Authorize]`, `@PreAuthorize`, `authenticate` middleware, `IsAuthenticated`).
- `No`: the source declares anonymous access (`[AllowAnonymous]`, `AllowAny`).
- `Not evidenced`: no declaration found. The workbook asks the team to confirm the expected behaviour; it does not assume.
- Roles come from role decorators and checks (`@Roles('admin')`, `Authorize(Roles="Admin")`, `hasRole('X')`).
  An enum member names the role: `@Roles(Role.Admin)` gives the role Admin, never a role called "Role".
- Spring Security: a class-level `@PreAuthorize` applies to every handler of the controller. The central
  `SecurityFilterChain` rules (`requestMatchers(...).permitAll()`, `.hasAnyRole(...)`, `.authenticated()`,
  `.anyRequest()...`) are read in order and the first rule that matches the method and path decides. The rule's file
  and line are kept, so the report can say where access is decided. An annotation on the handler is more specific and wins.
- Spring also reads `@PreAuthorize("permitAll()")` (public), `hasAnyRole('A','B')` lists, `@Secured({...})`,
  `.access(...)`, `web.ignoring()` (public paths), `denyAll()` (nobody may call it) and the Kotlin `authorize(...)` DSL.
  Role names lose Spring's `ROLE_` prefix.
- Matcher paths held in a constant are resolved: `requestMatchers(AUTH_WHITELIST)` with
  `String[] AUTH_WHITELIST = {"/api/auth/**"}` (also `arrayOf`, `List.of`, a single string constant). A rule whose
  paths cannot be read (a constant from a library, a computed list) is never treated as "every path": it is skipped and
  listed as a limitation. Static-resource and Actuator matchers (`PathRequest.toStaticResources()`) are not app endpoints.
- A controller may be declared on one line (`@RestController public class X {`), and a handler may share its line with
  its annotations. A record or enum declared inside the controller does not hide its handlers.

## Success status
The status a handler answers with is read when the code says it: `@ResponseStatus(HttpStatus.CREATED)`,
`ResponseEntity.created/noContent/status/ok`, Spring handlers without `ResponseEntity` (200), Express
`res.status(201)`, Flask `return body, 201`, FastAPI `status_code=` (else 200), NestJS (POST 201, others 200, or
`@HttpCode`), ASP.NET `CreatedAtAction`/`NoContent`/`Ok`. Tests then expect that exact code. A Kotlin
expression-bodied handler (`fun get(...) = ResponseEntity.ok(...)`) is read from its own expression, never from the next
handler's body.

## One endpoint per method and full path
`/api/v1/users` and `/api/v2/users` are two endpoints, each with its own tests and coverage row. A client call is
matched to the endpoint with the same full path first; only when none exists is the `/api` or version prefix ignored.

## Validation constraints (DTOs and schemas)
- Python pydantic: `Field(..., min_length, max_length, ge, le)`.
- Java/Kotlin: `@NotNull`, `@Size(min, max)`, `@Min`, `@Max`, `@Email`, `@Pattern`.
- C#: `[Required]`, `[MaxLength]`, `[StringLength(max, MinimumLength=)]`, `[Range]`, `[EmailAddress]`.
- TypeScript (class-validator): `@IsNotEmpty`, `@MaxLength`, `@Min`, `@Max`, `@IsEmail`.

## Entities
- JPA and EF Core classes; Django and SQLAlchemy models; Prisma models; SQL `CREATE TABLE`.
- Go: a struct with `gorm:` tags. The table is the GORM default (snake case, plural: `OrderItem` -> `order_items`).

## Business rules
Only what the source states: exception messages (`raise ValueError("...")`, `throw new Error("...")`) and
validation functions named `validate*`, `check*`, `ensure*`, and similar. Each rule keeps its file and line.

## Services and integrations
- Classes ending in Service, Manager, UseCase, Handler, Repository are recorded as services.
- Outside calls: HTTP literals and known SDKs (Stripe, Twilio, SendGrid, AWS, SMTP, Redis, Kafka, RabbitMQ).

## Known limits
- Go route groups and prefixes are not resolved, and handlers in other packages are named as written.
- Ruby, PHP, Rust and Swift servers are not analysed. They are listed as limitations.
