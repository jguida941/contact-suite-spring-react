package contactapp.api;

import contactapp.support.PostgresTestSupport;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.ActiveProfiles;

import static org.assertj.core.api.Assertions.assertThat;

/** Exercises content-type rejection through the real servlet container, before controller dispatch. */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@ActiveProfiles("integration")
class ApiContentTypeIT extends PostgresTestSupport {

    @Value("${local.server.port}")
    private int port;

    @ParameterizedTest
    @ValueSource(strings = {"login", "register", "api-token"})
    void malformedMultipartIsRejectedAsUnsupportedMedia(final String endpoint) throws Exception {
        HttpResponse<String> response = post(endpoint, "multipart/form-data");

        assertThat(response.statusCode())
                .as("JSON-only endpoints must reject multipart input without a server error")
                .isEqualTo(415);
        assertThat(response.headers().firstValue("content-type").orElse(""))
                .startsWith("application/json");
        assertThat(response.body()).contains("\"message\"").doesNotContain("Exception", "stackTrace");
    }

    @ParameterizedTest
    @ValueSource(strings = {"login", "register", "api-token"})
    void jsonStillReachesRequestValidation(final String endpoint) throws Exception {
        HttpResponse<String> response = post(endpoint, "application/json");

        assertThat(response.statusCode()).as("JSON requests still reach the existing validation").isEqualTo(400);
        assertThat(response.headers().firstValue("content-type").orElse(""))
                .startsWith("application/json");
        assertThat(response.body()).contains("\"message\"");
    }

    private HttpResponse<String> post(final String endpoint, final String contentType) throws Exception {
        HttpRequest request = HttpRequest.newBuilder()
                .uri(URI.create("http://127.0.0.1:" + port + "/api/auth/" + endpoint))
                .timeout(Duration.ofSeconds(10))
                .header("Content-Type", contentType)
                .header("Accept", "application/json")
                .POST(HttpRequest.BodyPublishers.ofString("{}"))
                .build();
        return HttpClient.newHttpClient().send(request, HttpResponse.BodyHandlers.ofString());
    }
}
