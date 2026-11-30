# Backend domain & services

The four aggregates share validation and persistence patterns. Each section pairs the entity and service with their validation rules, database flow, and test scenarios. [Contacts](#contacts) · [Tasks](#tasks) · [Appointments](#appointments) · [Projects](#projects).

## Contacts

### [Contact.java](../../src/main/java/contactapp/domain/Contact.java) / [ContactTest.java](../../src/test/java/contactapp/domain/ContactTest.java)

#### Service Snapshot
- `Contact` acts as the immutable ID holder with mutable first/last name, phone, and address fields.
- Constructor delegates to setters so validation stays centralized and consistent for both creation and updates.
- Validation trims IDs/names/addresses before storing them; phone numbers are stored as provided and must already be 10 digits (whitespace fails the digit check instead of being silently removed).
- `copy()` creates a defensive copy by validating the source state and reusing the public constructor, keeping defensive copies aligned with validation rules.

#### Validation & Error Handling

##### Validation Pipeline
```mermaid
graph TD
    A[input]
    C{Field type}
    D["validateLength(input): validateNotBlank + measure trimmed length"]
    E[trim & assign id/name/address]
    F1["validateNotBlank(phone)"]
    F2{"matches \\d+ ?"}
    F3{"length == 10?"}
    G[assign phone as-is, no trimming]
    X[IllegalArgumentException]

    A --> C
    C -->|id/name/address| D
    C -->|phone| F1
    D -->|pass| E
    D -->|fail| X
    F1 -->|blank/null| X
    F1 -->|present| F2
    F2 -->|non-digits| X
    F2 -->|digits only| F3
    F3 -->|wrong length| X
    F3 -->|exactly 10| G
```
- **Text fields** (`contactId`, `firstName`, `lastName`, `address`): `validateLength` first calls `validateNotBlank` on the original input, then measures `input.trim().length()` against the bounds. If valid, the caller trims and stores.
- **Phone numbers** (via `validateDigits`): Three-step validation that does **NOT** trim:
  1. `validateNotBlank(input)` - Fails on null or whitespace-only
  2. `input.matches("\\d+")` - Fails if any non-digit character (including spaces)
  3. `input.length() == 10` - Fails if not exactly 10 digits
- Because the constructor routes through the setters, the exact same pipeline applies whether the object is being created or updated.

##### Error Message Philosophy

**Domain Layer** (IllegalArgumentException):
```java
// Bad
throw new IllegalArgumentException("Invalid input");

// Good
throw new IllegalArgumentException("firstName length must be between 1 and 10");
```
- Specific, label-driven messages make debugging easier and double as documentation. Tests assert on the message text so regressions are caught immediately.

**API Layer** (`GlobalExceptionHandler`): Humanizes field names for user-facing errors:
| Java Field | API Error Prefix |
|------------|------------------|
| `firstName` | `First Name:` |
| `appointmentDate` | `Appointment Date:` |
| `id` | `ID:` |

This keeps domain messages developer-friendly while API responses are user-friendly.

##### Exception Strategy
| Exception Type | Use Case           | Recovery? | Our Choice |
|----------------|--------------------|-----------|------------|
| Checked        | Recoverable issues | Maybe     | ❌          |
| Unchecked      | Programming errors | Fix code  | ✅          |

- We throw `IllegalArgumentException` (unchecked) because invalid input is a caller bug and should crash fast.

##### Propagation Flow
```mermaid
graph TD
    A[Client request] --> B[ContactService]
    B --> C[Validation]
    C --> D{valid?}
    D -->|no| E[IllegalArgumentException]
    E --> F[Client handles/fails fast]
    D -->|yes| G[State assignment]
```
- Fail-fast means invalid state never reaches persistence/logs, and callers/tests can react immediately.

#### Testing Strategy

##### Approach & TDD
- Each validator rule started as a failing test, then the implementation was written until the suite passed.
- `ContactTest` serves as the living specification covering both the success path and every invalid scenario.
- `TaskTest` and `TaskServiceTest` mirror the same workflow for the Task domain/service, reusing the shared `Validation` helper and singleton patterns, and include invalid update cases to prove atomicity.

##### Parameterized Coverage
- `@ParameterizedTest` + `@CsvSource` enumerate the invalid IDs, names, phones, and addresses so we don't duplicate boilerplate tests.
```java
@ParameterizedTest
@CsvSource({
    "'', 'contactId must not be null or blank'",
    "' ', 'contactId must not be null or blank'",
    "'12345678901', 'contactId length must be between 1 and 10'"
})
void testFailedCreation(String contactId, String firstName, String lastName, String phone, String address, String expectedMessage) {
    assertThatThrownBy(() -> new Contact(contactId, firstName, lastName, phone, address))
        .isInstanceOf(IllegalArgumentException.class)
        .hasMessage(expectedMessage);
}
```

##### Assertion Patterns
- AssertJ’s `hasFieldOrPropertyWithValue` validates the happy path in one fluent statement.
- `assertThatThrownBy().isInstanceOf(...).hasMessage(...)` proves exactly which validation rule triggered.

##### Scenario Coverage
- `testSuccessfulCreation` validates the positive constructor path (all fields stored).
- `testValidSetters` ensures setters update fields when inputs pass validation.
- `testConstructorTrimsStoredValues` confirms IDs, names, and addresses are normalized via `trim()`.
- `testFailedCreation` (`@ParameterizedTest`) enumerates every invalid ID/name/phone/address combination and asserts the corresponding message.
- `testFailedSetFirstName` (`@ParameterizedTest`) exercises the setter's invalid inputs (blank/long/null).
- `testUpdateRejectsInvalidValuesAtomically` (`@MethodSource`) proves invalid updates throw and leave the existing Contact state unchanged.
- `testCopyRejectsNullInternalState` (`@ParameterizedTest`) uses reflection to corrupt each internal field (contactId, firstName, lastName, phone, address), proving the `validateCopySource()` guard triggers for all null branches.
- `ValidationTest.validateLengthAcceptsBoundaryValues` proves 1/10-char names and 30-char addresses remain valid.
- `ValidationTest.validateLengthRejectsBlankStrings` and `ValidationTest.validateLengthRejectsNull` ensure blanks/nulls fail before length math is evaluated.
- `ValidationTest.validateLengthRejectsTooLong` hits the max-length branch to keep upper-bound validation covered.
- `ValidationTest.validateLengthRejectsTooShort` covers the min-length branch so both ends of the range are exercised.
- `ValidationTest.validateDigitsRejectsBlankStrings` and `ValidationTest.validateDigitsRejectsNull` ensure the phone validator raises the expected messages before regex/length checks.
- `ValidationTest.validateDigitsAcceptsValidPhoneNumber` proves valid 10-digit inputs pass without exception.
- `ValidationTest.validateDigitsRejectsNonDigitCharacters` asserts non-digit input triggers the "must only contain digits 0-9" message.
- `ValidationTest.validateDigitsRejectsWrongLength` asserts wrong-length input triggers the "must be exactly 10 digits" message.
- `ValidationTest.validateDateNotPastAcceptsFutureDate`, `validateDateNotPastRejectsNull`, and `validateDateNotPastRejectsPastDate` assert the appointment date guard enforces the non-null/not-in-the-past contract before any Appointment state mutates.
- `ValidationTest.validateDateNotPastAcceptsDateExactlyEqualToNow` (added for PITest) uses `Clock.fixed()` to deterministically test the exact boundary where `date.getTime() == clock.millis()`, killing the boundary mutant (`<` vs `<=`).
- `ValidationTest.privateConstructorIsNotAccessible` (added for line coverage) exercises the private constructor via reflection to cover the utility class pattern.
- `RateLimitingFilterTest` asserts bucket invalidation, log sanitization, and `[unsafe-value]` placeholders for client IPs/usernames so inline guards (`logSafeValue`, `sanitizeForWarningLog`) can't be removed.
- `RequestLoggingFilterTest` now covers `sanitizeForLog`, `sanitizeLogValue`, query-string inclusion/exclusion, and duration math to stop PIT from flipping boundaries or stripping sanitizers.
- Spring Boot tests use Mockito's subclass mock-maker (`src/test/resources/mockito-extensions/org.mockito.plugins.MockMaker`) to avoid agent attach issues on newer JDKs while still enabling MockMvc/context testing.
- `ContactControllerUnitTest` and `ProjectControllerUnitTest` mock the service to prove the controller-level ADMIN guard (`?all=true`) blocks non-admin callers before falling back to the service guard, killing the surviving `isAdmin` mutants.
- `AuthControllerUnitTest` verifies that logout properly revokes all user tokens even when refresh cookies are missing from the request.

> **Note (JDK 25+):** When running tests on JDK 25 or later, you may see a warning like `Mockito is currently self-attaching to enable the inline-mock-maker`. This is expected and harmless; Mockito's subclass mock-maker handles mocking without requiring the Java agent, so the warning does not affect test correctness.

> **Legacy singleton safety:** All service-layer suites that exercise the `ContactService`, `TaskService`, and `AppointmentService` singletons (including the legacy fallback and bridge tests) are annotated with JUnit’s `@Isolated`. Surefire otherwise executes those classes in parallel, which races the shared static `getInstance()` store and can trigger duplicate ID inserts. Keep the annotation on any new suites that mutate the singleton to avoid reintroducing the flaky DuplicateResourceException bursts.

#### Authenticated Test Utilities

Security hardening introduced specialized test utilities to simplify authenticated testing:

- **`@WithMockAppUser`** ([WithMockAppUser.java](../../src/test/java/contactapp/security/WithMockAppUser.java)) - Custom annotation that populates the SecurityContext with a real `User` entity (not just a generic Spring Security stub). Use `@WithMockAppUser` on test methods or classes to authenticate as a default user, or customize with `@WithMockAppUser(id = "550e8400-...", username = "admin", role = Role.ADMIN)` for role-specific tests. The `id` parameter is a UUID string (per ADR-0052 Batch 2). The factory creates a detached user instance so tests don't need database setup.

- **`TestUserSetup`** ([TestUserSetup.java](../../src/test/java/contactapp/security/TestUserSetup.java)) - Spring `@Component` that persists a test user to the database and configures the SecurityContext, satisfying foreign key constraints when creating contacts/tasks/appointments. Inject via `@Autowired` and call `setupTestUser()` in `@BeforeEach`. This utility is essential for integration tests that exercise full service-to-repository flows with real database persistence.

- **`@AutoConfigureObservability`** - Spring Boot Test annotation enabling actuator metrics endpoints in test contexts. Used in [ActuatorEndpointsTest.java](../../src/test/java/contactapp/ActuatorEndpointsTest.java) to verify Prometheus metrics exposure and endpoint security without starting a full production server.


### [ContactService.java](../../src/main/java/contactapp/service/ContactService.java) / [ContactServiceTest.java](../../src/test/java/contactapp/service/ContactServiceTest.java)

#### Service Snapshot
- **DomainDataStore abstraction** - `ContactService` depends on `ContactStore`, injected with the JPA-backed implementation during normal operation. The legacy singleton path lazily spins up an `InMemoryContactStore`, then migrates data into the JPA store when Spring finishes wiring beans.
- **Transactional guarantees** - Methods run inside Spring transactions so the `existsById` + `save` or `findById` + `update` sequences remain atomic. Read methods opt into `@Transactional(readOnly = true)` for SQL efficiency.
- **Validation + normalization** - Service methods validate/trims IDs via `Validation.validateNotBlank`, but all field-level rules still live inside `Contact` (`update()` and setters). That keeps controller/service logic shallow.
- **Defensive copies** - `getAllContacts()`, `getDatabase()`, and `getContactById()` return fresh `Contact.copy()` instances so external callers cannot mutate persistent state.
- **Package-private reset hooks** - `clearAllContacts()` sticks around exclusively for tests in the same package; production code never calls it directly.

#### Persistence Flow
```mermaid
graph TD
    A[Controller/Service call] --> B{Operation}
    B -->|add| C["validate contact != null"]
    C -->|fail| X[IllegalArgumentException]
    C -->|pass| D["store.existsById(contactId)?"]
    D -->|true| E[return false]
    D -->|false| F["store.save(mapper.toEntity(contact))"]
    B -->|delete| G["validateNotBlank(contactId)"]
    G --> H["store.deleteById(trimmedId)"]
    B -->|update| I["validateNotBlank(contactId)"]
    I --> J["store.findById(trimmedId)"]
    J -->|empty| E
    J -->|present| K["Contact.update(...)"]
    K --> L["store.save(updated contact)"]
```
- `store.save` handles both inserts and updates; the mapper converts domain objects into JPA entities while preserving validation.
- Delete/update operations trim IDs before handing them to the store so whitespace inputs remain consistent.
- Duplicate IDs or missing rows return `false`, letting controllers return 409/404 without extra exception types.

#### Testing Strategy
- `ContactServiceTest` is now a `@SpringBootTest` running against the `integration` profile (Postgres + Flyway via Testcontainers) so every service method hits the real repositories/mappers.
- `ContactServiceLegacyTest` cold-starts the singleton without Spring, proving the fallback still works for older callers (and that state remains isolated between tests via reflection resets).
- Slice tests live next door for mappers (`ContactMapperTest`) and repositories (`ContactRepositoryTest`), catching schema or mapping regressions without booting the full application context.
- Boolean outcomes are asserted explicitly (`isTrue()/isFalse()`) so duplicate and missing-ID branches stay verified.


### Scenario Coverage
- `testGetInstance` ensures the singleton accessor always returns a concrete service before any CRUD logic runs.
- `testGetInstanceReturnsSameReference` proves repeated invocations return the same singleton instance.
- `testAddContact` proves the happy path and that the map contains the stored entry with correct field values.
- `testAddDuplicateContactFails` confirms the boolean contract for duplicates and that the original data remains untouched.
- `testAddContactNullThrows` hits the defensive null guard so callers see a clear `IllegalArgumentException` instead of an NPE.
- `testDeleteContact` exercises removal plus assertion that the key disappears.
- `testDeleteMissingContactReturnsFalse` covers the branch where no contact exists for the given id.
- `testDeleteContactBlankIdThrows` shows ID validation runs even on deletes, surfacing the standard "contactId must not be null or blank" message.
- `testUpdateContact` verifies every mutable field changes via setter delegation.
- `testUpdateContactTrimsId` confirms IDs are trimmed before lookups during updates.
- `testUpdateContactBlankIdThrows` ensures update throws when the ID is blank so validation mirrors delete().
- `testUpdateMissingContactReturnsFalse` covers the "not found" branch so callers can rely on the boolean result.
- `testGetDatabaseReturnsDefensiveCopies` proves callers cannot mutate internal state through the returned snapshot.
- `coldStartReturnsInMemoryInstance` (in ContactServiceLegacyTest) uses reflection to reset the static instance, then verifies `getInstance()` creates a new instance when none exists—ensuring full branch coverage of the lazy initialization pattern.
- `testGetContactByIdReturnsContact` verifies getContactById returns the contact when it exists.
- `testGetContactByIdReturnsEmptyWhenNotFound` verifies getContactById returns empty when contact doesn't exist.
- `testGetContactByIdBlankIdThrows` verifies getContactById throws when ID is blank.
- `testGetContactByIdTrimsId` verifies getContactById trims the ID before lookup.
- `testGetContactByIdReturnsDefensiveCopy` verifies getContactById returns a defensive copy.
- `testGetAllContactsReturnsEmptyList` verifies getAllContacts returns empty list when no contacts exist.
- `testGetAllContactsReturnsAllContacts` verifies getAllContacts returns all contacts.

##### Security Tests (Per-User Isolation)
- `getAllContactsAllUsers_requiresAdminRole` proves non-ADMIN users get `AccessDeniedException` when attempting to fetch all users' contacts.
- `getAllContactsAllUsers_returnsDataForAdmins` proves ADMIN users can fetch contacts from multiple users.
- `getContactById_onlyReturnsCurrentUsersRecords` proves users cannot see contacts owned by other users.
- `addContact_duplicateIdsReturnFalseForSameUser` proves duplicate ID detection scopes to the current user.
- `deleteContact_doesNotRemoveOtherUsersData` proves users cannot delete contacts owned by other users.
- `updateContact_doesNotAffectOtherUserRecords` proves users cannot update contacts owned by other users.

#### Persistence & Mapper Coverage
- Mapper tests (`ContactMapperTest`, `TaskMapperTest`, `AppointmentMapperTest`) now assert the null-input short-circuit paths so PIT can mutate those guards without leaving uncovered lines.
- New JPA entity tests (`ContactEntityTest`, `TaskEntityTest`, `AppointmentEntityTest`) exercise the protected constructors and setters to prove Hibernate proxies can hydrate every column even when instantiated via reflection.
- Legacy `InMemory*Store` suites assert the `Optional.empty` branch of `findById` so both success and miss paths copy data defensively.
- Combined with the existing controller/service suites and the security additions above, this brings the repo to **1107 tests** on the full suite with **84% mutation kills** and **90% line coverage** (higher on stores/mappers; container-dependent coverage enforced on Linux only).

#### Mutation-Focused Test Additions (+71 Tests)

The following tests were added specifically to catch surviving mutants by targeting boundary conditions, comparison operators, and edge cases. Each test includes Javadoc explaining why it exists and what mutation it prevents:

| Test File             | +Tests | Focus Areas                                                                                                                                                        |
|-----------------------|--------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `ValidationTest.java` | +14    | Length boundaries (`<` vs `<=`), digit validation (`!=` operator), date millisecond precision, email max length (100 vs 101 chars), blank vs empty string handling |
| `ContactTest.java`    | +16    | ID max length (10 vs 11), name/address boundaries, phone digit count (9/10/11), copy independence verification, atomic update semantics                            |
| `TaskTest.java`       | +13    | ID/name/description boundary values, min/max length validation, copy-doesn't-affect-original assertions                                                            |
| `ProjectTest.java`    | +19    | Special `minLength=0` for description, empty string after trimming, all `ProjectStatus` enum values, whitespace trimming edge cases                                |
| `JwtServiceTest.java` | +9     | Token expiration at exact boundary (1ms), refresh window `<=` operator, case-sensitive username comparison, `equals()` vs `==` verification                        |

**Mutation patterns targeted:**
- Comparison operators: `<` ↔ `<=`, `>` ↔ `>=`, `==` ↔ `!=`
- Boundary off-by-one: testing at `max`, `max+1`, `min`, `min-1`
- Boolean inversions: null checks, empty string checks
- Return value mutations: ensuring correct object returns from `copy()`
- Conditional removals: verifying validation is actually called

See [ADR-0046](../adrs/ADR-0046-test-coverage-improvements.md) for the full rationale and methodology.


## Tasks

### [Task.java](../../src/main/java/contactapp/domain/Task.java) / [TaskTest.java](../../src/test/java/contactapp/domain/TaskTest.java)

#### Service Snapshot
- Task IDs are required, trimmed, and immutable after construction (length 1-10).
- Name (≤20 chars) and description (≤50 chars) share one helper so constructor, setters, and `update(...)` all enforce identical rules.
- `status` is a required `TaskStatus` enum (TODO, IN_PROGRESS, DONE) that defaults to TODO if null using a ternary operator.
- Optional `dueDate` flows through `Validation.validateOptionalDateNotPast`, so null values remain allowed but past dates throw immediately.
- Optional `projectId` links tasks to projects (nullable, max 10 chars); setting it updates `updatedAt` timestamp.
- Optional `assigneeId` (UUID) links tasks to users for assignment tracking (per ADR-0052 Batch 2).
- `archived` boolean flag for soft-delete functionality (defaults to false, set via `setArchived()`).
- `createdAt` and `updatedAt` timestamps (Instant) are set automatically on construction and update.
- Four `update(...)` overloads support different update scenarios:
  1. `update(name, description)` - backward-compatible, preserves existing status/dueDate/projectId/assigneeId
  2. `update(name, description, status, dueDate)` - updates core mutable fields, preserves projectId/assigneeId
  3. `update(name, description, status, dueDate, projectId)` - includes project linking, preserves assigneeId
  4. `update(name, description, status, dueDate, projectId, assigneeId)` - full mutable field update including assignment
- All update methods validate atomically; invalid inputs leave the object untouched.
- `copy()` creates a defensive copy preserving timestamps, projectId, assigneeId, and archived status.
- Tests mirror Contact coverage: constructor trimming, happy-path setters/update, status/dueDate validation, and every invalid-path exception message.

#### Validation & Error Handling

##### Validation Pipeline
```mermaid
graph TD
    A[Constructor input] --> B["validateTrimmedLength(taskId, 1-10)"]
    B -->|ok| C[trim & store taskId]
    B -->|fail| X[IllegalArgumentException]
    C --> D["validateTrimmedLength(name, 1-20)"]
    D -->|ok| E[trim & store name]
    D -->|fail| X
    E --> F["validateTrimmedLength(description, 1-50)"]
    F -->|ok| G[trim & store description]
    F -->|fail| X
    G --> H[default status to TODO if null]
    H --> I[store status enum]
    I --> J["validateOptionalDateNotPast(dueDate)"]
    J -->|ok| K[store dueDate or null]
    J -->|fail| X
```
- Constructor validates taskId, then delegates to setters for name/description.
- `validateTrimmedLength` measures `input.trim().length()` on the original input, then returns the trimmed value.
- Setters (`setName`, `setDescription`) use the same `validateTrimmedLength` pattern for updates.
- `update(...)` validates both fields first, then assigns both atomically if they pass.

##### Error Message Philosophy
- All strings come from `Validation.validateTrimmedLength`, so failures always say `<label> must not be null or blank` or `<label> length must be between X and Y`.
- Tests assert the exact messages so a wording change immediately fails the suite.

##### Propagation Flow
```mermaid
graph TD
    A[Client] --> B[Task constructor/setter/update]
    B --> C{Validation}
    C -->|pass| D[State updated]
    C -->|fail| E[IllegalArgumentException]
```
- No silent coercion; invalid data throws fast so tests/users fix the source input.

#### Testing Strategy

##### Approach & TDD
- Started with constructor trimming tests, then added invalid cases before writing setters/update so every branch had a failing test first.

##### Assertion Patterns
- AssertJ `hasFieldOrPropertyWithValue` keeps success assertions short.
- `assertThatThrownBy(...).hasMessage(...)` locks in the Validation wording for each failure mode.

##### Scenario Coverage
- Constructor stores trimmed values and rejects null/blank/too-long IDs, names, and descriptions.
- Setters accept valid updates and reject invalid ones with the same helper-generated messages.
- `update(...)` replaces both mutable fields atomically and never mutates on invalid input.
- `testUpdateRejectsInvalidValuesAtomically` (`@MethodSource`) enumerates invalid name/description pairs (blank/empty/null/over-length) and asserts the Task remains unchanged when validation fails.
- `testCopyRejectsNullInternalState` (`@ParameterizedTest`) uses reflection to corrupt each internal field (taskId, name, description), proving the `validateCopySource()` guard triggers for all null branches.
- `TaskServiceTest` mirrors the entity atomicity: invalid updates (blank name) throw and leave the stored task unchanged.


### [TaskService.java](../../src/main/java/contactapp/service/TaskService.java) / [TaskServiceTest.java](../../src/test/java/contactapp/service/TaskServiceTest.java)

#### Service Snapshot
- Depends on `TaskStore`, which is implemented by `JpaTaskStore` (Spring Data repository + mapper) for normal operation and `InMemoryTaskStore` for legacy `getInstance()` callers. As soon as the Spring bean initializes it registers itself as the singleton instance.
- Transactions wrap add/delete/update operations; read-only queries opt into `@Transactional(readOnly = true)` for efficient SQL on H2/Postgres.
- Service-level guards cover null task inputs and blank IDs. `Task.update(...)` enforces field rules so error messages stay aligned with the domain tests.
- `getDatabase()` and `getAllTasks()` return defensive copies, and `clearAllTasks()` stays package-private for test resets.

#### Persistence Flow
```mermaid
graph TD
    A[TaskService call] --> B{Operation}
    B -->|add| C["task != null?"]
    C -->|no| X[IllegalArgumentException]
    C -->|yes| D["store.existsById(taskId)?"]
    D -->|true| Y[return false]
    D -->|false| E["store.save(task)"]
    B -->|delete| F["validateNotBlank(taskId)"]
    F --> G["store.deleteById(trimmedId)"]
    B -->|update| H["validateNotBlank(taskId)"]
    H --> I["store.findById(trimmedId)"]
    I -->|empty| Y
    I -->|present| J["Task.update(newName, description, status, dueDate)"]
    J --> K["store.save(updated task)"]
```
- Duplicate IDs or missing rows simply return `false` so controllers can produce 409/404 responses without inspecting exceptions.
- Mapper conversions ensure persisted data always flows back through the domain constructor/update path for validation.

#### Testing Strategy
- `TaskServiceTest` is a Spring Boot test running on the `integration` profile (Postgres + Flyway via Testcontainers), so every operation exercises the real repositories/mappers instead of in-memory maps.
- `TaskServiceLegacyTest` cold-starts `getInstance()` outside Spring, proving the fallback still works and that legacy callers stay isolated.
- `TaskService` exposes a package-private `setClock(Clock)` hook used exclusively by tests so overdue calculations can be validated deterministically without mutating the domain validation rules.
- Mapper/repository tests sit alongside the service tests for faster feedback on schema or conversion issues.

##### Security Tests (Per-User Isolation)
- `getAllTasksAllUsers_requiresAdminRole` proves non-ADMIN users get `AccessDeniedException` when attempting to fetch all users' tasks.
- `getAllTasksAllUsers_returnsDataForAdmins` proves ADMIN users can fetch tasks from multiple users.
- `getTaskById_onlyReturnsCurrentUsersTasks` proves users cannot see tasks owned by other users.
- `deleteTask_doesNotAllowOtherUsersToDelete` proves users cannot delete tasks owned by other users.
- `updateTask_doesNotAllowCrossUserModification` proves users cannot update tasks owned by other users.

##### Specialized Query Methods

| Method | Description | Parameters |
|--------|-------------|------------|
| `getTasksByStatus(status)` | Filter tasks by workflow status | `TaskStatus` (TODO, IN_PROGRESS, DONE) |
| `getTasksDueBefore(date)` | Tasks with due date before specified date | `LocalDate` |
| `getTasksByProjectId(projectId)` | Tasks linked to a specific project | `String` projectId |
| `getUnassignedTasks()` | Tasks with null projectId (not linked to any project) | — |
| `getTasksByAssigneeId(assigneeId)` | Tasks assigned to a specific user | `UUID` assigneeId |
| `getOverdueTasks()` | Tasks past due date and status ≠ DONE | — (uses system clock) |
| `archiveTask(taskId)` | Soft-delete: sets `archived=true` | `String` taskId |
| `unarchiveTask(taskId)` | Restore: sets `archived=false` | `String` taskId |

All query methods return defensive copies and respect per-user isolation (only the authenticated user's tasks are returned).


## Appointments

### [Appointment.java](../../src/main/java/contactapp/domain/Appointment.java) / [AppointmentTest.java](../../src/test/java/contactapp/domain/AppointmentTest.java)

#### Service Snapshot
- Appointment IDs are required, trimmed, and immutable after construction (length 1-10).
- `appointmentDate` uses `java.util.Date`, must not be null or in the past, is stored/returned via defensive copies, and is serialized/deserialized as ISO 8601 with millis + offset (`yyyy-MM-dd'T'HH:mm:ss.SSSXXX`, UTC).
- Descriptions are required, trimmed, and capped at 50 characters; constructor and update share the same validation path.
- Optional `projectId` links appointments to projects (nullable, max 10 chars).
- Optional `taskId` links appointments to tasks (nullable, max 10 chars).
- `archived` boolean flag for soft-delete functionality (defaults to false, set via `setArchived()`).

#### Validation & Error Handling

##### Validation Pipeline
```mermaid
flowchart TD
    X[IllegalArgumentException]

    C1[Constructor inputs] --> C2["validateLength(appointmentId, 1-10)"]
    C2 -->|ok| C3[trim & store id]
    C2 -->|fail| X
    C3 --> C4[validateDateNotPast]
    C4 -->|ok| C5[defensive copy of date stored]
    C4 -->|fail| X
    C5 --> C6["validateLength(description, 1-50)"]
    C6 -->|ok| C7[trim & store description]
    C6 -->|fail| X
    U1[update newDate, newDescription] --> U2[validateDateNotPast]
    U2 -->|fail| X
    U2 -->|ok| U3["validateLength(description, 1-50)"]
    U3 -->|fail| X
    U3 -->|ok| U4[copy date + trim & store description]
```
- Constructor: `validateLength` validates/measures trimmed ID, then trim & store. Then delegates to setters for date + description.
- `validateLength` measures `input.trim().length()` on the original input, then the caller trims before storing (matches Contact/Task pattern).
- Dates are validated via `Validation.validateDateNotPast` and copied on set/get to prevent external mutation.
- `update(...)` validates both inputs before mutating, keeping updates atomic.

#### Testing Strategy
- `AppointmentTest` covers trimmed creation with defensive date copies, description setter happy path, invalid constructor cases (null/blank/over-length id/description, null/past dates), invalid description setters, invalid updates (null/past dates, bad descriptions) that leave state unchanged, and defensive getters.
- AssertJ getters/field checks verify stored values; future/past dates are relative to “now” to avoid flakiness.

##### Scenario Coverage
- `testSuccessfulCreationTrimsAndCopiesDate` validates trim/defensive copy on construction.
- `testUpdateReplacesValuesAtomically` confirms date/description updates and defensive date copy.
- `testSetDescriptionAcceptsValidValue` covers setter happy path.
- `testGetAppointmentDateReturnsDefensiveCopy` ensures callers can't mutate stored dates.
- `testConstructorValidation` enumerates invalid id/description/null/past date cases.
- `testSetDescriptionValidation` covers invalid description setter inputs.
- `testUpdateRejectsInvalidValuesAtomically` enumerates invalid update inputs and asserts state remains unchanged.
- `testCopyProducesIndependentInstance` verifies copy() produces an independent instance with identical values.
- `testCopyRejectsNullInternalState` (`@ParameterizedTest`) uses reflection to corrupt each internal field (appointmentId, appointmentDate, description), proving the `validateCopySource()` guard triggers for all null branches.

### [AppointmentService.java](../../src/main/java/contactapp/service/AppointmentService.java) / [AppointmentServiceTest.java](../../src/test/java/contactapp/service/AppointmentServiceTest.java)

#### Service Snapshot
- Uses `AppointmentStore` (JPA-backed) under Spring and `InMemoryAppointmentStore` when `getInstance()` is called before the context loads. As soon as the Spring bean initializes it registers itself as the canonical singleton.
- Transactions wrap add/delete/update operations; read-only queries use `@Transactional(readOnly = true)` like the other services.
- Service methods validate/trim IDs via `Validation.validateNotBlank`, but `Appointment.update(...)` enforces the date-not-past rule and description length so error messages match the domain layer.
- `getDatabase()`, `getAllAppointments()`, and `getAppointmentById()` return defensive copies so external code never mutates persistent state.

#### Persistence Flow
```mermaid
graph TD
    A[AppointmentService call] --> B{Operation}
    B -->|add| C["appointment != null?"]
    C -->|no| X[IllegalArgumentException]
    C -->|yes| D["store.existsById(appointmentId)?"]
    D -->|true| Y[return false]
    D -->|false| E["store.save(appointment)"]
    B -->|delete| F["validateNotBlank(appointmentId)"]
    F --> G["store.deleteById(trimmedId)"]
    B -->|update| H["validateNotBlank(appointmentId)"]
    H --> I["store.findById(trimmedId)"]
    I -->|empty| Y
    I -->|present| J["Appointment.update(date, description)"]
    J --> K["store.save(updated appointment)"]
```
- Duplicate IDs/missing rows return `false`; invalid fields bubble up as `IllegalArgumentException`, keeping the fail-fast philosophy intact.
- Mapper conversions preserve the Instant/Date handling so persisted timestamps match domain expectations.

#### Testing Strategy
- `AppointmentServiceTest` runs against Postgres + Flyway (`integration` profile via Testcontainers) and covers add/delete/update/defensive-copy behaviors end-to-end.
- `AppointmentServiceLegacyTest` validates the non-Spring fallback and uses reflection resets to isolate state between runs.
- Mapper/repository tests verify Instant↔Date conversion plus schema-level guarantees (e.g., NOT NULL/length constraints).

##### Security Tests (Per-User Isolation)
- `getAllAppointmentsAllUsers_requiresAdminRole` proves non-ADMIN users get `AccessDeniedException` when attempting to fetch all users' appointments.
- `getAllAppointmentsAllUsers_returnsDataForAdmins` proves ADMIN users can fetch appointments from multiple users.
- `getAppointmentById_onlyReturnsCurrentUsersAppointments` proves users cannot see appointments owned by other users.
- `deleteAppointment_doesNotAllowCrossUserDeletion` proves users cannot delete appointments owned by other users.
- `updateAppointment_doesNotAllowCrossUserModification` proves users cannot update appointments owned by other users.


## Projects

### [Project.java](../../src/main/java/contactapp/domain/Project.java) / [ProjectTest.java](../../src/test/java/contactapp/domain/ProjectTest.java)

#### Service Snapshot
- Project IDs are required, trimmed, and immutable after construction (length 1-10).
- Name (≤50 chars) is required and trimmed via `Validation.validateTrimmedLength`.
- Description (0-100 chars) allows blank values via `Validation.validateTrimmedLengthAllowBlank`.
- `status` is a required `ProjectStatus` enum (ACTIVE, ON_HOLD, COMPLETED, ARCHIVED); validated via `Validation.validateNotNull`.
- `update(name, description, status)` validates all fields atomically before mutation; invalid inputs leave the object untouched.
- `copy()` creates a defensive copy by validating source state and reusing the public constructor.

#### Validation & Error Handling

##### Validation Pipeline
```mermaid
graph TD
    A[Constructor input] --> B["validateTrimmedLength(projectId, 1-10)"]
    B -->|ok| C[store projectId]
    B -->|fail| X[IllegalArgumentException]
    C --> D["validateTrimmedLength(name, 1-50)"]
    D -->|ok| E[store name]
    D -->|fail| X
    E --> F["validateTrimmedLengthAllowBlank(description, 0-100)"]
    F -->|ok| G[store description]
    F -->|fail| X
    G --> H["validateNotNull(status)"]
    H -->|ok| I[store status enum]
    H -->|fail| X
```
- Constructor validates projectId, then delegates to setters for name/description/status.
- `validateTrimmedLength` trims input before length check, returning the trimmed value.
- `validateTrimmedLengthAllowBlank` permits empty strings when minLength=0 (description only).
- `validateNotNull` ensures enum status is never null.

#### Testing Strategy
- `ProjectTest` (51 tests) covers constructor trimming, setter/update happy paths, invalid constructor/setter/update cases (null/blank/over-length), atomic update rejection, and defensive copy verification.
- `ProjectStatusTest` (12 tests) validates all enum values and their string representations.

##### Scenario Coverage
- Constructor stores trimmed values and rejects null/blank/too-long IDs and names.
- Description allows empty strings but rejects over-length values.
- Status rejects null with `IllegalArgumentException`.
- `update(...)` replaces all mutable fields atomically and never mutates on invalid input.
- `testCopyRejectsNullInternalState` uses reflection to corrupt each internal field, proving `validateCopySource()` guard triggers.


### [ProjectService.java](../../src/main/java/contactapp/service/ProjectService.java) / [ProjectServiceTest.java](../../src/test/java/contactapp/service/ProjectServiceTest.java)

#### Service Snapshot
- Depends on `ProjectStore`, which is implemented by `JpaProjectStore` (Spring Data repository + mapper) for normal operation and `InMemoryProjectStore` for legacy `getInstance()` callers.
- Transactions wrap add/delete/update operations; read-only queries use `@Transactional(readOnly = true)`.
- Per-user data isolation enforces that users only see their own projects.
- CRUD methods: `addProject()`, `deleteProject()`, `updateProject(id, name, description, status)`.
- Query methods: `getAllProjects()`, `getAllProjectsAllUsers()` (ADMIN only), `getProjectById()`, `getProjectsByStatus()`.
- Contact linking: `addContactToProject()`, `removeContactFromProject()`, `getProjectContacts()`, `getContactProjects()`.
- `getDatabase()` and `getAllProjects()` return defensive copies; `clearAllProjects()` stays package-private for test resets.

#### Persistence Flow
```mermaid
graph TD
    A[ProjectService call] --> B{Operation}
    B -->|add| C["project != null?"]
    C -->|no| X[IllegalArgumentException]
    C -->|yes| D["store.existsById(projectId)?"]
    D -->|true| Y[DuplicateResourceException]
    D -->|false| E["store.insert(project, user)"]
    B -->|delete| F["validateNotBlank(projectId)"]
    F --> G["store.deleteById(trimmedId, user)"]
    B -->|update| H["validateNotBlank(projectId)"]
    H --> I["store.findById(trimmedId, user)"]
    I -->|empty| Y2[return false]
    I -->|present| J["Project.update(name, description, status)"]
    J --> K["store.save(updated project, user)"]
    B -->|getByStatus| L["store.findByStatus(user, status)"]
```
- Duplicate IDs throw `DuplicateResourceException` for 409 Conflict responses.
- Missing rows return `false` so controllers can produce 404 responses.
- All operations scope to the authenticated user via `getCurrentUser()`.

#### Testing Strategy
- `ProjectServiceTest` (28 tests) is a Spring Boot test running on the `integration` profile (Postgres + Flyway via Testcontainers).
- `InMemoryProjectStoreTest` validates the non-Spring fallback store.
- Mapper/repository tests sit alongside for faster feedback on schema or conversion issues.

##### Security Tests (Per-User Isolation)
- `getAllProjectsAllUsers_requiresAdminRole` proves non-ADMIN users get `AccessDeniedException`.
- `getAllProjectsAllUsers_returnsDataForAdmins` proves ADMIN users can fetch projects from all users.
- `getProjectById_onlyReturnsCurrentUsersProjects` proves users cannot see projects owned by others.
- `deleteProject_doesNotAllowCrossUserDeletion` proves users cannot delete projects owned by others.
- `updateProject_doesNotAllowCrossUserModification` proves users cannot update projects owned by others.
