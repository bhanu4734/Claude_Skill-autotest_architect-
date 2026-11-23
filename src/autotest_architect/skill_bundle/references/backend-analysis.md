# Backend analysis

Source: `src/autotest_architect/discovery/backend_discovery.py`

## Endpoints
| Stack | How endpoints are read |
|---|---|
| Flask, FastAPI | Python `ast`: route decorators, `APIRouter(prefix=)`, `Blueprint(url_prefix=)`, verb shortcuts (`bp.get`) |
| Django | `urls.py` `path()` / `re_path()`; DRF `router.register` (CRUD ViewSet) |
| Express | `app/router.<verb>(path)`, mounted prefixes from `app.use('/x', router)` resolved across files |
| NestJS | `@Controller` prefix, verb decorators, global prefix from `app.setGlobalPrefix()` |
| Spring | `@RequestMapping` class prefix, `@GetMapping`, `@PostMapping`, and related annotations |
| ASP.NET Core | `[Route]`, `[controller]` token, `[HttpGet]` and related attributes |

`crud_op` is derived from the verb: GET is Read, POST to a collection is Create, PUT/PATCH is Update, DELETE is Delete.
POST to an action path below a resource (`/{id}/approve`) is **Custom action**, not Create.

## Authentication and roles
- `Yes`: an auth decorator or guard is attached to the handler (`login_required`, `@UseGuards(AuthGuard)`,
  `[Authorize]`, `@PreAuthorize`, `authenticate` middleware, `IsAuthenticated`).
- `No`: the source declares anonymous access (`[AllowAnonymous]`, `AllowAny`).
- `Not evidenced`: no declaration found. The workbook asks the team to confirm the expected behaviour; it does not assume.
- Roles come from role decorators and checks (`@Roles('admin')`, `Authorize(Roles="Admin")`, `hasRole('X')`).
- Django views and ViewSets inherit auth from the function or class they reference.

Attributes that appear **after** the verb attribute belong to the same handler. The window for each handler runs
from the previous handler's end to its signature.

## Validation constraints (DTOs and schemas)
- Python pydantic: `Field(..., min_length, max_length, ge, le)`.
- Java/Kotlin: `@NotNull`, `@Size(min, max)`, `@Min`, `@Max`, `@Email`, `@Pattern`.
- C#: `[Required]`, `[MaxLength]`, `[StringLength(max, MinimumLength=)]`, `[Range]`, `[EmailAddress]`.
- TypeScript (class-validator): `@IsNotEmpty`, `@MaxLength`, `@Min`, `@Max`, `@IsEmail`.

JPA and EF Core entity classes are excluded here; the database engine reports their columns.

## Business rules
Only what the source states:
- Exception messages: `raise ValueError("...")`, `throw new Error("...")`, `throw new ArgumentException("...")`.
- Validation and service functions named `validate*`, `check*`, `can*`, `ensure*`, `calculate*`, `is*`, and similar.
Each rule keeps its file and line. Rules are never invented from names alone.

## Services and integrations
- Classes ending in Service, Manager, UseCase, Handler, Repository are recorded as services.
- External calls: HTTP literals (`requests.get('https://...')`, `axios`, `HttpClient`) and known SDKs
  (Stripe, Twilio, SendGrid, AWS, SMTP, Redis, Kafka, RabbitMQ, Celery, Elasticsearch).

## Known limits
- Prefixes applied across files: Express mounts (nested mounts are followed through each router file),
  the NestJS global prefix from `setGlobalPrefix`, and Flask `register_blueprint(bp, url_prefix=...)`.
  The blueprint is matched by its variable name across the repository; a blueprint whose own constructor sets
  `url_prefix` keeps that prefix.
- Go, Ruby and PHP servers are not analysed. The module is marked Partially Analysed and the limitation is listed.
