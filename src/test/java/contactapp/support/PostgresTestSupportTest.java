package contactapp.support;

import java.sql.Connection;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.HashMap;
import java.util.Map;
import java.util.function.Supplier;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.NullAndEmptySource;
import org.junit.jupiter.params.provider.ValueSource;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.verifyNoMoreInteractions;
import static org.mockito.Mockito.when;

/** Tests configuration failure and isolation without requiring a running database. */
class PostgresTestSupportTest {

    @Test
    void missingConnectionSettingsFailBeforeAnyConnectionOrPropertiesAreRegistered() throws SQLException {
        for (final String missing : validEnvironment().keySet()) {
            final Map<String, String> environment = new HashMap<>(validEnvironment());
            environment.remove(missing);
            final Map<String, Supplier<Object>> properties = new HashMap<>();
            final DatabaseFixture fixture = database();

            assertThatThrownBy(() -> fixture.database().registerProperties(properties::put, environment))
                    .isInstanceOf(IllegalStateException.class)
                    .hasMessageContaining(missing);
            assertThat(properties).isEmpty();
            verifyNoInteractions(fixture.connections());
        }
    }

    @ParameterizedTest
    @NullAndEmptySource
    @ValueSource(strings = {" ", "\t"})
    void blankPasswordCannotFallBackToApplicationDefaults(final String password) throws SQLException {
        final Map<String, String> environment = new HashMap<>(validEnvironment());
        environment.put("TEST_POSTGRES_PASSWORD", password);
        final DatabaseFixture fixture = database();

        assertThatThrownBy(() -> readProperties(fixture.database(), environment))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("TEST_POSTGRES_PASSWORD is required");
        verifyNoInteractions(fixture.connections());
    }

    @ParameterizedTest
    @ValueSource(strings = {
        "jdbc:h2:mem:testdb", "jdbc:postgresql:contactapp_test", "jdbc:postgresql://127.0.0.1/",
        "jdbc:postgresql://127.0.0.1", "jdbc:postgresql://127.0.0.1/contactapp_test?currentSchema=public",
        "jdbc:postgresql://user:secret@127.0.0.1/contactapp_test", "jdbc:postgresql://127.0.0.1/test#fragment",
        "jdbc:postgresql://127.0.0.1/test/another_database"
    })
    void rejectsAlternateDatabasesAndCallerControlledSchemas(final String url) throws SQLException {
        final Map<String, String> environment = new HashMap<>(validEnvironment());
        environment.put("TEST_POSTGRES_URL", url);
        final DatabaseFixture fixture = database();

        assertThatThrownBy(() -> readProperties(fixture.database(), environment))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("TEST_POSTGRES_URL");
        verifyNoInteractions(fixture.connections());
    }

    @Test
    void everyContextInThisJvmUsesOneNewDatabaseWithoutMigratingTheControlDatabase() throws SQLException {
        final DatabaseFixture fixture = database();
        final Map<String, Object> first = readProperties(fixture.database(), validEnvironment());
        final Map<String, Object> second = readProperties(fixture.database(), validEnvironment());
        final String url = (String) first.get("spring.datasource.url");
        final String databaseName = url.substring(url.lastIndexOf('/') + 1);

        assertThat(databaseName).matches("test_[a-f0-9]{32}");
        assertThat(second).isEqualTo(first);
        assertThat(url).isEqualTo("jdbc:postgresql://127.0.0.1:5432/" + databaseName);
        assertThat(first.get("spring.flyway.schemas")).isEqualTo("public");
        assertThat(first.get("spring.flyway.default-schema")).isEqualTo("public");
        assertThat(first.get("spring.jpa.properties.hibernate.default_schema")).isEqualTo("public");
        assertThat(first.get("spring.datasource.driver-class-name")).isEqualTo("org.postgresql.Driver");
        assertThat(first.get("spring.datasource.username")).isEqualTo("contactapp_test");
        assertThat(first.get("spring.datasource.password")).isEqualTo("test-only-password");
        assertThat(first).doesNotContainKeys("spring.flyway.clean-disabled", "spring.jpa.hibernate.ddl-auto");
        verify(fixture.connections()).connect("jdbc:postgresql://127.0.0.1:5432/contactapp_test",
                "contactapp_test", "test-only-password");
        verify(fixture.statement()).executeUpdate("CREATE DATABASE \"" + databaseName + "\" TEMPLATE template0");
        verify(fixture.statement()).close();
        verify(fixture.connection()).close();
        verifyNoMoreInteractions(fixture.connections(), fixture.statement());
    }

    @Test
    void independentLifecyclesChooseDifferentDatabases() throws SQLException {
        final Map<String, Object> first = readProperties(database().database(), validEnvironment());
        final Map<String, Object> second = readProperties(database().database(), validEnvironment());

        assertThat(first.get("spring.datasource.url")).isNotEqualTo(second.get("spring.datasource.url"));
    }

    @Test
    void creationFailureRegistersNothingAndNeverFallsBackToTheSuppliedDatabase() throws SQLException {
        final DatabaseFixture fixture = database();
        final SQLException denied = new SQLException("permission denied to create database", "42501");
        when(fixture.statement().executeUpdate(anyString())).thenThrow(denied);
        final Map<String, Supplier<Object>> properties = new HashMap<>();

        assertThatThrownBy(() -> fixture.database().registerProperties(properties::put, validEnvironment()))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("CREATEDB")
                .hasCause(denied);
        assertThat(properties).isEmpty();
        verify(fixture.statement()).close();
        verify(fixture.connection()).close();
    }

    private static Map<String, Object> readProperties(final PostgresTestSupport.IsolatedDatabase database,
                                                     final Map<String, String> environment) {
        final Map<String, Object> properties = new HashMap<>();
        database.registerProperties((name, value) -> properties.put(name, value.get()), environment);
        return properties;
    }

    private static DatabaseFixture database() throws SQLException {
        final PostgresTestSupport.ConnectionFactory connections = mock(PostgresTestSupport.ConnectionFactory.class);
        final Connection connection = mock(Connection.class);
        final Statement statement = mock(Statement.class);
        when(connections.connect(anyString(), anyString(), anyString())).thenReturn(connection);
        when(connection.createStatement()).thenReturn(statement);
        return new DatabaseFixture(new PostgresTestSupport.IsolatedDatabase(connections),
                connections, connection, statement);
    }

    private record DatabaseFixture(PostgresTestSupport.IsolatedDatabase database,
                                   PostgresTestSupport.ConnectionFactory connections,
                                   Connection connection, Statement statement) { }

    private static Map<String, String> validEnvironment() {
        return Map.of("TEST_POSTGRES_URL", "jdbc:postgresql://127.0.0.1:5432/contactapp_test",
                "TEST_POSTGRES_USER", "contactapp_test", "TEST_POSTGRES_PASSWORD", "test-only-password");
    }
}
