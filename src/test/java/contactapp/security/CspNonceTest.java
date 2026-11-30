package contactapp.security;

import jakarta.servlet.http.HttpServletRequestWrapper;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Base64;
import java.util.regex.Pattern;
import org.junit.jupiter.api.Test;
import org.springframework.core.io.Resource;
import org.springframework.core.io.support.PathMatchingResourcePatternResolver;
import org.springframework.mock.web.MockHttpServletRequest;

import static org.assertj.core.api.Assertions.assertThat;

class CspNonceTest {

    @Test
    void nonceSurvivesRequestWrappersAndContains256RandomBits() {
        final MockHttpServletRequest original = new MockHttpServletRequest();
        final String nonce = CspNonce.getOrCreate(original);

        assertThat(Base64.getDecoder().decode(nonce)).hasSize(32);
        assertThat(CspNonce.getOrCreate(new HttpServletRequestWrapper(original))).isEqualTo(nonce);
        assertThat(CspNonce.getOrCreate(original)).isEqualTo(nonce);
    }

    @Test
    void independentResponsesDoNotReuseNonce() {
        assertThat(CspNonce.getOrCreate(new MockHttpServletRequest()))
                .isNotEqualTo(CspNonce.getOrCreate(new MockHttpServletRequest()));
    }

    @Test
    void swaggerStyleHashMatchesTheActualResolvedWebjar() throws Exception {
        final Resource[] resources = new PathMatchingResourcePatternResolver().getResources(
                "classpath*:META-INF/resources/webjars/swagger-ui/*/swagger-ui-standalone-preset.js");
        assertThat(resources).as("exactly one resolved Swagger UI asset").hasSize(1);
        final String script = resources[0].getContentAsString(StandardCharsets.UTF_8);
        final var styles = Pattern.compile("createElement\\(\"style\",null,\"([^\"]+)\"\\)").matcher(script);
        assertThat(styles.find()).as("the pinned Swagger logo contains one static style element").isTrue();
        final String css = styles.group(1);
        assertThat(css).doesNotContain("\\");
        final String hash = "sha256-" + Base64.getEncoder().encodeToString(
                MessageDigest.getInstance("SHA-256").digest(css.getBytes(StandardCharsets.UTF_8)));
        assertThat(hash).isEqualTo(SecurityConfig.SWAGGER_LOGO_STYLE_HASH);
        assertThat(styles.find()).as("review any additional injected vendor styles").isFalse();
    }
}
