package contactapp.security;

import contactapp.support.PostgresTestSupport;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.ActiveProfiles;

import static org.assertj.core.api.Assertions.assertThat;

/** Verifies real servlet forwards with request logging enabled, as in the DAST profile. */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
        properties = "logging.request.enabled=true")
@ActiveProfiles("integration")
class SpaSecurityHeadersIT extends PostgresTestSupport {

    @Value("${local.server.port}")
    private int port;

    @ParameterizedTest
    @ValueSource(strings = {"/", "/index.html", "/login", "/contacts"})
    void spaDocumentRetainsBodyAndSecurityHeaders(final String path) throws Exception {
        final HttpResponse<String> response = send(path, "GET");

        assertThat(response.statusCode()).isEqualTo(200);
        assertThat(response.headers().firstValue("content-type").orElse("")).startsWith("text/html");
        assertSecurityHeaders(response);
        assertThat(response.body()).contains("<div id=\"root\"></div>");
    }

    @Test
    void csrfBootstrapRemainsPublicAndReturnsItsJsonBody() throws Exception {
        final HttpResponse<String> response = send("/api/auth/csrf-token", "GET");

        assertThat(response.statusCode()).isEqualTo(200);
        assertThat(response.headers().firstValue("content-type").orElse("")).startsWith("application/json");
        assertThat(response.body()).contains("\"token\"");
        assertSecurityHeaders(response);
    }

    @Test
    void protectedApiStillRequiresAuthentication() throws Exception {
        final HttpResponse<String> response = send("/api/v1/tasks", "GET");

        assertThat(response.statusCode()).isEqualTo(401);
        assertThat(response.body()).contains("\"error\":\"Unauthorized\"");
        assertSecurityHeaders(response);
    }

    @Test
    void protectedWriteStillRequiresCsrf() throws Exception {
        final HttpResponse<String> response = send("/api/v1/tasks", "POST");

        assertThat(response.statusCode()).isEqualTo(403);
        assertThat(response.body()).contains("\"error\":\"Forbidden\"");
        assertSecurityHeaders(response);
    }

    private void assertSecurityHeaders(final HttpResponse<String> response) {
        assertThat(response.headers().firstValue("permissions-policy").orElse(""))
                .contains("geolocation=()", "camera=()", "microphone=()");
        assertThat(response.headers().firstValue("content-security-policy").orElse(""))
                .contains("default-src 'self'", "frame-ancestors 'none'", "object-src 'none'");
        assertThat(response.headers().firstValue("x-content-type-options").orElse("")).isEqualTo("nosniff");
        assertThat(response.headers().firstValue("x-frame-options").orElse("")).isEqualTo("DENY");
        assertThat(response.headers().firstValue("referrer-policy").orElse(""))
                .isEqualTo("strict-origin-when-cross-origin");
    }

    private HttpResponse<String> send(final String path, final String method) throws Exception {
        final HttpRequest request = HttpRequest.newBuilder()
                .uri(URI.create("http://127.0.0.1:" + port + path))
                .timeout(Duration.ofSeconds(10))
                .header("Accept", "text/html,application/json")
                .method(method, HttpRequest.BodyPublishers.noBody())
                .build();
        return HttpClient.newHttpClient().send(request, HttpResponse.BodyHandlers.ofString());
    }
}
