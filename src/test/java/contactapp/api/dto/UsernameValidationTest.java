package contactapp.api.dto;

import jakarta.validation.Validation;
import jakarta.validation.Validator;
import jakarta.validation.ValidatorFactory;
import java.util.stream.Stream;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;
import org.junit.jupiter.params.provider.ValueSource;

import static org.assertj.core.api.Assertions.assertThat;

/** Checks the storage-compatible username boundary without HTTP, authentication, or database access. */
class UsernameValidationTest {

    private static final ValidatorFactory FACTORY = Validation.buildDefaultValidatorFactory();
    private static final Validator VALIDATOR = FACTORY.getValidator();

    @AfterAll
    static void closeValidatorFactory() {
        FACTORY.close();
    }

    @ParameterizedTest(name = "NUL is rejected by request type {index}")
    @MethodSource("requestsWithNulUsername")
    void rejectsNulBeforePersistence(final Object request) {
        final var violations = VALIDATOR.validate(request);

        assertThat(violations).hasSize(1).allSatisfy(violation -> {
            assertThat(violation.getPropertyPath().toString()).isEqualTo("username");
            assertThat(violation.getMessage()).contains("null characters");
        });
    }

    static Stream<Object> requestsWithNulUsername() {
        return Stream.of(
                new RegisterRequest("invalid\0name", "validation@example.test", "ValidPassword123"),
                new LoginRequest("invalid\0name", "ValidPassword123"));
    }

    @ParameterizedTest
    @ValueSource(strings = {"ordinary-name", "O'Connor", "Zoë", "李明"})
    void preservesOrdinaryApostrophesAndUnicode(final String username) {
        assertThat(VALIDATOR.validate(
                new RegisterRequest(username, "validation@example.test", "ValidPassword123"))).isEmpty();
        assertThat(VALIDATOR.validate(new LoginRequest(username, "ValidPassword123"))).isEmpty();
    }

    @ParameterizedTest
    @ValueSource(classes = {RegisterRequest.class, LoginRequest.class})
    void advertisedPatternRejectsNulWithSubstringMatching(final Class<?> requestType) throws Exception {
        final var constraint = requestType.getDeclaredField("username")
                .getAnnotation(jakarta.validation.constraints.Pattern.class);
        assertThat(constraint).isNotNull();
        final var pattern = java.util.regex.Pattern.compile(constraint.regexp());

        // OpenAPI publishes the raw regex; JSON Schema searches rather than requiring a whole-string match.
        assertThat(pattern.matcher("invalid\0name").find()).isFalse();
        assertThat(pattern.matcher("O'Connor").find()).isTrue();
        assertThat(pattern.matcher("Zoë").find()).isTrue();
    }
}
