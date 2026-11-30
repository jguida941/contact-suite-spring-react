# REST API and React UI

Use the [endpoint table](#endpoint-summary) for request paths and the [React UI reference](#react-ui-layer-phase-4) for layouts, data fetching, validation, and frontend tests.

## REST API Layer (Phase 2)

### API Snapshot
- **Four REST controllers** expose CRUD endpoints under `/api/v1/{contacts,tasks,appointments,projects}`.
- **Service-level lookup methods** - Controllers use `getAllXxx()` and `getXxxById(id)` service methods for better encapsulation instead of accessing `getDatabase()` directly.
- **DTOs with Bean Validation** (`ContactRequest`, `TaskRequest`, `AppointmentRequest`, `ProjectRequest`) validate input at the HTTP boundary before reaching domain logic.
- **Global exception handling** via `@RestControllerAdvice` maps exceptions to consistent JSON error responses.
- **Custom error controller** ensures ALL errors return JSON, including container-level errors (malformed requests, invalid paths) that bypass Spring MVC exception handling.
- **OpenAPI/Swagger UI** available at `/swagger-ui.html` and `/v3/api-docs` (powered by springdoc-openapi).
- **Enhanced OpenAPI spec**: Controllers use `@Tag`, `@Operation`, and `@ApiResponses` annotations to produce a production-quality spec with `application/json` content types and documented error responses (400/404/409).

### Endpoint Summary
| Resource     | Create (POST)          | Read (GET)                                          | Update (PUT)                | Delete (DELETE)             |
|--------------|------------------------|-----------------------------------------------------|-----------------------------|-----------------------------|
| Contacts     | `/api/v1/contacts`     | `/api/v1/contacts`, `/api/v1/contacts/{id}`         | `/api/v1/contacts/{id}`     | `/api/v1/contacts/{id}`     |
| Tasks        | `/api/v1/tasks`        | `/api/v1/tasks`, `/api/v1/tasks/{id}`               | `/api/v1/tasks/{id}`        | `/api/v1/tasks/{id}`        |
| Appointments | `/api/v1/appointments` | `/api/v1/appointments`, `/api/v1/appointments/{id}` | `/api/v1/appointments/{id}` | `/api/v1/appointments/{id}` |
| Projects     | `/api/v1/projects`     | `/api/v1/projects`, `/api/v1/projects/{id}`         | `/api/v1/projects/{id}`     | `/api/v1/projects/{id}`     |

**Additional Task Operations:**
- `PATCH /api/v1/tasks/{id}/archive` - Archive task (200 OK / 404 Not Found)
- `PATCH /api/v1/tasks/{id}/unarchive` - Unarchive task (200 OK / 404 Not Found)

**Additional Appointment Operations:**
- `PATCH /api/v1/appointments/{id}/archive` - Archive appointment (200 OK / 404 Not Found)
- `PATCH /api/v1/appointments/{id}/unarchive` - Unarchive appointment (200 OK / 404 Not Found)

**Project-Contact Linking Operations:**
- `POST /api/v1/projects/{projectId}/contacts` - Link contact to project (204 No Content / 404 Not Found)
- `GET /api/v1/projects/{projectId}/contacts` - Get all contacts linked to project (200 OK / 404 Not Found)
- `DELETE /api/v1/projects/{projectId}/contacts/{contactId}` - Unlink contact from project (204 No Content / 404 Not Found)

### Query Parameters (Filtering)
| Endpoint                   | Parameter              | Description                    | Example                                  |
|----------------------------|------------------------|--------------------------------|------------------------------------------|
| `GET /api/v1/tasks`        | `?projectId={id}`      | Filter tasks by project        | `/api/v1/tasks?projectId=PROJ001`        |
| `GET /api/v1/tasks`        | `?projectId=none`      | Get unassigned tasks           | `/api/v1/tasks?projectId=none`           |
| `GET /api/v1/tasks`        | `?assigneeId={userId}` | Filter tasks by assignee (UUID) | `/api/v1/tasks?assigneeId=550e8400-e29b-41d4-a716-446655440000` |
| `GET /api/v1/tasks`        | `?status={status}`     | Filter tasks by status         | `/api/v1/tasks?status=TODO`              |
| `GET /api/v1/tasks`        | `?dueBefore={date}`    | Filter tasks due before date   | `/api/v1/tasks?dueBefore=2024-12-31`     |
| `GET /api/v1/tasks`        | `?overdue=true`        | Show only overdue tasks        | `/api/v1/tasks?overdue=true`             |
| `GET /api/v1/appointments` | `?taskId={id}`         | Filter appointments by task    | `/api/v1/appointments?taskId=TASK001`    |
| `GET /api/v1/appointments` | `?projectId={id}`      | Filter appointments by project | `/api/v1/appointments?projectId=PROJ001` |
| `GET /api/v1/projects`     | `?status={status}`     | Filter projects by status      | `/api/v1/projects?status=ACTIVE`         |

### HTTP Status Codes
| Status | Meaning      | When Used                                                                                                                      |
|--------|--------------|--------------------------------------------------------------------------------------------------------------------------------|
| 200    | OK           | GET by ID, PUT update success                                                                                                  |
| 201    | Created      | POST create success                                                                                                            |
| 204    | No Content   | DELETE success                                                                                                                 |
| 400    | Bad Request  | Validation failure, malformed JSON                                                                                             |
| 401    | Unauthorized | Missing/expired JWT or no `auth_token` cookie                                                                                  |
| 403    | Forbidden    | Authenticated user lacks access (per-user isolation, admin override checks on `POST /api/v1/admin/query` / legacy `?all=true`) |
| 404    | Not Found    | Resource with given ID does not exist                                                                                          |
| 409    | Conflict     | Duplicate ID on create or optimistic locking version mismatch                                                                  |

GlobalExceptionHandler and the Spring Security filter chain surface the `401`/`403` rows even for controller methods that do not reference them directly, so API clients always see consistent JSON errors for authentication failures and per-user access violations.

### Validation Strategy (Two Layers)
```mermaid
flowchart TD
    A[HTTP Request] --> B[Bean Validation on DTO]
    B -->|fail| C[400 Bad Request]
    B -->|pass| D[Domain Constructor/Update]
    D -->|fail| C
    D -->|pass| E[Service Layer]
    E --> F[200/201/204 Response]
```
- **Bean Validation** (`@NotBlank`, `@Size`, `@Pattern`, `@FutureOrPresent`) catches invalid input early with user-friendly error messages. DTOs use `@Schema(pattern = ".*\\S.*")` to document non-whitespace requirement in OpenAPI.
- **Path variable validation**: `@NotBlank @Size(min=1, max=10)` on `{id}` path parameters enforces ID constraints (no whitespace-only, max 10 chars). Controllers are annotated with `@Validated` (required for Spring to enforce method-level constraints on `@PathVariable`). OpenAPI spec documents this via `@Parameter(schema=@Schema(minLength=1, maxLength=10, pattern=".*\\S.*"))`.
- **Domain validation** (`Validation.validateLength`, `validateDigits`, `validateDateNotPast`) acts as a backup layer—same rules, same constants.
- DTO constraints use static imports from `Validation.MAX_*` constants to stay in sync with domain rules.

### Controller Tests (MockMvc)
- **ContactControllerTest** (32 tests): 21 @Test + 11-case @ParameterizedTest covering CRUD, validation errors, boundary tests, 404/409 scenarios.
- **TaskControllerTest** (41 tests): 35 @Test + 6-case @ParameterizedTest covering CRUD, validation errors, status/dueDate/projectId fields, boundary tests, 404/409 scenarios.
- **AppointmentControllerTest** (33 tests): 26 @Test + 7-case @ParameterizedTest covering date validation, past-date rejection, ISO 8601 format handling, archive/unarchive operations.
- **ProjectControllerTest** (41 tests): Covering CRUD, validation errors, status filtering, contact linking operations, boundary tests, 404/409 scenarios.
- **GlobalExceptionHandlerTest** (7 tests): Direct unit tests for exception handler methods (`handleIllegalArgument`, `handleNotFound`, `handleDuplicate`, `handleConstraintViolation`, `handleAccessDenied`, `handleHttpRequestMethodNotSupported`).
- **CustomErrorControllerTest** (17 tests): 12 @Test + 5-row CSV @ParameterizedTest for container-level error handling (status codes, JSON content type, message mapping).
- **JsonErrorReportValveTest** (17 tests): Unit tests for Tomcat valve JSON error handling (Content-Length, buffer reset, committed response guards).

### Test Isolation Pattern
Controller tests use reflection to access package-private `clearAll*()` methods on the autowired service:
```java
@BeforeEach
void setUp() throws Exception {
    final Method clearMethod = ContactService.class.getDeclaredMethod("clearAllContacts");
    clearMethod.setAccessible(true);
    clearMethod.invoke(contactService);  // Use autowired service, not getInstance()
}
```

### JsonErrorReportValveTest Scenario Coverage
- `report_successfulResponse_doesNotWriteBody` - Verifies successful responses (status < 400) are not processed.
- `report_committedResponse_doesNotWriteBody` - Verifies already-committed responses are skipped to avoid corruption.
- `report_badRequest_writesJsonBody` - Verifies 400 errors write JSON with correct Content-Type, Content-Length, and message.
- `report_notFound_writesCorrectMessage` - Verifies 404 errors return "Resource not found" message.
- `report_resetBufferThrowsException_returnsEarly` - Verifies valve handles `IllegalStateException` gracefully.
- `report_ioException_handledGracefully` - Verifies IOException during write doesn't throw.
- `report_statusCodeMapping` (parameterized) - Verifies all HTTP status codes map to correct error messages (400→Bad request, 401→Unauthorized, 403→Forbidden, 404→Resource not found, 405→Method not allowed, 415→Unsupported media type, 500→Internal server error, unknown→Error).
- `report_withThrowable_stillWritesJson` - Verifies throwable parameter doesn't affect JSON output.
- `report_statusBelowThreshold_doesNotWriteBody` - Verifies 399 status (below threshold) is not processed.
- `report_exactlyAtThreshold_writesBody` - Verifies 400 status (exactly at threshold) is processed.


## React UI Layer (Phase 4)

### UI Snapshot
- **React 19 + Vite + TypeScript** powers the frontend with fast HMR and type safety.
- **Tailwind CSS v4** provides utility-first styling via the `@theme` directive for CSS-native design tokens.
- **shadcn/ui** components (Button, Card, Table, Sheet, Dialog, etc.) offer accessible, copy-paste primitives built on Radix UI.
- **TanStack Query** handles server state with automatic caching, refetching, and error handling; auth helpers sync profile data with the backend and clear cached queries on logout.
- **React Router v7** manages client-side navigation with a nested route structure and authentication-aware routing (`/login`, `RequireAuth`, `PublicOnlyRoute`).
- **Zod schemas** mirror backend `Validation.java` constants for consistent client-side validation.
- **Settings page** (profile + appearance) and **Help page** (getting started steps, resource links, keyboard shortcuts) provide user customization.

### Stack Architecture
```mermaid
flowchart TD
    A[React 19] --> B[Vite Dev Server]
    B --> C{Request Path}
    C -->|/api/*| D[Proxy to Spring Boot :8080]
    C -->|Static| E[Serve from dist/]
    F[TanStack Query] --> G[lib/api.ts]
    G --> D
    H[React Hook Form] --> I[Zod Schemas]
    I --> J[lib/schemas.ts]
    J --> K[Mirrors Validation.java]
```

### Local Dev Script
- **Recommended**: Use `./scripts/run dev` to launch Spring Boot and the Vite UI in one terminal; add `--db postgres` to start Docker Compose with Postgres.
- **Alternative**: Use `python scripts/dev_stack.py` directly for advanced options like `--frontend-port 4000`, `--backend-goal`, `--skip-frontend-install`, `--docker-compose-file`, `--postgres-url`, etc.
- The helper polls `http://localhost:8080/actuator/health` before starting the frontend, installs `ui/contact-app` dependencies if `node_modules` is missing, and shuts everything down on Ctrl+C.


### App Shell Layout
```
┌─────────────────────────────────────────────────────────────────┐
│ ┌──────────┐ ┌─────────────────────────────────────────────────┐│
│ │  Logo    │ │ TopBar: [Title]              [🔍] [🌙] [👤]    ││
│ ├──────────┤ └─────────────────────────────────────────────────┘│
│ │ Overview │ ┌──────────────────────────────────┬──────────────┐│
│ │ Contacts │ │                                  │              ││
│ │ Tasks    │ │   Content Area                   │   Sheet      ││
│ │ Appts    │ │   (list/table/cards)             │   (details)  ││
│ │          │ │                                  │              ││
│ ├──────────┤ │                                  │              ││
│ │ Settings │ │                                  │              ││
│ │ Help     │ │                                  │              ││
│ └──────────┘ └──────────────────────────────────┴──────────────┘│
└─────────────────────────────────────────────────────────────────┘
```
- **Sidebar** (desktop/tablet): Navigation with icons and labels, collapsible on tablet.
- **TopBar**: Page title, search trigger (Ctrl+K), dark mode toggle, theme switcher, user avatar.
- **Content**: Route-specific views (Overview dashboard, entity tables).
- **Sheet**: Right-hand drawer for viewing/editing entity details without losing list context.

### Responsive Breakpoints
| Breakpoint          | Sidebar                | Navigation            | Drawer            |
|---------------------|------------------------|-----------------------|-------------------|
| Desktop (≥1024px)   | Full width with labels | Left sidebar          | Right sheet       |
| Tablet (768-1023px) | Icons only             | Left sidebar (narrow) | Right sheet       |
| Mobile (<768px)     | Hidden                 | Bottom nav (future)   | Full-screen sheet |

### Theme System
- **5 professional themes**: Slate (default), Ocean (fintech), Forest (productivity), Violet (startup), Zinc (developer tools).
- **Light/dark variants** controlled via `.dark` class on `<html>`.
- **CSS variable architecture** with Tailwind v4 `@theme` directive for semantic tokens.
- **WCAG 2.1 AA compliant** contrast ratios verified for all theme combinations.

### Theme Switching Flow
```mermaid
flowchart LR
    A[User selects theme] --> B[useTheme hook]
    B --> C[Remove old theme-* classes]
    C --> D[Add new theme-* class]
    B --> E[Toggle dark class]
    D --> F[CSS variables update]
    E --> F
    F --> G[UI re-renders with new colors]
```

### File Structure
```
ui/contact-app/
├── src/
│   ├── components/
│   │   ├── layout/           # AppShell, Sidebar, TopBar
│   │   └── ui/               # shadcn/ui components
│   ├── hooks/                # useTheme, useMediaQuery
│   ├── lib/                  # api.ts, schemas.ts, utils.ts
│   ├── pages/                # OverviewPage, ContactsPage, etc.
│   ├── App.tsx               # Router + QueryClient setup
│   ├── index.css             # Tailwind + theme CSS variables
│   └── main.tsx              # React DOM entry
├── components.json           # shadcn/ui configuration
├── package.json              # Dependencies (React 19, Tailwind v4)
├── tsconfig.app.json         # TypeScript config with @/* alias
└── vite.config.ts            # Vite + Tailwind plugin + API proxy
```

### API Integration
```typescript
const METHODS_REQUIRING_CSRF = new Set(['POST', 'PUT', 'PATCH', 'DELETE']);

async function ensureCsrfToken(): Promise<string | null> {
  // Reads XSRF-TOKEN cookie or hits /api/auth/csrf-token if missing
}

async function fetchWithCsrf(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers ?? {});
  const method = (init.method ?? 'GET').toUpperCase();
  if (METHODS_REQUIRING_CSRF.has(method)) {
    const token = await ensureCsrfToken();
    if (token) headers.set('X-XSRF-TOKEN', token);
  }
  return fetch(input, { credentials: 'include', ...init, headers });
}

export const contactsApi = {
  create: (data: ContactRequest) =>
    fetchWithCsrf('/api/v1/contacts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }).then(handleResponse<Contact>),
  // ... get/update/delete re-use fetchWithCsrf
};
```

> **CORS reminder:** Every environment needs explicit origins (no `*`) plus `Access-Control-Allow-Credentials: true`, `Access-Control-Allow-Origin: https://your-spa.example`, `Access-Control-Allow-Headers: Authorization, Content-Type, X-XSRF-TOKEN, X-Request-ID`, and `Access-Control-Expose-Headers: X-Request-ID, X-Trace-ID`. Keep the origin list in source control (nginx/ingress + Spring `CorsRegistry`) so UI deployments and backend configs stay synchronized.

### Validation Alignment
```typescript
// lib/schemas.ts - Zod schemas matching Validation.java constants
export const ValidationLimits = {
  MAX_ID_LENGTH: 10,        // Validation.MAX_ID_LENGTH
  MAX_NAME_LENGTH: 10,      // Validation.MAX_NAME_LENGTH
  MAX_ADDRESS_LENGTH: 30,   // Validation.MAX_ADDRESS_LENGTH
  MAX_TASK_NAME_LENGTH: 20, // Validation.MAX_TASK_NAME_LENGTH
  MAX_DESCRIPTION_LENGTH: 50, // Validation.MAX_DESCRIPTION_LENGTH
  PHONE_LENGTH: 10,         // Validation.PHONE_LENGTH
} as const;

export const contactSchema = z.object({
  id: z.string().min(1).max(ValidationLimits.MAX_ID_LENGTH),
  firstName: z.string().min(1).max(ValidationLimits.MAX_NAME_LENGTH),
  // ...
});
```

### Build Integration
- **Development**: `npm run dev` starts Vite with API proxy to `localhost:8080`.
- **Production**: Maven's `frontend-maven-plugin` runs `npm ci && npm run build` during `prepare-package` phase.
- **Single JAR**: Built UI assets copy to `target/classes/static/` so Spring Boot serves them at `/`.
- **Fast feedback**: `mvn test` runs backend tests only; `mvn package` includes full UI build.
- **Docker required for backend tests**: SpringBootTest/MockMvc/service suites now use Postgres via Testcontainers (`integration` profile). Start Docker before running `mvn test`; without Docker, limit to unit/slice suites or use `-DskipITs=true -Dspring.profiles.active=test` for H2-only slices.

### Frontend Testing ✅
- [x] **Vitest + React Testing Library** - 22 component tests (schemas, forms, pages)
- [x] **Playwright E2E** - 5 tests covering CRUD happy path (list/create/edit/delete)

```bash
cd ui/contact-app
npm run test:run       # Vitest unit/component tests (22 tests)
npm run test:e2e       # Playwright E2E tests (5 tests, starts dev server automatically)
npm run test:coverage  # Vitest with coverage report
```

### Related ADRs
| ADR                                                                  | Title                | Summary                                                  |
|----------------------------------------------------------------------|----------------------|----------------------------------------------------------|
| [ADR-0025](../adrs/ADR-0025-ui-component-library.md)               | UI Component Library | shadcn/ui + Tailwind v4 selection rationale              |
| [ADR-0026](../adrs/ADR-0026-theme-system-and-design-tokens.md)     | Theme System         | CSS variable architecture, 5 themes, WCAG compliance     |
| [ADR-0027](../adrs/ADR-0027-application-shell-layout.md)           | App Shell Layout     | Sidebar + TopBar + Sheet pattern, responsive breakpoints |
| [ADR-0028](../adrs/ADR-0028-frontend-backend-build-integration.md) | Build Integration    | Maven plugin config, phase binding, single JAR output    |
