package contactapp.support;

import java.net.URI;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.Map;
import java.util.UUID;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;

/**
 * Connects PostgreSQL-backed tests to an explicitly supplied disposable service.
 *
 * <p>CI or the local caller owns the database service and its cleanup. The supplied
 * login must have {@code CREATEDB}. This class
 * never starts containers, silently selects H2, or drops a supplied database.
 * Required connection settings are {@code TEST_POSTGRES_URL},
 * {@code TEST_POSTGRES_USER}, and {@code TEST_POSTGRES_PASSWORD}.
 *
 * <p>One generated database is shared by all contexts in this JVM. Other Surefire,
 * Failsafe, and PIT JVMs receive different databases. Database-level isolation also
 * preserves historic migrations that inspect database-wide constraint names or
 * install extensions, while allowing Spring's application-context caching.
 */
public abstract class PostgresTestSupport {

    private static final IsolatedDatabase DATABASE = new IsolatedDatabase(DriverManager::getConnection);
    private static final String JDBC_PREFIX = "jdbc:";
    private static final String POSTGRES_PREFIX = "jdbc:postgresql://";

    @DynamicPropertySource
    static void postgresqlProperties(final DynamicPropertyRegistry registry) {
        DATABASE.registerProperties(registry, System.getenv());
    }

    @FunctionalInterface
    interface ConnectionFactory {
        Connection connect(String url, String username, String password) throws SQLException;
    }

    /** Creates once, then binds all contexts to the same database; never drops a database. */
    static final class IsolatedDatabase {
        private final String databaseName = "test_" + UUID.randomUUID().toString().replace("-", "");
        private final ConnectionFactory connections;
        private String jdbcUrl;
        private String username;
        private String password;

        IsolatedDatabase(final ConnectionFactory connections) {
            this.connections = connections;
        }

        synchronized void registerProperties(final DynamicPropertyRegistry registry,
                                             final Map<String, String> environment) {
            if (jdbcUrl == null) {
                final String controlUrl = postgresUrl(required(environment, "TEST_POSTGRES_URL"));
                final String login = required(environment, "TEST_POSTGRES_USER");
                final String secret = required(environment, "TEST_POSTGRES_PASSWORD");
                try (Connection connection = connections.connect(controlUrl, login, secret);
                     Statement statement = connection.createStatement()) {
                    // Only the internally generated identifier is interpolated; no caller SQL is accepted.
                    statement.executeUpdate("CREATE DATABASE \"" + databaseName + "\" TEMPLATE template0");
                } catch (SQLException exception) {
                    throw new IllegalStateException("Cannot create an isolated PostgreSQL test database. "
                            + "TEST_POSTGRES_USER must have CREATEDB on the disposable test service.", exception);
                }
                username = login;
                password = secret;
                jdbcUrl = controlUrl.substring(0, controlUrl.lastIndexOf('/') + 1) + databaseName;
            }

            registry.add("spring.datasource.url", () -> jdbcUrl);
            registry.add("spring.datasource.username", () -> username);
            registry.add("spring.datasource.password", () -> password);
            registry.add("spring.datasource.driver-class-name", () -> "org.postgresql.Driver");
            registry.add("spring.flyway.schemas", () -> "public");
            registry.add("spring.flyway.default-schema", () -> "public");
            registry.add("spring.jpa.properties.hibernate.default_schema", () -> "public");
        }
    }

    private static String required(final Map<String, String> environment, final String name) {
        final String value = environment.get(name);
        if (value == null || value.isBlank()) {
            throw new IllegalStateException(name + " is required for PostgreSQL-backed tests. "
                    + "Start a disposable PostgreSQL service and supply its test connection settings.");
        }
        return value;
    }

    private static String postgresUrl(final String value) {
        if (!value.startsWith(POSTGRES_PREFIX)) {
            throw new IllegalStateException("TEST_POSTGRES_URL must use jdbc:postgresql:// with an explicit database.");
        }
        final URI uri;
        try {
            uri = URI.create(value.substring(JDBC_PREFIX.length()));
        } catch (IllegalArgumentException exception) {
            throw new IllegalStateException("TEST_POSTGRES_URL is not a valid PostgreSQL JDBC URL.");
        }
        if (uri.getHost() == null || uri.getPath() == null || !uri.getPath().matches("/[^/]+")
                || uri.getUserInfo() != null || uri.getRawQuery() != null || uri.getRawFragment() != null) {
            throw new IllegalStateException("TEST_POSTGRES_URL must name a host and database without embedded "
                    + "credentials, query parameters, or fragments; the test harness owns database isolation.");
        }
        return value;
    }
}
