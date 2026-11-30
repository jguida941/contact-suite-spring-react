package contactapp.api;

import contactapp.config.RateLimitingFilter;
import contactapp.support.PostgresTestSupport;
import java.io.ByteArrayInputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.Proxy;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.zip.GZIPInputStream;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.ActiveProfiles;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import static org.assertj.core.api.Assertions.assertThat;

/** Verifies that the real container preserves buffered rate-limit errors and completes their HTTP bodies. */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = {
        "rate-limit.login.requests=1",
        "rate-limit.login.duration-seconds=60",
        "server.compression.enabled=true",
        "server.compression.min-response-size=1"
})
@ActiveProfiles("integration")
class RateLimitResponseIT extends PostgresTestSupport {

    @Value("${local.server.port}")
    private int port;

    @Autowired
    private RateLimitingFilter rateLimitingFilter;

    @BeforeEach
    void clearTestBuckets() {
        rateLimitingFilter.clearBuckets();
    }

    @ParameterizedTest
    @ValueSource(strings = {"identity", "gzip"})
    void exhaustedLoginBucketReturnsCompleteStructuredResponse(final String encoding) throws Exception {
        final Response allowed = postLogin(encoding);
        assertThat(allowed.status()).as("the first request reaches JSON validation").isEqualTo(400);

        final Response limited = postLogin(encoding);
        assertThat(limited.status()).isEqualTo(429);
        assertThat(limited.contentType()).startsWith("application/json");
        if ("gzip".equals(encoding)) {
            assertThat(limited.contentEncoding()).as("exercise the compressed error path").isEqualTo("gzip");
        } else {
            assertThat(limited.contentEncoding()).isNull();
        }

        final JsonNode body = JsonMapper.builder().build().readTree(limited.body());
        final long retryAfter = Long.parseLong(limited.retryAfter());
        assertThat(retryAfter).isBetween(1L, 60L);
        assertThat(body.path("retryAfter").asLong()).isEqualTo(retryAfter);
        assertThat(body.path("error").asText())
                .isEqualTo("Rate limit exceeded. Please try again in " + retryAfter + " seconds.");
        assertThat(body.has("message")).as("the container must not replace the filter body").isFalse();
    }

    private Response postLogin(final String encoding) throws Exception {
        final HttpURLConnection connection = (HttpURLConnection) URI
                .create("http://127.0.0.1:" + port + "/api/auth/login").toURL().openConnection(Proxy.NO_PROXY);
        connection.setConnectTimeout(5_000);
        connection.setReadTimeout(5_000);
        connection.setRequestMethod("POST");
        connection.setRequestProperty("Content-Type", "application/json");
        connection.setRequestProperty("Accept", "application/json");
        connection.setRequestProperty("Accept-Encoding", encoding);
        connection.setRequestProperty("Connection", "close");
        connection.setDoOutput(true);
        final byte[] requestBody = "{}".getBytes(StandardCharsets.UTF_8);
        connection.setFixedLengthStreamingMode(requestBody.length);
        try {
            try (OutputStream output = connection.getOutputStream()) {
                output.write(requestBody);
            }
            final int status = connection.getResponseCode();
            final byte[] wireBody;
            try (InputStream input = status >= 400 ? connection.getErrorStream() : connection.getInputStream()) {
                assertThat(input).as("the HTTP response body must be readable").isNotNull();
                wireBody = input.readAllBytes();
            }
            if (connection.getContentLengthLong() >= 0) {
                assertThat((long) wireBody.length).as("receive every byte promised by Content-Length")
                        .isEqualTo(connection.getContentLengthLong());
            }
            final String contentEncoding = connection.getHeaderField("Content-Encoding");
            final byte[] body;
            if ("gzip".equals(contentEncoding)) {
                try (GZIPInputStream compressed = new GZIPInputStream(new ByteArrayInputStream(wireBody))) {
                    body = compressed.readAllBytes();
                }
            } else {
                body = wireBody;
            }
            return new Response(status, connection.getContentType(), contentEncoding,
                    connection.getHeaderField("Retry-After"), body);
        } finally {
            connection.disconnect();
        }
    }

    private record Response(int status, String contentType, String contentEncoding,
                            String retryAfter, byte[] body) { }
}
