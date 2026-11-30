# PostgreSQL test service

The full test suite requires a disposable PostgreSQL database. Provision it explicitly before Maven starts and provide:

| Variable | Value |
| --- | --- |
| `TEST_POSTGRES_URL` | Plain `jdbc:postgresql://host:port/database` URL; no query parameters, embedded credentials, or fragment |
| `TEST_POSTGRES_USER` | Login with CREATEDB privileges in the disposable cluster |
| `TEST_POSTGRES_PASSWORD` | Password for that login |

`PostgresTestSupport` treats the supplied URL as a dedicated control database, then lazily creates one distinct generated database per JVM. The datasource and migrations use that generated database. Database isolation is required because historical migrations query database-wide constraint metadata. The login needs CREATEDB privileges and must be able to run migrations, including the `pgcrypto` extension. Generated databases remain inside the disposable cluster until the service owner tears it down; Java does not issue DROP DATABASE. The tests do not start containers, select production connections, or fall back to H2 when these variables are missing. The separately selected portable H2 profile remains available.

## Local full-suite run with Docker

Run the following in Bash from the repository root with Docker available. It creates a **new dedicated test container**, binds it only to loopback on a randomly assigned port, keeps it alive through the build and mutation tests, and removes that same container when the subshell exits. No persistent volume is mounted.

```bash
(
  set -eu
  postgres_test_container="contact-suite-tests-$$"
  docker run --detach --rm --name "$postgres_test_container" \
    --publish 127.0.0.1::5432 \
    --env POSTGRES_DB=contactapp_test \
    --env POSTGRES_USER=contactapp_test \
    --env POSTGRES_PASSWORD=ci-test-only-postgres \
    --health-cmd 'pg_isready -U contactapp_test -d contactapp_test' \
    --health-interval 1s --health-timeout 5s --health-retries 30 \
    postgres:16
  trap 'docker rm --force "$postgres_test_container" >/dev/null' EXIT

  postgres_test_ready=false
  for attempt in {1..30}; do
    if [ "$(docker inspect --format '{{.State.Health.Status}}' "$postgres_test_container")" = healthy ]; then
      postgres_test_ready=true
      break
    fi
    sleep 1
  done
  if [ "$postgres_test_ready" != true ]; then
    docker logs "$postgres_test_container"
    exit 1
  fi

  postgres_test_port="$(docker port "$postgres_test_container" 5432/tcp)"
  postgres_test_port="${postgres_test_port##*:}"
  export TEST_POSTGRES_URL="jdbc:postgresql://127.0.0.1:$postgres_test_port/contactapp_test"
  export TEST_POSTGRES_USER=contactapp_test
  export TEST_POSTGRES_PASSWORD=ci-test-only-postgres

  # Compile and run the complete test suite and static/coverage gates.
  mvn -B -ntp -DskipITs=false -Ddependency.check.skip=true -Dpit.skip=true clean verify
  # Keep the same database service available for PIT's child JVMs.
  mvn -B -ntp -Dpit.skip=false org.pitest:pitest-maven:mutationCoverage
)
```

The password above is deliberately a disposable local/CI value. Use it only for this isolated test container. The image's `POSTGRES_USER` owns the temporary cluster so the harness can create its per-JVM databases and migrations can create their required schema and extension; it is not an application deployment account.

These commands prove the test/static/coverage/mutation portion. They do not claim dependency security validation. To run the Maven advisory gate, set `NVD_API_KEY` in the environment and run:

```bash
mvn -B -ntp -Ddependency.check.skip=false org.owasp:dependency-check-maven:aggregate
```

## CI ownership and compatibility

The [Java CI workflow](../../.github/workflows/java-ci.yml) starts a PostgreSQL 16 service only for the Ubuntu JDK 17/21 jobs. GitHub waits for its health check and provides the random published port through `job.services.postgres.ports['5432']`. A Linux-only setup step exports the three connection variables for all subsequent Maven processes, including the separately scheduled PIT check. GitHub removes the service when the job ends, including failed jobs.

Windows deliberately has no PostgreSQL service. It runs the existing portable profile with `-DskipITs=true -DskipTestcontainersTests=true`; those historical selector names remain compatible even though the Java Testcontainers library has been removed. Its summary names the excluded database suites. This does not weaken the full Ubuntu suite or either coverage threshold.

References: [GitHub PostgreSQL service containers](https://docs.github.com/en/actions/tutorials/use-containerized-services/create-postgresql-service-containers), [conditional service images](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idservicesservice_idimage), and [Docker loopback port binding](https://docs.docker.com/engine/network/port-publishing/).
