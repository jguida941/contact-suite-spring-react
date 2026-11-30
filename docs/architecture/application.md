# Application architecture

Follow a request from the [React client and REST controllers](api-and-ui.md) through [domain services](domain-services.md) to a JPA store. [Authentication and request tracing](security-and-observability.md) cover the request filters. The [source map](#folder-highlights) links each layer to its implementation and tests.

## Architecture Overview
### Domain Layer (`Contact`)
- Minimal state (ID, first/last name, phone, address) with the `contactId` locked after construction.
- Constructor delegates to setters so validation logic fires in one place.
- Address validation uses the same length helper as IDs/names, ensuring the 30-character maximum cannot drift.

### Validation Layer (`Validation.java`)
- `validateNotBlank(input, label)` - rejects null, empty, and whitespace-only fields with label-specific messages.
- `validateLength(input, label, min, max)` - enforces 1-10 char IDs/names and 1-30 char addresses (bounds are parameters, so future changes touch one file).
- `validateTrimmedLength(...)` / `validateTrimmedLengthAllowBlank(...)` - new helpers that return the trimmed value after enforcing length rules so Contact/Task/Project no longer carry their own `validateAndTrim` helpers.
- `validateDigits(input, label, requiredLength)` - requires digits-only phone numbers with exact length (10 in this project).
- `validateDateNotPast(date, label)` - rejects null dates and any timestamp strictly before now (dates equal to "now" are accepted to avoid millisecond-boundary flakiness), powering the Appointment rules. **Note:** The default uses `Clock.systemUTC()`, so "now" is evaluated in UTC; callers in significantly different timezones should construct dates with UTC awareness. An overload accepting a `Clock` parameter enables deterministic testing of boundary conditions.
- `validateDateNotPast(LocalDate, ...)` + `validateOptionalDateNotPast(...)` - new overloads so LocalDate-based due dates reuse the same source of truth (Task set/update + TaskService getters now funnel through these helpers).
- `validateNotNull(enumValue, label)` - generic enum validation that throws `IllegalArgumentException` if null, used by Project.setStatus() and User roles to consolidate duplicate null checks.
- These helpers double as both correctness logic and security filtering.

### Service Layer (`ContactService`)
- Depends on `ContactStore`, an interface implemented by `JpaContactStore` (Spring Data repository + mapper) in normal operation and `InMemoryContactStore` for the legacy `getInstance()` path.
- Constructor registers the first Spring-managed bean as the singleton instance so controllers/tests can inject it while `getInstance()` callers transparently share the same backing store.
- `@Transactional` ensures multi-step operations (exists check + save, read + update) remain atomic at the database level; read-only queries opt into `@Transactional(readOnly = true)` for better performance.
- Defensive copies (`getDatabase()`, `getAllContacts()`, `getContactById()`) still return new domain objects so calling code cannot mutate persistent state.

### Storage & Extension Points
- **Primary path**: Spring Data repositories (`JpaContactStore`, `JpaTaskStore`, `JpaAppointmentStore`) backed by Flyway-managed Postgres tables (or H2 in tests). Mappers convert between entities and domain objects, reusing `Validation`.
- **Legacy fallback**: `InMemory*Store` classes used only when `getInstance()` is called before Spring initializes; as soon as the `@Service` bean registers, data migrates into the JPA-backed store.
- The `DomainDataStore` abstraction keeps the services agnostic to storage details, so future optimizations (caching, outbox, etc.) localize to the persistence package without touching controllers or domain tests.


## Design Decisions & Highlights
- **Immutable identifiers** - `contactId` is set once in the constructor and never mutates, which keeps map keys stable and mirrors real-world record identifiers.
- **Centralized validation** - Every constructor/setter call funnels through `Validation.validateNotBlank`, `validateLength`, `validateDigits`, and (for appointments) `validateDateNotPast`, so IDs, names, phones, addresses, and dates all share one enforcement pipeline.
- **Human-readable validation labels** - All validation messages use human-readable labels (e.g., "Appointment Date must not be in the past" instead of "appointmentDate must not be in the past"). This applies to both domain-layer validation (`Validation.java`) and DTO-layer Bean Validation annotations (`@NotNull`, `@NotBlank`, `@Size` messages).
- **Clock injection for temporal validation** - Temporal validators accept an optional `Clock` parameter for deterministic testing. Production code uses the default `Clock.systemUTC()`, while tests inject fixed clocks to verify boundary conditions without flakiness. See [ADR-0053](../adrs/ADR-0053-timezone-safe-date-parsing.md).
- **Reconstitution pattern** - Domain objects with temporal constraints (Appointment, Task) provide static `reconstitute()` factory methods that skip past-date validation when loading from the database. This allows naturally-aged records to be read/updated/deleted while still blocking creation of new past-dated records via the API. See [ADR-0050](../adrs/ADR-0050-domain-reconstitution-pattern.md).
- **Fail-fast IllegalArgumentException** - Invalid input is a caller bug, so we throw standard JDK exceptions with precise messages and assert on them in tests.
- **DomainDataStore persistence strategy** - Services depend on store interfaces implemented by Spring Data JPA (contacts/tasks/appointments live in Postgres via Flyway migrations) while legacy `getInstance()` callers automatically fall back to in-memory stores. New code always goes through Spring DI so repositories/mappers enforce the same validation.
- **Legacy singleton compatibility** - `getInstance()` now simply returns the Spring-managed proxy once the context is available (or the in-memory fallback before boot) so we no longer unwrap proxies manually. Tests assert shared behavior/state across both access paths instead of brittle reference equality checks. When every caller uses DI we will delete the static entry points and in-memory stores (see backlog).
- **Why the map based version disappeared** - The original CS320 version stored everything in a static `ConcurrentHashMap`, which was fine for an in memory demo but lost data on restart, could not support multiple app instances, and had no way to evolve the schema. In Phase 3 the source of truth moved into Spring Data JPA repositories and Flyway managed Postgres tables, and the in memory map now exists only as a compatibility layer for legacy `getInstance()` tests while normal application code always uses the database backed stores.

### Why we dropped the map
**Previous design (static `ConcurrentHashMap`):**
- All data lived in the heap of one JVM so restarts dropped every record.
- No way to share data across multiple instances, which breaks load-balanced deployments.
- No real database meant no SQL queries, migrations, or schema validation.
- Cannot enforce constraints at the storage layer or evolve the data model over time.
- Ignored the stack decisions already captured in ADR-0014/0015 (Postgres, Flyway, Testcontainers).
- Integration tests only exercised map behavior and proved nothing about persistence.

**Current design (JPA + Flyway + stores):**
- Postgres is the single source of truth (Testcontainers for SpringBootTests; H2 only for targeted slice/unit tests).
- Schema versions are tracked by Flyway and validated by Hibernate on startup.
- Services run inside transactions instead of ad hoc map updates.
- Tests hit the same persistence stack used in development and production.
- Static `getInstance()` and the in-memory stores exist only to keep old callers working; real code paths use the injected stores.
- **Defensive copies** - Each entity provides a `copy()` method, and `getDatabase()` returns defensive copies so external callers cannot mutate internal state; safe to surface over APIs.
- **Boolean service API** - Every service's `add/delete/update` methods return `boolean` so callers know immediately whether the operation succeeded (`true`) or why it failed (`false` for duplicate IDs, missing IDs, etc.). That keeps the milestone interfaces lightweight while still letting JUnit assertions check the outcome without extra exception types.
- **Security posture** - Input validation in the domain + service layers acts as the first defense layer; nothing reaches the in-memory store unless it passes the guards.
- **Testing depth** - Parameterized JUnit 5 tests, AssertJ assertions, JaCoCo coverage, and PITest mutation scores combine to prove the validation logic rather than just executing it.

## [Application.java](../../src/main/java/contactapp/Application.java) / Spring Boot Infrastructure

### Application Snapshot
- **Spring Boot 4** provides the runtime foundation with embedded Tomcat, auto-configuration, and actuator endpoints.
- `@SpringBootApplication` combines `@Configuration`, `@EnableAutoConfiguration`, and `@ComponentScan` to wire everything together.
- Component scanning discovers `@Service` beans in `contactapp.service` package automatically.
- Services retain their singleton `getInstance()` pattern for backward compatibility while also supporting Spring DI via `@Autowired`.

### Package Structure
```
contactapp/
├── Application.java              # Spring Boot entrypoint
├── domain/                       # Domain entities (Contact, Task, Appointment, Validation)
├── service/                      # @Service beans (ContactService, TaskService, AppointmentService)
├── api/                          # REST controllers + DTOs + error handling
│   ├── ContactController.java    # Contact CRUD endpoints
│   ├── TaskController.java       # Task CRUD endpoints
│   ├── AppointmentController.java # Appointment CRUD endpoints
│   ├── GlobalExceptionHandler.java # @RestControllerAdvice error mapping
│   ├── CustomErrorController.java # JSON error responses for container-level errors
│   ├── dto/                      # Request/Response DTOs with Bean Validation
│   └── exception/                # ResourceNotFoundException, DuplicateResourceException
├── config/                       # Tomcat/Spring configuration
│   ├── JsonErrorReportValve.java # Tomcat valve for JSON error responses (ADR-0022)
│   └── TomcatConfig.java         # Registers JsonErrorReportValve with embedded Tomcat
└── persistence/                  # JPA entities, repositories, mappers, and stores
```

### Configuration
- **Profile-based settings** in `application.yml`:
  - `dev`: Debug logging, health details always shown
  - `test`: Minimal logging for fast CI runs
  - `prod`: Restricted health details, warn-level logging
- The public health and info endpoints support probes and build metadata. Metrics and Prometheus require authentication. The environment and bean endpoints are disabled. See the [Actuator reference](../operations/ACTUATOR_ENDPOINTS.md).

## [application.yml](../../src/main/resources/application.yml)

### Configuration Highlights
```yaml
management:
  endpoints:
    web:
      exposure:
        include: health,info,prometheus,metrics
  endpoint:
    health:
      show-details: when-authorized
      probes:
        enabled: true           # Kubernetes liveness/readiness support
```

### Why These Defaults?
- **Security**: Actuator endpoints can expose sensitive information (environment variables, bean definitions, metrics). Locking them down by default follows defense-in-depth.
- **Observability**: Health and info endpoints are essential for orchestrators (Kubernetes probes, load balancer health checks) and operational dashboards.
- **Profiles**: Environment-specific behavior without code changes; `spring.profiles.active=dev` unlocks more verbose settings locally.

#### Security Property Snapshot
- `jwt.secret` is mandatory in production and pairs with `jwt.expiration=1800000` (30 minutes) to keep cookie-backed sessions short-lived by default.
- `app.auth.cookie.secure` (env: `APP_AUTH_COOKIE_SECURE`) governs the custom `auth_token` cookie separately from the servlet session cookie; dev/test default to `false`, but the prod profile requires `COOKIE_SECURE`/`APP_AUTH_COOKIE_SECURE` with no fallback so insecure cookies never ship accidentally.
- Reverse proxies and Spring CORS config must define explicit origins + `Access-Control-Allow-Credentials: true` to satisfy the SPA’s `credentials: 'include'` fetch calls.

## [ApplicationTest.java](../../src/test/java/contactapp/ApplicationTest.java)

### Test Snapshot
- Smoke test verifying the Spring application context loads without errors.
- Empty test body is intentional: `@SpringBootTest` triggers context loading before any test runs. If wiring fails, the test fails with detailed error messages.

### Scenario Coverage
- `contextLoads` - Verifies the application context loads without exceptions.
- `mainMethodCoverage` - Calls `Application.main()` directly to ensure the entrypoint is exercised for JaCoCo line coverage.

### Why This Test Matters
- Catches configuration errors early: missing beans, circular dependencies, invalid property bindings, component scanning failures.
- Fast feedback loop: fails in seconds rather than waiting for full integration tests to discover wiring issues.

## [ActuatorEndpointsTest.java](../../src/test/java/contactapp/ActuatorEndpointsTest.java)

### Test Snapshot
- Integration tests verifying actuator endpoint security configuration using MockMvc.
- Confirms security posture matches `application.yml` settings.

### Scenario Coverage
- `healthEndpointReturnsUp` - Verifies `/actuator/health` returns 200 OK with `{"status":"UP"}`. Critical for Kubernetes probes and load balancer health checks.
- `infoEndpointReturnsOk` - Verifies `/actuator/info` returns 200 OK. Provides build metadata for operational dashboards.
- `envEndpointIsNotExposed` - Verifies `/actuator/env` returns 404. Prevents exposure of environment variables that may contain secrets.
- `beansEndpointIsNotExposed` - Verifies `/actuator/beans` returns 404. Prevents exposure of internal architecture details.
- `metricsEndpointRequiresAuth` - Verifies `/actuator/metrics` requires authentication. Exposes JVM/application metrics for monitoring.
- `prometheusEndpointRequiresAuth` - Verifies `/actuator/prometheus` requires authentication. Prometheus-format metrics for scraping.

### Security Rationale
| Endpoint               | Status    | Reason                              |
|------------------------|-----------|-------------------------------------|
| `/actuator/health`     | ✅ Exposed | Required for orchestrator probes    |
| `/actuator/info`       | ✅ Exposed | Build metadata for ops              |
| `/actuator/metrics`    | ✅ Exposed | JVM/app metrics (auth required)     |
| `/actuator/prometheus` | ✅ Exposed | Prometheus scraping (auth required) |
| `/actuator/env`        | ❌ Blocked | May contain secrets                 |
| `/actuator/beans`      | ❌ Blocked | Reveals architecture                |

## [ServiceBeanTest.java](../../src/test/java/contactapp/ServiceBeanTest.java)

### Test Snapshot
- Integration tests verifying service beans are properly registered and injectable.
- Proves component scanning discovers all `@Service` classes.

### Scenario Coverage
- `contactServiceBeanExists` - Verifies `ContactService` is injectable via `@Autowired` and retrievable from `ApplicationContext`.
- `taskServiceBeanExists` - Verifies `TaskService` is injectable and present in context.
- `appointmentServiceBeanExists` - Verifies `AppointmentService` is injectable and present in context.
- `serviceBeansAreSingletons` - Verifies all three services are singletons (same instance across injection points), matching the expected behavior for stateful in-memory services.

### Why These Tests Matter
- Catches `NoSuchBeanDefinitionException` errors before they surface in controller tests (Phase 2).
- Documents the expected wiring behavior: services should be singletons.
- Verifies backward compatibility: Spring-managed beans should behave identically to `getInstance()` pattern.


## Folder Highlights
| Path                                                                                                                                 | Description                                                                                                                       |
|--------------------------------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------|
| [`src/main/java/contactapp/Application.java`](../../src/main/java/contactapp/Application.java)                                             | Spring Boot entrypoint (`@SpringBootApplication`).                                                                                |
| [`src/main/java/contactapp/domain/Contact.java`](../../src/main/java/contactapp/domain/Contact.java)                                       | Contact entity enforcing the ID/name/phone/address constraints.                                                                   |
| [`src/main/java/contactapp/domain/Task.java`](../../src/main/java/contactapp/domain/Task.java)                                             | Task entity (ID/name/description/status/dueDate/projectId/assigneeId/archived) with status enum, due date validation, UUID assignee (per ADR-0052), and soft-delete archive support (V17). |
| [`src/main/java/contactapp/domain/Appointment.java`](../../src/main/java/contactapp/domain/Appointment.java)                               | Appointment entity (ID/date/description/projectId/taskId/archived) with date-not-past enforcement and soft-delete archive support (V14). |
| [`src/main/java/contactapp/domain/Validation.java`](../../src/main/java/contactapp/domain/Validation.java)                                 | Centralized validation helpers (not blank, length, numeric, date-not-past, enum not-null checks).                                 |
| [`src/main/java/contactapp/service/ContactService.java`](../../src/main/java/contactapp/service/ContactService.java)                       | @Service bean backed by a `ContactStore` abstraction (Spring Data or legacy fallback).                                            |
| [`src/main/java/contactapp/service/TaskService.java`](../../src/main/java/contactapp/service/TaskService.java)                             | Task service wired the same way via `TaskStore`, still exposing `getInstance()` for legacy callers.                               |
| [`src/main/java/contactapp/service/AppointmentService.java`](../../src/main/java/contactapp/service/AppointmentService.java)               | Appointment service using `AppointmentStore` with transactional CRUD + defensive copies.                                          |
| [`src/main/java/contactapp/persistence/entity`](../../src/main/java/contactapp/persistence/entity)                                         | JPA entities mirroring the domain objects without validation logic.                                                               |
| [`src/main/java/contactapp/persistence/mapper`](../../src/main/java/contactapp/persistence/mapper)                                         | Bidirectional mappers that re-validate persisted data via domain constructors.                                                    |
| [`src/main/java/contactapp/persistence/repository`](../../src/main/java/contactapp/persistence/repository)                                 | Spring Data repositories plus in-memory fallbacks for legacy `getInstance()` callers.                                             |
| [`src/main/java/contactapp/persistence/store`](../../src/main/java/contactapp/persistence/store)                                           | `DomainDataStore` abstraction + JPA-backed implementations injected into services.                                                |
| [`src/main/resources/application.yml`](../../src/main/resources/application.yml)                                                           | Multi-document profile configuration (dev/test/integration/prod + Flyway/JPA settings).                                           |
| [`src/main/resources/db/migration`](../../src/main/resources/db/migration)                                                                 | Flyway migrations (V1-V17) split by database (common/h2/postgresql): contacts (V1), tasks (V2), appointments (V3), users (V4), user FKs (V5), surrogate keys (V6), version columns (V7), projects (V8), task status/dueDate (V9), task-project FK (V10), appointment-task/project FKs (V11), task assignment FK (V12), project-contacts junction table (V13), archived appointments (V14), User.id UUID migration (V15), refresh tokens (V16), archived tasks (V17). |
| [`src/test/java/contactapp/ApplicationTest.java`](../../src/test/java/contactapp/ApplicationTest.java)                                     | Spring Boot context load smoke test.                                                                                              |
| [`src/test/java/contactapp/ActuatorEndpointsTest.java`](../../src/test/java/contactapp/ActuatorEndpointsTest.java)                         | Verifies actuator endpoint security (health/info exposed, others blocked).                                                        |
| [`src/test/java/contactapp/ServiceBeanTest.java`](../../src/test/java/contactapp/ServiceBeanTest.java)                                     | Verifies service beans are injectable and singletons.                                                                             |
| [`src/test/java/contactapp/domain/ContactTest.java`](../../src/test/java/contactapp/domain/ContactTest.java)                               | Unit tests for `Contact` class (+16 mutation tests: ID/name/address/phone boundaries, copy independence, max length validation).  |
| [`src/test/java/contactapp/domain/TaskTest.java`](../../src/test/java/contactapp/domain/TaskTest.java)                                     | Unit tests for `Task` class (+13 mutation tests: ID/name/description boundaries, atomic updates, copy semantics).                 |
| [`src/test/java/contactapp/domain/AppointmentTest.java`](../../src/test/java/contactapp/domain/AppointmentTest.java)                       | Unit tests for Appointment entity (ID/date/description validation).                                                               |
| [`src/test/java/contactapp/domain/ProjectTest.java`](../../src/test/java/contactapp/domain/ProjectTest.java)                               | Unit tests for `Project` class (+19 mutation tests: boundaries, empty description handling, status enum, trimming logic).         |
| [`src/test/java/contactapp/domain/ProjectStatusTest.java`](../../src/test/java/contactapp/domain/ProjectStatusTest.java)                   | Unit tests for `ProjectStatus` enum (all status values, display names).                                                           |
| [`src/test/java/contactapp/domain/ValidationTest.java`](../../src/test/java/contactapp/domain/ValidationTest.java)                         | Validation helpers (+14 mutation tests: length boundaries, digit validation, date millisecond precision, email max length).       |
| [`src/test/java/contactapp/service/ContactServiceTest.java`](../../src/test/java/contactapp/service/ContactServiceTest.java)               | SpringBootTest on the `integration` profile using Postgres via Testcontainers (Flyway applied).                                   |
| [`src/test/java/contactapp/service/TaskServiceTest.java`](../../src/test/java/contactapp/service/TaskServiceTest.java)                     | SpringBootTest coverage for TaskService persistence flows on Postgres via Testcontainers.                                         |
| [`src/test/java/contactapp/service/AppointmentServiceTest.java`](../../src/test/java/contactapp/service/AppointmentServiceTest.java)       | SpringBootTest coverage for AppointmentService persistence flows on Postgres via Testcontainers.                                  |
| [`src/test/java/contactapp/service/ProjectServiceTest.java`](../../src/test/java/contactapp/service/ProjectServiceTest.java)               | SpringBootTest coverage for ProjectService (28 tests: CRUD, status filtering, contact linking, per-user isolation) on Postgres via Testcontainers. |
| [`src/test/java/contactapp/service/*LegacyTest.java`](../../src/test/java/contactapp/service)                                              | Verifies the legacy `getInstance()` singletons still work outside Spring.                                                         |
| [`src/test/java/contactapp/persistence/entity`](../../src/test/java/contactapp/persistence/entity)                                         | JPA entity tests (protected constructor/setter coverage for Hibernate proxies).                                                   |
| [`src/test/java/contactapp/persistence/mapper`](../../src/test/java/contactapp/persistence/mapper)                                         | Mapper unit tests (Contact/Task/Appointment conversions + validation).                                                            |
| [`src/test/java/contactapp/persistence/repository`](../../src/test/java/contactapp/persistence/repository)                                 | `@DataJpaTest` slices for Contact/Task/Appointment repositories (H2 + Flyway).                                                    |
| [`src/test/java/contactapp/persistence/store`](../../src/test/java/contactapp/persistence/store)                                           | Store tests (JPA + InMemory implementations).                                                                                     |
| [`src/test/java/contactapp/persistence/store/JpaContactStoreTest.java`](../../src/test/java/contactapp/persistence/store/JpaContactStoreTest.java) | Tests JpaContactStore repository delegations (existsById, findById, deleteById branches).                                   |
| [`src/test/java/contactapp/persistence/store/JpaTaskStoreTest.java`](../../src/test/java/contactapp/persistence/store/JpaTaskStoreTest.java) | Tests JpaTaskStore repository delegations for mutation testing coverage.                                                        |
| [`src/test/java/contactapp/persistence/store/JpaAppointmentStoreTest.java`](../../src/test/java/contactapp/persistence/store/JpaAppointmentStoreTest.java) | Tests JpaAppointmentStore repository delegations and return code handling.                                              |
| [`src/test/java/contactapp/persistence/store/JpaProjectStoreTest.java`](../../src/test/java/contactapp/persistence/store/JpaProjectStoreTest.java) | Tests JpaProjectStore repository delegations (24 tests: CRUD, status filtering, per-user isolation).                             |
| [`src/test/java/contactapp/persistence/store/InMemoryContactStoreTest.java`](../../src/test/java/contactapp/persistence/store/InMemoryContactStoreTest.java) | Tests legacy InMemoryContactStore defensive copy semantics.                                                             |
| [`src/test/java/contactapp/persistence/store/InMemoryProjectStoreTest.java`](../../src/test/java/contactapp/persistence/store/InMemoryProjectStoreTest.java) | Tests legacy InMemoryProjectStore for non-Spring fallback.                                                              |
| [`src/test/java/contactapp/persistence/store/InMemoryTaskStoreTest.java`](../../src/test/java/contactapp/persistence/store/InMemoryTaskStoreTest.java) | Tests legacy InMemoryTaskStore defensive copy semantics.                                                                    |
| [`src/test/java/contactapp/persistence/store/InMemoryAppointmentStoreTest.java`](../../src/test/java/contactapp/persistence/store/InMemoryAppointmentStoreTest.java) | Tests legacy InMemoryAppointmentStore defensive copy semantics.                                                     |
| [`src/main/java/contactapp/api/ContactController.java`](../../src/main/java/contactapp/api/ContactController.java)                         | REST controller for Contact CRUD operations at `/api/v1/contacts`.                                                                |
| [`src/main/java/contactapp/api/TaskController.java`](../../src/main/java/contactapp/api/TaskController.java)                               | REST controller for Task CRUD operations at `/api/v1/tasks`.                                                                      |
| [`src/main/java/contactapp/api/ProjectController.java`](../../src/main/java/contactapp/api/ProjectController.java)                         | REST controller for Project CRUD + contact linking at `/api/v1/projects`.                                                         |
| [`src/main/java/contactapp/api/AppointmentController.java`](../../src/main/java/contactapp/api/AppointmentController.java)                 | REST controller for Appointment CRUD operations at `/api/v1/appointments`.                                                        |
| [`src/main/java/contactapp/api/AuthController.java`](../../src/main/java/contactapp/api/AuthController.java)                               | REST controller for authentication (login/register) at `/api/auth` (see ADR-0038).                                                |
| [`src/main/java/contactapp/api/GlobalExceptionHandler.java`](../../src/main/java/contactapp/api/GlobalExceptionHandler.java)               | Maps exceptions to HTTP responses (400, 401, 403, 404, 409 including optimistic locking conflicts). The Contact/Task/Appointment entities each use a JPA `@Version` column, so stale PUT/DELETE requests surface `ObjectOptimisticLockingFailureException` errors that the handler converts to HTTP 409 responses with “refresh and retry” guidance. |
| [`src/main/java/contactapp/api/CustomErrorController.java`](../../src/main/java/contactapp/api/CustomErrorController.java)                 | Ensures ALL errors return JSON (including Tomcat-level errors).                                                                   |
| [`src/main/java/contactapp/config/JsonErrorReportValve.java`](../../src/main/java/contactapp/config/JsonErrorReportValve.java)             | Tomcat valve ensuring container-level errors return JSON (see ADR-0022).                                                          |
| [`src/main/java/contactapp/config/TomcatConfig.java`](../../src/main/java/contactapp/config/TomcatConfig.java)                             | Registers JsonErrorReportValve with embedded Tomcat.                                                                              |
| [`src/main/java/contactapp/config/JacksonConfig.java`](../../src/main/java/contactapp/config/JacksonConfig.java)                           | Disables Jackson type coercion for strict schema compliance (see ADR-0023).                                                       |
| [`src/main/java/contactapp/config/ApplicationContextProvider.java`](../../src/main/java/contactapp/config/ApplicationContextProvider.java) | Captures the Spring context so `getInstance()` can return the DI-managed service even after instrumentation resets static fields. |
| [`src/main/java/contactapp/config/RateLimitConfig.java`](../../src/main/java/contactapp/config/RateLimitConfig.java)                       | Configuration properties for API rate limiting (login/register/api limits).                                                       |
| [`src/main/java/contactapp/config/RateLimitingFilter.java`](../../src/main/java/contactapp/config/RateLimitingFilter.java)                 | Servlet filter enforcing rate limits via Bucket4j token buckets.                                                                  |
| [`src/main/java/contactapp/config/CorrelationIdFilter.java`](../../src/main/java/contactapp/config/CorrelationIdFilter.java)               | Servlet filter generating/propagating X-Correlation-ID for request tracing.                                                       |
| [`src/main/java/contactapp/config/RequestLoggingFilter.java`](../../src/main/java/contactapp/config/RequestLoggingFilter.java)             | Servlet filter logging request/response details with MDC correlation.                                                             |
| [`src/main/java/contactapp/config/PiiMaskingConverter.java`](../../src/main/java/contactapp/config/PiiMaskingConverter.java)               | Logback converter that masks PII patterns in log output.                                                                          |
| [`src/main/java/contactapp/config/RequestUtils.java`](../../src/main/java/contactapp/config/RequestUtils.java)                             | Utility class for client IP extraction supporting X-Forwarded-For and X-Real-IP proxy headers.                                    |
| [`src/main/java/contactapp/security/User.java`](../../src/main/java/contactapp/security/User.java)                                         | User entity implementing `UserDetails` for Spring Security with UUID id and `@JsonIgnore` on password (see ADR-0037, ADR-0052). |
| [`src/main/java/contactapp/security/Role.java`](../../src/main/java/contactapp/security/Role.java)                                         | Role enum (`USER`, `ADMIN`) for authorization.                                                                                    |
| [`src/main/java/contactapp/security/UserRepository.java`](../../src/main/java/contactapp/security/UserRepository.java)                     | Spring Data repository (`JpaRepository<User, UUID>`) for User persistence with lookup methods.                                   |
| [`src/main/java/contactapp/security/RefreshToken.java`](../../src/main/java/contactapp/security/RefreshToken.java)                         | JPA entity for refresh tokens with expiry, revocation status, and optimistic locking (ADR-0052 Phase B).                         |
| [`src/main/java/contactapp/security/RefreshTokenRepository.java`](../../src/main/java/contactapp/security/RefreshTokenRepository.java)     | Spring Data repository for refresh tokens with atomic revocation queries and user-based invalidation.                            |
| [`src/main/java/contactapp/security/RefreshTokenService.java`](../../src/main/java/contactapp/security/RefreshTokenService.java)           | Service managing refresh token lifecycle: creation, rotation, atomic revocation, and TOCTOU-safe validation (ADR-0052 Phase B). |
| [`src/main/java/contactapp/security/TokenFingerprintService.java`](../../src/main/java/contactapp/security/TokenFingerprintService.java)   | Token fingerprinting service for XSS defense-in-depth (ADR-0052 Phase C). Generates secure fingerprints, SHA-256 hashes for JWT claims, and constant-time verification. |
| [`src/main/java/contactapp/security/JwtService.java`](../../src/main/java/contactapp/security/JwtService.java)                             | JWT token generation and validation service (HMAC-SHA256, issuer/audience claims, 60s clock skew tolerance, fingerprint binding per ADR-0052 Phase C).        |
| [`src/main/java/contactapp/security/JwtAuthenticationFilter.java`](../../src/main/java/contactapp/security/JwtAuthenticationFilter.java)   | Filter that validates JWT tokens from HttpOnly cookies first, then Authorization header fallback (see ADR-0043). Verifies token fingerprints when present (ADR-0052 Phase C).                  |
| [`src/main/java/contactapp/security/SpaCsrfTokenRequestHandler.java`](../../src/main/java/contactapp/security/SpaCsrfTokenRequestHandler.java) | CSRF token handler for SPA double-submit cookie pattern (accepts raw tokens from X-XSRF-TOKEN header, provides BREACH protection via XOR masking).                              |
| [`src/main/java/contactapp/security/SecurityConfig.java`](../../src/main/java/contactapp/security/SecurityConfig.java)                     | Spring Security configuration (JWT auth, CSRF protection, CORS, security headers, AuthenticationEntryPoint for 401, AccessDeniedHandler for 403 per ADR-0052).                          |
| [`src/main/java/contactapp/security/CustomUserDetailsService.java`](../../src/main/java/contactapp/security/CustomUserDetailsService.java) | UserDetailsService implementation loading users from repository.                                                                  |
| [`src/test/java/contactapp/security/UserTest.java`](../../src/test/java/contactapp/security/UserTest.java)                                 | Unit tests for User entity validation (boundary, null/blank, role tests).                                                         |
| [`src/test/java/contactapp/security/JwtServiceTest.java`](../../src/test/java/contactapp/security/JwtServiceTest.java)                     | Unit tests for JWT token lifecycle (+9 mutation tests: expiration boundaries, refresh window, case-sensitive username).           |
| [`src/test/java/contactapp/security/JwtAuthenticationFilterTest.java`](../../src/test/java/contactapp/security/JwtAuthenticationFilterTest.java) | Unit tests for JWT filter (missing cookie/header, invalid token, valid token scenarios).                                       |
| [`src/test/java/contactapp/security/SpaCsrfTokenRequestHandlerTest.java`](../../src/test/java/contactapp/security/SpaCsrfTokenRequestHandlerTest.java) | Unit tests for custom SPA CSRF handler (available but SecurityConfig currently uses XorCsrfTokenRequestAttributeHandler directly).                            |
| [`src/test/java/contactapp/security/CustomUserDetailsServiceTest.java`](../../src/test/java/contactapp/security/CustomUserDetailsServiceTest.java) | Unit tests for user lookup and UsernameNotFoundException handling.                                                        |
| [`src/test/java/contactapp/security/RefreshTokenServiceTest.java`](../../src/test/java/contactapp/security/RefreshTokenServiceTest.java)   | Unit tests for refresh token lifecycle: creation, rotation, atomic revocation, user session invalidation (23 tests).     |
| [`src/main/java/contactapp/api/dto/`](../../src/main/java/contactapp/api/dto/)                                                             | Request/Response DTOs with Bean Validation (Contact/Task/Appointment + LoginRequest, RegisterRequest, AuthResponse).              |
| [`src/main/java/contactapp/api/exception/`](../../src/main/java/contactapp/api/exception/)                                                 | Custom exceptions (`ResourceNotFoundException`, `DuplicateResourceException`).                                                    |
| [`src/test/java/contactapp/ContactControllerTest.java`](../../src/test/java/contactapp/ContactControllerTest.java)                         | MockMvc integration tests for Contact API (32 tests).                                                                             |
| [`src/test/java/contactapp/TaskControllerTest.java`](../../src/test/java/contactapp/TaskControllerTest.java)                               | MockMvc integration tests for Task API (41 tests).                                                                                |
| [`src/test/java/contactapp/AppointmentControllerTest.java`](../../src/test/java/contactapp/AppointmentControllerTest.java)                 | MockMvc integration tests for Appointment API (33 tests).                                                                         |
| [`src/test/java/contactapp/ProjectControllerTest.java`](../../src/test/java/contactapp/ProjectControllerTest.java)                         | MockMvc integration tests for Project API (41 tests).                                                                             |
| [`src/test/java/contactapp/AuthControllerTest.java`](../../src/test/java/contactapp/AuthControllerTest.java)                               | MockMvc integration tests for Auth API (login, register, validation errors).                                                      |
| [`src/test/java/contactapp/ContactControllerUnitTest.java`](../../src/test/java/contactapp/ContactControllerUnitTest.java)                 | Unit tests for Contact controller getAll() branch coverage (mutation testing).                                                    |
| [`src/test/java/contactapp/TaskControllerUnitTest.java`](../../src/test/java/contactapp/TaskControllerUnitTest.java)                       | Unit tests for Task controller getAll() branch coverage (mutation testing).                                                       |
| [`src/test/java/contactapp/AppointmentControllerUnitTest.java`](../../src/test/java/contactapp/AppointmentControllerUnitTest.java)         | Unit tests for Appointment controller getAll() branch coverage (mutation testing).                                                |
| [`src/test/java/contactapp/AuthControllerUnitTest.java`](../../src/test/java/contactapp/AuthControllerUnitTest.java)                       | Unit tests for AuthController logout behavior and token revocation.                                                               |
| [`src/test/java/contactapp/SecurityConfigIntegrationTest.java`](../../src/test/java/contactapp/SecurityConfigIntegrationTest.java)         | Tests security filter chain order, CORS config, BCrypt encoder, CSP headers (`frame-ancestors 'none'`), CSRF cookie config (Secure, HttpOnly=false).                                                         |
| [`src/test/java/contactapp/service/ContactServiceIT.java`](../../src/test/java/contactapp/service/ContactServiceIT.java)                   | Testcontainers-backed ContactService integration tests (Postgres).                                                                |
| [`src/test/java/contactapp/service/TaskServiceIT.java`](../../src/test/java/contactapp/service/TaskServiceIT.java)                         | Testcontainers-backed TaskService integration tests.                                                                              |
| [`src/test/java/contactapp/service/AppointmentServiceIT.java`](../../src/test/java/contactapp/service/AppointmentServiceIT.java)           | Testcontainers-backed AppointmentService integration tests.                                                                       |
| [`src/test/java/contactapp/service/ContactServiceMutationTest.java`](../../src/test/java/contactapp/service/ContactServiceMutationTest.java) | Additional tests targeting surviving mutants in ContactService.                                                                 |
| [`src/test/java/contactapp/service/TaskServiceMutationTest.java`](../../src/test/java/contactapp/service/TaskServiceMutationTest.java)     | Additional tests targeting surviving mutants in TaskService.                                                                      |
| [`src/test/java/contactapp/service/AppointmentServiceMutationTest.java`](../../src/test/java/contactapp/service/AppointmentServiceMutationTest.java) | Additional tests targeting surviving mutants in AppointmentService.                                                       |
| [`src/test/java/contactapp/GlobalExceptionHandlerTest.java`](../../src/test/java/contactapp/GlobalExceptionHandlerTest.java)               | Unit tests for GlobalExceptionHandler methods (7 tests).                                                                          |
| [`src/test/java/contactapp/CustomErrorControllerTest.java`](../../src/test/java/contactapp/CustomErrorControllerTest.java)                 | Unit tests for CustomErrorController (17 tests).                                                                                  |
| [`src/test/java/contactapp/config`](../../src/test/java/contactapp/config)                                                                 | Config tests (Jackson, Tomcat, JsonErrorReportValve, RateLimitingFilter).                                                         |
| [`src/test/java/contactapp/config/CorrelationIdFilterTest.java`](../../src/test/java/contactapp/config/CorrelationIdFilterTest.java)       | Tests correlation ID generation, header propagation, MDC lifecycle, boundary validation (64 vs 65 chars).                         |
| [`src/test/java/contactapp/config/RequestLoggingFilterTest.java`](../../src/test/java/contactapp/config/RequestLoggingFilterTest.java)     | Tests request/response logging, query string/user-agent sanitization, IP masking, and duration math (15 tests).                  |
| [`src/test/java/contactapp/config/RateLimitingFilterTest.java`](../../src/test/java/contactapp/config/RateLimitingFilterTest.java)         | Tests rate limiting per IP and per-user, retry-after headers, bucket counting, log sanitization, and bucket reset paths (24 tests). |
| [`src/test/java/contactapp/config/PiiMaskingConverterTest.java`](../../src/test/java/contactapp/config/PiiMaskingConverterTest.java)       | Tests PII masking for phone numbers and addresses in log output.                                                                  |
| [`src/test/java/contactapp/config/RequestUtilsTest.java`](../../src/test/java/contactapp/config/RequestUtilsTest.java)                     | Tests client IP extraction with header precedence (X-Forwarded-For, X-Real-IP, RemoteAddr).                                       |
| [`src/test/java/contactapp/config/JacksonConfigTest.java`](../../src/test/java/contactapp/config/JacksonConfigTest.java)                   | Tests Jackson ObjectMapper strict type coercion (rejects boolean/numeric coercion).                                               |
| [`src/test/java/contactapp/service/*BridgeTest.java`](../../src/test/java/contactapp/service)                                              | Singleton bridge tests (verifies DI-managed and legacy singletons share state).                                                   |
| [`src/test/java/contactapp/LegacySingletonUsageTest.java`](../../src/test/java/contactapp/LegacySingletonUsageTest.java)                   | End-to-end legacy singleton usage patterns (pre-Spring callers).                                                                  |
| [`docs/cs320-requirements/`](../cs320-requirements/)                                                                               | Original CS320 assignment requirements (contact, task, appointment specs).                                                        |
| [`docs/showcase/`](../showcase/)                                                                                                   | Project showcase materials for recruiters and portfolio.                                                                          |
| [`docs/architecture/2025-11-19-task-entity-and-service.md`](2025-11-19-task-entity-and-service.md)                 | Task entity/service design plan with Definition of Done and phased approach.                                                      |
| [`docs/architecture/2025-11-24-appointment-entity-and-service.md`](2025-11-24-appointment-entity-and-service.md)   | Appointment entity/service implementation record.                                                                                 |
| [`docs/adrs/README.md`](../adrs/README.md)                                                                                         | Architecture Decision Record index: CS320 Foundation + Production Auth + Frontend fixes (ADR-0001-0053). |
| [`Dockerfile`](../../Dockerfile)                                                                                                           | Multi-stage production Docker image (Eclipse Temurin 17, non-root user, layered JAR).                                             |
| [`docker-compose.yml`](../../docker-compose.yml)                                                                                           | Production-like stack (Postgres + App + optional pgAdmin) with health checks.                                                     |
| [`docs/operations/`](../operations/)                                                                                               | Operations docs: Docker setup guide, Actuator endpoints reference, deployment guides.                                             |
| [`docs/ci-cd/`](../ci-cd/)                                                                                                         | CI/CD design notes (pipeline plan + badge automation).                                                                            |
| [`docs/design-notes/`](../design-notes/)                                                                                           | Informal design notes hub; individual write-ups live under `docs/design-notes/notes/`.                                            |
| [`docs/REQUIREMENTS.md`](../REQUIREMENTS.md)                                                                                       | **Master document**: scope, architecture, phased plan, checklist, and code examples.                                              |
| [`docs/roadmaps/ROADMAP.md`](../roadmaps/ROADMAP.md)                                                                               | Quick phase overview (points to REQUIREMENTS.md for details).                                                                     |
| [`docs/INDEX.md`](../INDEX.md)                                                                                                     | Full file/folder navigation for the repository.                                                                                   |
| [`pom.xml`](../../pom.xml)                                                                                                                 | Maven build file (dependencies, plugins, compiler config).                                                                        |
| [`config/checkstyle`](../../config/checkstyle)                                                                                             | Checkstyle configuration used by Maven/CI quality gates.                                                                          |
| [`config/owasp-suppressions.xml`](../../config/owasp-suppressions.xml)                                                                     | Placeholder suppression list for OWASP Dependency-Check.                                                                          |
| [`scripts/ci_metrics_summary.py`](../../scripts/ci_metrics_summary.py)                                                                     | Helper that parses JaCoCo/PITest/Dependency-Check reports and posts the QA summary table in CI.                                   |
| [`scripts/serve_quality_dashboard.py`](../../scripts/serve_quality_dashboard.py)                                                           | Tiny HTTP server that opens `target/site/qa-dashboard` locally after downloading CI artifacts.                                    |
| [`scripts/api_fuzzing.py`](../../scripts/api_fuzzing.py)                                                                                   | API fuzzing helper for local Schemathesis runs (starts app, fuzzes, exports OpenAPI spec).                                        |
| [`scripts/dev_stack.py`](../../scripts/dev_stack.py)                                                                                       | Runs the Spring Boot API and Vite UI together with health checks and dependency bootstrapping.                                    |
| [`docker-compose.dev.yml`](../../docker-compose.dev.yml)                                                                                   | One-command Postgres stack for local persistence (`docker compose -f docker-compose.dev.yml up`).                                 |
| [`.github/workflows`](../../.github/workflows)                                                                                             | CI/CD pipelines (tests, quality gates, release packaging, CodeQL, API fuzzing).                                                   |
