# Local development and CLI

Start the React app and Spring Boot API, choose a database, and run the test suite. [Command reference](#command-reference) · [Environment configuration](#environment-configuration) · [Docker setup](DOCKER_SETUP.md).

## System Requirements

| Tool | Version | Notes |
|------|---------|-------|
| **Java** | 17+ | Temurin JDK 17 recommended |
| **Apache Maven** | 3.9+ | For building and testing |
| **Node.js** | 22+ | For frontend development (matches pom.xml) |
| **npm** | 8+ | Comes with Node.js |
| **Python** | 3.8+ | For development scripts (`dev_stack.py`) |
| **Docker** | 20.10+ | For Postgres dev database (optional) |
| **Docker Compose** | 2.0+ | For multi-container setup (optional) |

**Hardware:** 2GB RAM minimum, 500MB free disk space.

**Operating systems:** Linux, macOS, Windows (WSL2 recommended for Windows).

## Getting Started

### Quick Start (Recommended)
The easiest way to get started is with the unified CLI tool:

```bash
# Install CLI dependencies (one-time)
pip install -r scripts/requirements.txt

# Start development environment (backend + frontend)
./scripts/run dev                    # H2 in-memory database (fastest)
./scripts/run dev --db postgres      # Postgres via Docker (data persists)

# Check service health
./scripts/run health

# Run all tests
./scripts/run test
```

> **Development URLs** (when running `./scripts/run dev`):
> | URL | Purpose |
> |-----|---------|
> | **http://localhost:5173** | React UI (use this for the web app) |
> | http://localhost:8080/api/v1/* | REST API (JSON responses only) |
> | http://localhost:8080/swagger-ui.html | API documentation |
> | http://localhost:8080/actuator/health | Health check endpoint |

See [CLI Tool](#cli-tool) section for full command reference.

### Prerequisites
1. Install Java 17 and Apache Maven (3.9+).
2. Install Python 3.8+ (for CLI tool and scripts).
3. Install Docker (optional, for Postgres persistence).

### Manual Setup (Alternative)
If you prefer direct commands over the CLI tool:

1. **Run tests**: `mvn verify` compiles everything, executes the JUnit suite, and runs quality gates.
2. **Development mode** (backend only): `mvn spring-boot:run` (H2 in-memory database)
   - Health/info actuator endpoints at `http://localhost:8080/actuator/health`
   - **Swagger UI** at `http://localhost:8080/swagger-ui.html`
   - **OpenAPI spec** at `http://localhost:8080/v3/api-docs`
   - REST APIs at `/api/v1/contacts`, `/api/v1/tasks`, `/api/v1/appointments`, `/api/v1/projects`
3. **Frontend development** (hot reload):
   ```bash
   cd ui/contact-app
   npm install
   npm run dev        # Starts Vite at http://localhost:5173
   ```

### Persisting Dev Data with Postgres
The default profile uses in-memory H2, so data disappears when the backend stops. For persistent data:

```bash
./scripts/run dev --db postgres      # CLI tool handles Docker + env vars automatically
```

Or manually:
```bash
./scripts/run db start               # Start Postgres container
mvn spring-boot:run -Dspring-boot.run.profiles=dev
```

### Production Build
```bash
./scripts/run prod-local             # Build JAR + run with production settings
# Or manually:
mvn package -DskipTests && java -jar target/*.jar
```

### Test Profiles
| Command | Description |
|---------|-------------|
| `./scripts/run test` | Run all quality checks |
| `./scripts/run test --unit` | JUnit unit tests only |
| `./scripts/run test --fast` | Skip slow tests (mutation, fuzzing) |
| `mvn test -Plegacy-singleton` | Legacy `getInstance()` suites |

Open the folder in IntelliJ/VS Code for IDE assistance—the Maven project model is auto-detected.

**Milestone snapshot.** The recorded Linux build ran **1,107 tests** covering the JPA path, legacy singleton fallbacks, JWT auth, User entity validation, Project CRUD, and validation helpers (PIT mutation coverage 84% with 90% line coverage). See [Phase Roadmap & Highlights](../showcase/project-history.md#phase-roadmap--highlights) for details.

## CLI Tool

The Contact Suite CLI (`./scripts/run`) provides a unified developer experience with predictable commands for local development, testing, and database management. See [`docs/design-notes/notes/clitool.md`](../design-notes/notes/clitool.md) for the full design document.

### Why a CLI Tool?
Before the CLI, developers needed to remember multiple fragmented commands:

| Old Way | New Way |
|---------|---------|
| `python scripts/dev_stack.py --database postgres` | `./scripts/run dev --db postgres` |
| `docker compose -f docker-compose.dev.yml up -d` | `./scripts/run db start` |
| `mvn test && mvn pitest:mutationCoverage` | `./scripts/run test` |
| `python scripts/api_fuzzing.py --start-app` | `./scripts/run test --security` |
| `python scripts/serve_quality_dashboard.py` | `./scripts/run qa-dashboard` |

### Command Reference

| Command | Description |
|---------|-------------|
| `./scripts/run dev` | Start development environment (backend + frontend) |
| `./scripts/run dev --db postgres` | Start with Postgres instead of H2 |
| `./scripts/run prod-local` | Build and run production-like JAR |
| `./scripts/run test` | Run all quality checks |
| `./scripts/run test --fast` | Skip slow tests (mutation, fuzzing) |
| `./scripts/run qa-dashboard` | View quality metrics in browser |
| `./scripts/run db start` | Start Postgres container |
| `./scripts/run db stop` | Stop Postgres container |
| `./scripts/run db status` | Check database status |
| `./scripts/run db reset` | Reset database (destructive) |
| `./scripts/run ci-local` | Reproduce CI pipeline locally |
| `./scripts/run health` | Check service health |
| `./scripts/run dashboard` | Open DevOps dashboard in browser |
| `./scripts/run setup-ssl` | Generate local SSL keystore for HTTPS |

### CLI Architecture

```mermaid
graph TD
    subgraph CLI["./scripts/run (Shell Shim)"]
        A[./scripts/run] --> B[cs_cli.py]
    end

    subgraph Commands["Commands"]
        B --> C[cs dev]
        B --> D[cs test]
        B --> E[cs db]
        B --> F[cs health]
        B --> G[cs prod-local]
        B --> H[cs ci-local]
        B --> I[cs qa-dashboard]
    end

    subgraph Helpers["Helper Modules"]
        C --> J[runtime_env.py]
        C --> K[dev_stack.py]
        D --> L[api_fuzzing.py]
        I --> M[serve_quality_dashboard.py]
        I --> N[ci_metrics_summary.py]
    end

    subgraph Services["External Services"]
        C --> O[Maven/Spring Boot]
        C --> P[npm/Vite]
        E --> Q[Docker Compose]
    end
```

### Development Flow

```mermaid
flowchart LR
    A[Developer] --> B{Task?}
    B -->|Start coding| C["./scripts/run dev"]
    B -->|Run tests| D["./scripts/run test"]
    B -->|Check health| E["./scripts/run health"]
    B -->|View metrics| F["./scripts/run qa-dashboard"]

    C --> G[Backend + Frontend running]
    D --> H[JUnit + Vitest + PITest + Fuzzing]
    E --> I[Service status table]
    F --> J[QA Dashboard in browser]
```

### Environment Configuration

The CLI automatically configures environment variables based on the command:

#### `./scripts/run dev` Environment
| Variable | Value | Purpose |
|----------|-------|---------|
| `APP_AUTH_COOKIE_SECURE` | `false` | HTTP works on localhost |
| `COOKIE_SECURE` | `false` | HTTP works on localhost |
| `SPRING_PROFILES_ACTIVE` | `default`/`dev` | Development settings |
| `CSP_RELAXED` | `true` | Vite HMR needs inline scripts |

#### `./scripts/run prod-local` Environment
| Variable | Value | Purpose |
|----------|-------|---------|
| `APP_AUTH_COOKIE_SECURE` | `true` | Simulates production |
| `COOKIE_SECURE` | `true` | Simulates production |
| `SPRING_PROFILES_ACTIVE` | `prod` | Production settings |
| `JWT_SECRET` | **REQUIRED** | Aborts if missing or dev default |

#### HTTPS Development (Optional)

For testing secure cookie behavior or API calls over TLS locally:

```bash
# 1. Generate self-signed certificate (one-time setup)
./scripts/run setup-ssl

# 2. Start with HTTPS enabled
SSL_ENABLED=true ./scripts/run dev
# → App runs at https://localhost:8080

# 3. Test with curl (use -k to skip certificate verification)
curl -k https://localhost:8080/actuator/health
```

| Variable | Value | Purpose |
|----------|-------|---------|
| `SSL_ENABLED` | `true` | Enable HTTPS on port 8080 |

**Note**: The self-signed certificate triggers browser warnings. For local API testing, use `curl -k` or configure your browser to trust `certs/local-cert.crt`.

### Guard Rails

The CLI includes safety features:

- **`./scripts/run db stop`** prompts: "Stop Postgres container? Data will persist. [y/N]"
- **`./scripts/run db reset`** prompts: "This will DELETE ALL DATA. Are you sure? [y/N]"
- **`./scripts/run prod-local`** aborts if `JWT_SECRET` is not set or is the dev default
- **`./scripts/run ci-local`** warns if `NVD_API_KEY` is not set (OWASP scans slower)

### Testing the CLI

```bash
# Verify CLI is working
./scripts/run --help

# Check service health
./scripts/run health

# Run quick tests
./scripts/run test --fast

# Full CI pipeline locally
./scripts/run ci-local
```

### CLI Files

| File | Purpose |
|------|---------|
| [`./scripts/run`](../../scripts/run) | Shell shim (entry point) |
| [`scripts/cs_cli.py`](../../scripts/cs_cli.py) | Main CLI implementation (typer-based) |
| [`scripts/runtime_env.py`](../../scripts/runtime_env.py) | Environment configuration helpers |
| [`scripts/requirements.txt`](../../scripts/requirements.txt) | Python dependencies |
