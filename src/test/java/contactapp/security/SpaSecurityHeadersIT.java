package contactapp.security;

import contactapp.support.PostgresTestSupport;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.Base64;
import java.util.regex.Pattern;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.ActiveProfiles;

import static org.assertj.core.api.Assertions.assertThat;

/** Verifies real servlet forwards with request logging enabled, as in the DAST profile. */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
        properties = {"logging.request.enabled=true", "csp.relaxed=false"})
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
        assertDocumentNonce(response);
    }

    @Test
    void conditionalDocumentRequestsStillReceiveFreshNonceAndBody() throws Exception {
        final HttpResponse<String> first = send("/index.html", "GET");
        final HttpRequest conditional = HttpRequest.newBuilder()
                .uri(URI.create("http://127.0.0.1:" + port + "/index.html"))
                .timeout(Duration.ofSeconds(10))
                .header("If-None-Match", "\"old-document\"")
                .header("If-Modified-Since", "Wed, 31 Dec 2036 23:59:59 GMT")
                .GET().build();
        final HttpResponse<String> next = HttpClient.newHttpClient()
                .send(conditional, HttpResponse.BodyHandlers.ofString());

        assertThat(next.statusCode()).isEqualTo(200);
        assertThat(assertDocumentNonce(next)).isNotEqualTo(assertDocumentNonce(first));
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

    private String assertDocumentNonce(final HttpResponse<String> response) {
        final var nonce = Pattern.compile("<meta property=\"csp-nonce\" nonce=\"([A-Za-z0-9+/=]+)\">")
                .matcher(response.body());
        assertThat(nonce.find()).as("document carries the style nonce for trusted components").isTrue();
        final String value = nonce.group(1);
        assertThat(Base64.getDecoder().decode(value)).hasSize(32);
        assertThat(nonce.find()).as("exactly one nonce metadata element").isFalse();
        assertThat(response.headers().allValues("content-security-policy")).hasSize(1);
        assertThat(response.headers().firstValue("content-security-policy").orElse(""))
                .contains("'nonce-" + value + "'", SecurityConfig.SONNER_STYLE_HASH,
                        SecurityConfig.SONNER_BOOTSTRAP_STYLE_HASH)
                .doesNotContain("'unsafe-inline'", "'unsafe-eval'");
        assertThat(response.body()).doesNotContain("http-equiv=\"Content-Security-Policy\"");
        assertThat(response.headers().firstValue("cache-control").orElse("")).contains("no-store");
        assertThat(response.headers().firstValue("etag")).isEmpty();
        assertThat(response.headers().firstValue("last-modified")).isEmpty();
        return value;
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
