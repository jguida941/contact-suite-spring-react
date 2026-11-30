package contactapp;

import contactapp.api.AuthController;
import contactapp.api.GlobalExceptionHandler;
import contactapp.api.dto.RegisterRequest;
import jakarta.servlet.http.HttpServletResponse;
import jakarta.validation.ConstraintViolation;
import jakarta.validation.ConstraintViolationException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.Set;
import org.junit.jupiter.api.Test;
import org.springframework.core.MethodParameter;
import org.springframework.validation.BeanPropertyBindingResult;
import org.springframework.validation.beanvalidation.LocalValidatorFactoryBean;
import org.springframework.web.bind.MethodArgumentNotValidException;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/** Exercises normal invalid DTOs entirely in process; no HTTP or database access. */
class ValidationResponseOrderTest {

    @Test
    void equivalentOrdinaryValidationFailuresProduceOneStablePublicMessage() throws Exception {
        final GlobalExceptionHandler handler = new GlobalExceptionHandler();
        final MethodParameter parameter = new MethodParameter(AuthController.class.getMethod(
                "register", RegisterRequest.class, HttpServletResponse.class), 0);
        final Set<String> bodyMessages = new LinkedHashSet<>();
        final Set<String> parameterMessages = new LinkedHashSet<>();

        try (LocalValidatorFactoryBean validator = new LocalValidatorFactoryBean()) {
            validator.afterPropertiesSet();
            for (String username : new String[] {"alice", "bob", "carol", "david", "ellen", "frank"}) {
                final RegisterRequest request = new RegisterRequest(username, "not-an-email", "short");
                final BeanPropertyBindingResult errors = new BeanPropertyBindingResult(request, "request");
                validator.validate(request, errors);
                assertThat(errors.getFieldErrors()).extracting(error -> error.getField())
                        .containsExactlyInAnyOrder("email", "password", "password");
                final var body = handler.handleValidation(new MethodArgumentNotValidException(parameter, errors));
                assertThat(body.getBody()).isNotNull();
                bodyMessages.add(body.getBody().message());

                final BeanPropertyBindingResult reversedErrors = new BeanPropertyBindingResult(request, "request");
                final var fieldErrors = new ArrayList<>(errors.getFieldErrors());
                Collections.reverse(fieldErrors);
                fieldErrors.forEach(reversedErrors::addError);
                assertThat(handler.handleValidation(
                        new MethodArgumentNotValidException(parameter, reversedErrors)).getBody())
                        .as("field error provider order must not change the message").isEqualTo(body.getBody());

                final ConstraintViolationException original =
                        new ConstraintViolationException(validator.validate(request));
                final var parameters = handler.handleConstraintViolation(original);
                assertThat(parameters.getBody()).isNotNull();
                parameterMessages.add(parameters.getBody().message());

                final var violations = new ArrayList<ConstraintViolation<?>>(original.getConstraintViolations());
                Collections.reverse(violations);
                final ConstraintViolationException reversed = mock(ConstraintViolationException.class);
                when(reversed.getConstraintViolations()).thenReturn(new LinkedHashSet<>(violations));
                assertThat(handler.handleConstraintViolation(reversed).getBody())
                        .as("constraint provider order must not change the message").isEqualTo(parameters.getBody());
            }
        }

        assertThat(bodyMessages).as("the same field/constraint failures have one public response").hasSize(1);
        assertThat(parameterMessages).as("constraint-set iteration does not choose the public response").hasSize(1);
        assertThat(bodyMessages).isEqualTo(parameterMessages);
    }
}
