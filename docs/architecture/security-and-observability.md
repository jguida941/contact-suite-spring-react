# Security and observability

[Authentication flow](#authentication-flow) follows a sign-in request. [Observability infrastructure](#observability-infrastructure) covers correlation IDs, request logging, rate limiting, and PII masking. See the [threat model](threat-model.md) for trust boundaries.

## Security Infrastructure

Phase 5 delivered the following foundational pieces and they remain the backbone of the security stack:

**Password Hashing (ADR-0018)**: BCrypt (Spring Security's `BCryptPasswordEncoder`) selected for portability across CI/dev/prod environments and existing FIPS-validated implementations. Argon2 remains the long-term goal for memory-hard hashing; migration strategy includes `algorithm` column for dual-algorithm support with transparent rehashing on login.

**Authentication Evolution (ADR-0043)**: Migrated from localStorage (XSS vulnerability FRONTEND-SEC-01) to HttpOnly `auth_token` cookies. Migration timeline: dual support opened 2025-12-05, enforcement date 2026-01-05 when Authorization header will be rejected. Rollback available via `LEGACY_TOKEN_ALLOWED=true` feature flag.

**CSRF Protection**: Double-submit cookie pattern via `CookieCsrfTokenRepository` with `XorCsrfTokenRequestAttributeHandler` for BREACH protection. Sets `XSRF-TOKEN` cookie (HttpOnly=false so JavaScript can read it) with `SameSite=Lax` via cookie customizer. Container-level SameSite enforcement via `TomcatConfig` with `Rfc6265CookieProcessor.setSameSiteCookies()` provides defense-in-depth. Frontend reads cookie and sends value in `X-XSRF-TOKEN` header for state-changing requests. Alternative approaches (e.g., `SpaCsrfTokenRequestHandler`, `.spa()`) are equally valid.

**Session vs API tokens**: Tokens now carry `token_use`:
- `session`: Browser flow. Fingerprinted (`fph` claim) and bound to HttpOnly fingerprint cookie. Issued by `/api/auth/login` and `/api/auth/register`; refresh rotates fingerprint via `/api/auth/refresh`.
- `api`: Programmatic flow. No fingerprint claim or cookie requirement; intended for `Authorization: Bearer` only. Issued by `/api/auth/api-token` and rejected by the filter if a fingerprint claim is present.

**Security Hardening** (December 2025):
- **JWT Token IDs**: All tokens now include unique `jti` claim (UUID) for future revocation support
- **Fingerprint Enforcement**: Set `jwt.require-fingerprint=true` in production to reject legacy tokens without fingerprint binding
- **Rate Limit Namespacing**: User-based rate limit keys now prefixed with `API:` to prevent potential key collisions
- **Data Isolation**: `findAll()` methods deprecated with `@Deprecated(since="1.0", forRemoval=true)` - use user-scoped alternatives
- **Proxy Security**: Document `X-Forwarded-For` handling requirements for production reverse proxy configurations

### [User.java](../../src/main/java/contactapp/security/User.java) / [UserTest.java](../../src/test/java/contactapp/security/UserTest.java)

#### Entity Snapshot
- User entity implements Spring Security's `UserDetails` interface for seamless authentication integration.
- **UUID primary key** (`id` field) with `@GeneratedValue(strategy = GenerationType.UUID)` for non-enumerable identifiers (ADR-0052 Batch 1).
- **`@JsonIgnore`** on password field and getter prevents BCrypt hash leakage in JSON serialization (ADR-0052 Batch 1).
- Field constraints defined in `Validation.java`: username (1-50 chars), email (1-100 chars, valid format), password (1-255 chars, BCrypt hash required).
- Constructor validates all fields, trims username/email, and rejects raw passwords (must start with `$2a$`, `$2b$`, or `$2y$`).
- Role enum (`USER`, `ADMIN`) stored as string; default is `USER`.
- JPA lifecycle callbacks (`@PrePersist`, `@PreUpdate`) manage `createdAt` and `updatedAt` timestamps.

#### Validation Pipeline
```mermaid
graph TD
    A[Constructor input] --> B["validateTrimmedLength(username, 1-50)"]
    B -->|ok| C[store trimmed username]
    B -->|fail| X[IllegalArgumentException]
    C --> D["validateEmail(email)"]
    D -->|ok| E[trim & store email]
    D -->|fail| X
    E --> F["validateLength(password, 1-255)"]
    F -->|ok| G[BCrypt pattern check]
    F -->|fail| X
    G -->|ok| H[store password]
    G -->|fail| X
    H --> I["validateNotNull(role)"]
    I -->|ok| J[store role]
    I -->|fail| X
```
- `validateTrimmedLength()` validates and returns trimmed username in one call.
- `validateEmail()` checks both length (1-100) and format via regex pattern.
- `validateNotNull()` uses the new enum helper for consistent null checking.
- BCrypt pattern `^\\$2[aby]\\$.+` ensures passwords are pre-hashed; raw passwords rejected immediately.

#### Testing Strategy
- `UserTest` covers successful creation with valid BCrypt hash, trimming behavior, UserDetails interface methods (`getAuthorities`, account status), and all validation edge cases.
- Parameterized tests exercise null/blank/over-length inputs for username, email, and password.
- Invalid email format tests cover common malformed patterns (missing @, missing domain, double dots).
- BCrypt requirement test confirms plain-text passwords are rejected.

#### Scenario Coverage
- `testSuccessfulCreation` validates all fields stored correctly with valid BCrypt hash.
- `testConstructorTrimsUsernameAndEmail` proves normalization on both fields.
- `testGetAuthoritiesReturnsRoleWithPrefix` verifies Spring Security `ROLE_` prefix.
- `testEmailInvalidFormatThrows` enumerates malformed email patterns.
- `testPasswordMustBeBcryptHash` confirms raw password rejection.
- Boundary tests use `emailOfLength()` helper to generate valid emails at max length.

### [UserRepository.java](../../src/main/java/contactapp/security/UserRepository.java)
- Spring Data JPA repository extending `JpaRepository<User, UUID>` (UUID primary key per ADR-0052).
- Methods: `findByUsername`, `findByEmail`, `existsByUsername`, `existsByEmail`.
- Used by `CustomUserDetailsService` for authentication lookups.

### [JwtService.java](../../src/main/java/contactapp/security/JwtService.java)
- JWT token generation and validation using HMAC-SHA256.
- Configurable via `jwt.secret` (Base64-encoded, UTF-8 fallback) and `jwt.expiration` (default 30 minutes).
- **Hardened claims (ADR-0052 Batch 1)**: issuer (`contact-service`), audience (`contact-service-api`), 60-second clock skew tolerance.
- Methods: `generateToken()`, `extractUsername()`, `isTokenValid()`, `extractClaim()`.

### [JwtAuthenticationFilter.java](../../src/main/java/contactapp/security/JwtAuthenticationFilter.java)
- `OncePerRequestFilter` that extracts JWTs from the HttpOnly `auth_token` cookie (preferred) with `Authorization: Bearer <token>` header fallback for API clients.
- Extracts username from JWT, loads user via `UserDetailsService`, validates token, and sets `SecurityContextHolder`.
- Invalid/expired tokens silently continue without authentication (endpoints handle 401).

### [SecurityConfig.java](../../src/main/java/contactapp/security/SecurityConfig.java)
- Configures Spring Security filter chain with stateless session management (JWT).
- **401/403 handling (ADR-0052 Batch 1)**: `AuthenticationEntryPoint` returns 401 JSON for unauthenticated requests; `AccessDeniedHandler` returns 403 JSON for insufficient permissions.
- CSRF tokens issued via `CookieCsrfTokenRepository` for browser routes while `/api/**` relies on JWT; BCrypt password encoder bean.
- Public endpoints: `/api/auth/**`, `/actuator/health`, `/actuator/info`, `/swagger-ui/**`, `/error`, static SPA files.
- Protected endpoints: `/api/v1/**` require authenticated users with valid JWT.
- CORS configured via `cors.allowed-origins` property for SPA development (default: `localhost:5173,localhost:8080`).
- Security headers: `Content-Security-Policy` (`frame-ancestors 'none'`, script/style/img/font/connect/form-action/base-uri/object-src), `Permissions-Policy` (disables geolocation, camera, microphone, payment, usb, sensors), `X-Content-Type-Options`, `X-Frame-Options` (DENY), `Referrer-Policy` (strict-origin-when-cross-origin). Note: `frame-ancestors 'none'` provides stronger clickjacking protection than `'self'` since this app has no legitimate iframe embedding use case.

### [CustomUserDetailsService.java](../../src/main/java/contactapp/security/CustomUserDetailsService.java)
- Implements `UserDetailsService` for Spring Security authentication.
- Loads users from `UserRepository` by username; throws `UsernameNotFoundException` if not found.

### [AuthController.java](../../src/main/java/contactapp/api/AuthController.java)
- REST controller for authentication operations at `/api/auth` (see ADR-0038).
- **DTOs**: `LoginRequest` (username, password), `RegisterRequest` (username, email, password), `AuthResponse` (token, username, email, role, expiresIn).
- Uses `AuthenticationManager` for credential verification and `JwtService` for token generation.
- Duplicate username/email checks via `UserRepository` methods.
- Exposes `GET /api/auth/csrf-token` so the SPA can fetch the `XSRF-TOKEN` value for double-submit protection now that JWTs live in HttpOnly cookies.
- Uses a dedicated `app.auth.cookie.secure` configuration property (overridable via `APP_AUTH_COOKIE_SECURE`/`COOKIE_SECURE`) so the auth cookie can be forced to Secure=true in production without conflating it with the servlet session cookie settings.

### Auth Endpoint Summary
| Endpoint | Method | Description | Success | Errors |
|----------|--------|-------------|---------|--------|
| `/api/auth/csrf-token` | GET | Fetch CSRF token for SPA clients | 200 + JSON with token | - |
| `/api/auth/login` | POST | Authenticate user | 200 + HttpOnly JWT cookie (token omitted from body) | 400 (validation), 401 (invalid credentials) |
| `/api/auth/register` | POST | Register new user | 201 + HttpOnly JWT cookie (token omitted from body) | 400 (validation), 409 (duplicate username/email) |
| `/api/auth/refresh` | POST | Refresh JWT token (sliding session) | 200 + new HttpOnly JWT cookie | 401 (token expired or invalid) |
| `/api/auth/logout` | POST | Invalidate session | 204 No Content | - |

### Auth HTTP Status Codes
| Status | Meaning      | When Used                                        |
|--------|--------------|--------------------------------------------------|
| 200    | OK           | Login successful                                 |
| 201    | Created      | Registration successful                          |
| 204    | No Content   | Logout successful                                |
| 400    | Bad Request  | Validation error (blank/invalid fields)          |
| 401    | Unauthorized | Invalid credentials (login only)                 |
| 409    | Conflict     | Username or email already exists (register only) |

### Role-Based Access Control
- Controllers annotated with `@PreAuthorize("hasAnyRole('USER', 'ADMIN')")` require authenticated users.
- `@SecurityRequirement(name = "bearerAuth")` documents JWT requirement in OpenAPI spec.
- SPA relies on HttpOnly cookies for tokens while caching profile metadata in `sessionStorage` via `tokenStorage`/`useProfile`, so no JS-accessible token is stored (profile cache clears when the browser ends the session—subject to browser restore/bfcache behavior).

### Security Tests

#### Testing Strategy
- `JwtServiceTest` unit tests the JWT token lifecycle (generation, extraction, validation) using reflection to inject test secrets.
- `JwtAuthenticationFilterTest` mocks the filter chain and verifies SecurityContext population for valid/invalid tokens.
- `CustomUserDetailsServiceTest` mocks the repository to verify user lookup and exception handling.
- `AuthControllerTest` integration tests for login/register endpoints (validation, success, conflicts, auth failures).

#### [JwtServiceTest.java](../../src/test/java/contactapp/security/JwtServiceTest.java) Scenario Coverage
- `generateTokenContainsUsernameClaim` proves tokens include the subject claim with the username.
- `isTokenValidReturnsTrueForValidToken` verifies validation passes for freshly generated tokens.
- `isTokenValidReturnsFalseForDifferentUser` ensures tokens are rejected when the user doesn't match.
- `extractUsernameThrowsWhenTokenExpired` confirms `ExpiredJwtException` is thrown for expired tokens.
- `extractClaimReturnsCustomClaim` verifies custom claims (e.g., role) can be extracted from tokens.
- `fallbackToUtf8SecretWhenBase64DecodingFails` proves the UTF-8 fallback works when Base64 decoding fails.

#### [JwtAuthenticationFilterTest.java](../../src/test/java/contactapp/security/JwtAuthenticationFilterTest.java) Scenario Coverage
- `skipsFilterWhenAuthorizationHeaderMissing` ensures requests without a JWT cookie/header proceed without authentication.
- `proceedsWhenTokenInvalid` confirms invalid tokens don't block the filter chain and leave SecurityContext empty.
- `setsAuthenticationWhenTokenValid` verifies valid tokens populate SecurityContext with the authenticated user.

#### [CustomUserDetailsServiceTest.java](../../src/test/java/contactapp/security/CustomUserDetailsServiceTest.java) Scenario Coverage
- `loadUserReturnsUserDetailsWhenFound` proves successful user lookup returns the UserDetails.
- `loadUserThrowsWhenMissing` confirms `UsernameNotFoundException` is thrown when user doesn't exist.

#### [AuthControllerTest.java](../../src/test/java/contactapp/AuthControllerTest.java) Scenario Coverage
- `register_validRequest_returns201WithToken` proves successful registration returns JWT and user info.
- `register_validRequest_userPersistedInDatabase` verifies user is actually saved to repository.
- `login_validCredentials_returns200WithToken` proves successful login returns JWT with user details.
- `login_adminUser_returnsAdminRole` confirms admin users get ADMIN role in response.
- `login_wrongPassword_returns401` verifies invalid password returns 401 Unauthorized.
- `login_nonexistentUser_returns401` confirms missing user returns generic 401 (prevents enumeration).
- `register_duplicateUsername_returns409` proves duplicate username triggers 409 Conflict.
- `register_duplicateEmail_returns409` proves duplicate email triggers 409 Conflict.
- `register_invalidInput_returns400` (parameterized) covers blank/long username, invalid email format, short password.
- `login_invalidInput_returns400` (parameterized) covers blank username/password validation.
- `register_malformedJson_returns400` / `login_malformedJson_returns400` verify malformed JSON handling.
- `register_usernameAtMaxLength_accepted` / `register_passwordAtMinLength_accepted` boundary tests.

#### Multi-User Data Isolation Tests

Each service enforces per-user data isolation via `user_id` foreign keys. Tests use a `runAs(username, role, action)` helper to simulate different authenticated users and verify cross-user access is blocked:

| Service            | Test Class               | Key Scenarios                                                                                                                                                                                                      |
|--------------------|--------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| ContactService     | `ContactServiceTest`     | `getAllContactsAllUsers_requiresAdminRole`, `getContactById_onlyReturnsCurrentUsersRecords`, `deleteContact_doesNotRemoveOtherUsersData`, `updateContact_doesNotAffectOtherUserRecords`                            |
| TaskService        | `TaskServiceTest`        | `getAllTasksAllUsers_requiresAdminRole`, `getTaskById_onlyReturnsCurrentUsersTasks`, `deleteTask_doesNotAllowOtherUsersToDelete`, `updateTask_doesNotAllowCrossUserModification`                                   |
| AppointmentService | `AppointmentServiceTest` | `getAllAppointmentsAllUsers_requiresAdminRole`, `getAppointmentById_onlyReturnsCurrentUsersAppointments`, `deleteAppointment_doesNotAllowCrossUserDeletion`, `updateAppointment_doesNotAllowCrossUserModification` |

See the per-user isolation scenarios in the [domain and service reference](domain-services.md).

### Mutation Tests (Service Layer)

#### Testing Strategy
- Mutation tests target specific PIT mutants that survive standard coverage.
- Each test exercises the `DataIntegrityViolationException` catch block in `add*()` methods.
- Mocks simulate race conditions where `existsById()` returns false but `save()` throws due to a concurrent insert.

#### Scenario Coverage
- `ContactServiceMutationTest.addContactReturnsFalseWhenStoreThrowsIntegrityViolation` kills the mutant that blindly returns `true` from `addContact()` by verifying the catch block returns `false`.
- `TaskServiceMutationTest.addTaskReturnsFalseWhenStoreThrowsIntegrityViolation` same pattern for TaskService.
- `AppointmentServiceMutationTest.addAppointmentReturnsFalseWhenStoreThrowsIntegrityViolation` same pattern for AppointmentService.

### Authentication Flow
```mermaid
sequenceDiagram
    participant C as Client
    participant F as JwtAuthFilter
    participant J as JwtService
    participant U as UserDetailsService
    participant FP as TokenFingerprintService
    participant S as SecurityContext

    C->>F: Request with JWT cookie + fingerprint cookie
    F->>J: extractUsername(token)
    J-->>F: username
    F->>U: loadUserByUsername(username)
    U-->>F: UserDetails
    F->>J: isTokenValid(token, userDetails)
    J-->>F: true
    F->>J: extractFingerprintHash(token)
    J-->>F: expectedHash (or null)
    alt Fingerprint claim present
        F->>FP: extractFingerprint(request)
        FP-->>F: fingerprint cookie value
        F->>FP: verifyFingerprint(fingerprint, expectedHash)
        FP-->>F: true (SHA-256 match)
    end
    F->>S: setAuthentication(authToken)
    F-->>C: Continue to controller
```


## Observability Infrastructure

The same security/observability pass introduced the following request tracing, logging, and rate-limiting building blocks. See [ADR-0040](../adrs/ADR-0040-request-tracing-and-logging.md), [ADR-0041](../adrs/ADR-0041-pii-masking-in-logs.md), and [ADR-0042](../adrs/ADR-0042-docker-containerization-strategy.md).

### Filter Chain Order
```
Request → CorrelationIdFilter(1) → RateLimitingFilter(5) → RequestLoggingFilter(10) → JwtAuthFilter → Controllers
```

### [CorrelationIdFilter.java](../../src/main/java/contactapp/config/CorrelationIdFilter.java)
- Extracts `X-Correlation-ID` header or generates UUID if missing/invalid.
- Stores in SLF4J MDC for automatic inclusion in all log entries.
- Sanitizes IDs: max 64 chars, alphanumeric + hyphens/underscores only (prevents log injection).

### [RequestLoggingFilter.java](../../src/main/java/contactapp/config/RequestLoggingFilter.java)
- Logs HTTP method, URI, sanitized query string, masked client IP, and user agent.
- Configurable via `logging.request.enabled` property.
- Sensitive query parameters masked: token, password, api_key, secret, auth.
- IPv4 last octet masked (e.g., `192.168.1.***`), IPv6 fully masked.

### [RateLimitingFilter.java](../../src/main/java/contactapp/config/RateLimitingFilter.java)
- Token bucket rate limiting via Bucket4j with Caffeine bounded caches.
- Login: 5 req/min per IP, Register: 3 req/min per IP, API: 100 req/min per user.
- Returns 429 with `Retry-After` header and JSON error body.

### [PiiMaskingConverter.java](../../src/main/java/contactapp/config/PiiMaskingConverter.java)
- Custom Logback converter that masks PII in log messages.
- Phone numbers: shows last 4 digits (`***-***-1234`).
- Addresses: preserves city/state, masks street/zip (`*** Cambridge, MA ***`).

### [RequestUtils.java](../../src/main/java/contactapp/config/RequestUtils.java)
- Utility for client IP extraction supporting reverse proxies.
- Header priority: `X-Forwarded-For` → `X-Real-IP` → `RemoteAddr`.

### Observability Tests

#### [CorrelationIdFilterTest.java](../../src/test/java/contactapp/config/CorrelationIdFilterTest.java) Scenario Coverage
- `doFilterInternal_preservesValidHeader` verifies existing correlation IDs are propagated.
- `doFilterInternal_generatesIdWhenHeaderMissing` confirms UUID generation for missing headers.
- `doFilterInternal_generatesIdWhenHeaderInvalid` proves invalid characters trigger regeneration.
- `doFilterInternal_rejectsOverlyLongIds` tests the max length boundary rejection.
- `doFilterInternal_acceptsIdAtMaxLength` confirms 64-char IDs are accepted.
- `doFilterInternal_rejectsIdJustOverMaxLength` confirms 65-char IDs are rejected (boundary test).
- `doFilterInternal_trimsValidHeaderBeforePropagating` verifies whitespace trimming.

#### [RequestLoggingFilterTest.java](../../src/test/java/contactapp/config/RequestLoggingFilterTest.java) Scenario Coverage
- `doFilterInternal_logsRequestAndResponseWhenEnabled` verifies logging output format.
- `doFilterInternal_skipsLoggingWhenDisabled` confirms disabled filter passes through silently.
- `doFilterInternal_includesQueryStringInLogWhenPresent` tests query string inclusion.
- `doFilterInternal_logsRequestWithoutQueryString` confirms clean output without query params.
- `doFilterInternal_logsDurationInResponse` verifies duration is captured in milliseconds.
- `maskClientIp_masksIpv4LastOctet` proves IPv4 masking preserves first 3 octets.
- `maskClientIp_masksIpv6Addresses` confirms IPv6 addresses are fully masked.
- `sanitizeQueryString_redactsSensitiveParameters` tests sensitive param masking (token, password, etc.).
- `sanitizeQueryString_returnsNullForBlankInput` confirms null handling.
- `sanitizeUserAgent_stripsControlCharacters` prevents log injection via user agent.

#### [RateLimitingFilterTest.java](../../src/test/java/contactapp/config/RateLimitingFilterTest.java) Scenario Coverage
- `testLoginEndpoint_allowsRequestsWithinLimit` verifies requests under limit pass.
- `testLoginEndpoint_blocksRequestsExceedingLimit` confirms 429 after limit exceeded.
- `testLoginEndpoint_separateLimitsPerIp` proves each IP has independent bucket.
- `testRegisterEndpoint_enforcesRateLimit` tests registration endpoint limits.
- `testApiEndpoint_enforcesRateLimitPerUser` verifies per-user API limiting.
- `testApiEndpoint_separateLimitsPerUser` proves user isolation.
- `testApiEndpoint_passesThoughWhenNotAuthenticated` confirms unauthenticated passthrough.
- `testNonRateLimitedPath_alwaysPassesThrough` tests excluded paths.
- `testXForwardedForHeader_usedForIpExtraction` verifies proxy header support.
- `testXForwardedForHeader_handlesMultipleIps` tests comma-separated IP handling.
- `testRetryAfterHeader_setCorrectly` confirms Retry-After header format.
- `testClearBuckets_resetsAllLimits` tests bucket reset functionality.
- `testJsonResponseFormat` verifies 429 response body structure.
- `calculateWaitTimeUsesProbeEstimate` tests wait time calculation.
- `calculateWaitTime_returnsAtLeastOneSecond` confirms minimum 1s retry window.
- `clearBuckets_resetsBucketsAndAllowsNewRequests` verifies reset allows new requests.
- `calculateWaitTimeReturnsOneWhenTokensAvailable` edge case coverage.
- `testBucketCounting` verifies bucket token consumption.

#### [PiiMaskingConverterTest.java](../../src/test/java/contactapp/config/PiiMaskingConverterTest.java) Scenario Coverage
- `convert_masksPhonesAndAddresses` tests combined phone + address masking.
- `convert_masksSevenDigitPhoneFallback` verifies non-10-digit phone handling.
- `convert_handlesNullMessagesGracefully` confirms null safety.

#### [RequestUtilsTest.java](../../src/test/java/contactapp/config/RequestUtilsTest.java) Scenario Coverage
- `getClientIp_prefersFirstXForwardedForEntry` tests header priority.
- `getClientIp_usesXRealIpWhenForwardedForMissing` confirms fallback chain.
- `getClientIp_fallsBackToRemoteAddress` tests final fallback.
- `getClientIp_returnsUnknownWhenNoSourcesPresent` confirms default handling.

#### [JacksonConfigTest.java](../../src/test/java/contactapp/config/JacksonConfigTest.java) Scenario Coverage
- `objectMapperRejectsBooleanCoercion` confirms strict schema compliance.
- `objectMapperRejectsNumericCoercion` verifies string field type enforcement.
