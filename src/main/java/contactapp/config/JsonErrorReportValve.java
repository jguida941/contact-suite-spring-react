package contactapp.config;

import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicBoolean;
import org.apache.catalina.connector.Request;
import org.apache.catalina.connector.Response;
import org.apache.catalina.valves.ErrorReportValve;
import org.apache.coyote.ActionCode;

/**
 * Custom Tomcat valve that renders unhandled container errors as JSON.
 *
 * <p>This valve intercepts errors at the Tomcat container level, including:
 * <ul>
 *   <li>URL decoding failures (malformed percent-encoded sequences)</li>
 *   <li>Invalid URI syntax errors</li>
 *   <li>Any other errors that occur before reaching Spring MVC</li>
 * </ul>
 *
 * <p>Unlike Spring's {@code @RestControllerAdvice} or {@code ErrorController},
 * this valve operates at the servlet container level and can intercept errors
 * that never reach the Spring application context.
 *
 * <p>Uses explicit Content-Length to avoid chunked transfer encoding issues
 * with malformed URLs containing control characters.
 *
 * @see TomcatConfig for registration of this valve
 */
public class JsonErrorReportValve extends ErrorReportValve {

    /** Minimum HTTP status code considered an error. */
    private static final int ERROR_STATUS_THRESHOLD = HttpServletResponse.SC_BAD_REQUEST;

    @Override
    protected void report(final Request request, final Response response,
                          final Throwable throwable) {

        final int statusCode = response.getStatus();

        // Preserve Tomcat's error ownership rules: application bodies and reported
        // errors must not be reset, even while their output is still buffered.
        if (statusCode < ERROR_STATUS_THRESHOLD || response.isCommitted()
                || response.getContentWritten() > 0 || !response.setErrorReported()) {
            return;
        }

        // Match ErrorReportValve's I/O guard before touching a failed connection.
        final AtomicBoolean ioAllowed = new AtomicBoolean(false);
        response.getCoyoteResponse().action(ActionCode.IS_IO_ALLOWED, ioAllowed);
        if (!ioAllowed.get()) {
            return;
        }

        // Build JSON error response
        final String message = getErrorMessage(statusCode);
        final String jsonResponse = "{\"message\":\"" + message + "\"}";
        final byte[] bytes = jsonResponse.getBytes(StandardCharsets.UTF_8);

        try {
            // Reset buffer if possible
            try {
                response.resetBuffer();
            } catch (IllegalStateException e) {
                // Response already committed, can't reset - just return
                return;
            }

            // Set headers - Content-Length avoids chunked encoding issues
            response.setContentType("application/json");
            response.setCharacterEncoding("UTF-8");
            response.setContentLength(bytes.length);

            // Write directly to output stream
            final OutputStream out = response.getOutputStream();
            out.write(bytes);
            out.flush();
        } catch (IOException e) {
            // Can't write response, nothing we can do
        }
    }

    /**
     * Returns a user-friendly error message for the given HTTP status code.
     *
     * @param statusCode the HTTP status code
     * @return a generic error message
     */
    @SuppressWarnings("checkstyle:MagicNumber") // HTTP status codes are standard, not magic
    private String getErrorMessage(final int statusCode) {
        return switch (statusCode) {
            case HttpServletResponse.SC_BAD_REQUEST -> "Bad request";
            case HttpServletResponse.SC_UNAUTHORIZED -> "Unauthorized";
            case HttpServletResponse.SC_FORBIDDEN -> "Forbidden";
            case HttpServletResponse.SC_NOT_FOUND -> "Resource not found";
            case HttpServletResponse.SC_METHOD_NOT_ALLOWED -> "Method not allowed";
            case HttpServletResponse.SC_UNSUPPORTED_MEDIA_TYPE -> "Unsupported media type";
            case HttpServletResponse.SC_INTERNAL_SERVER_ERROR -> "Internal server error";
            default -> "Error";
        };
    }
}
