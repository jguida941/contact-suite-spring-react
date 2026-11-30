package contactapp.config;

import contactapp.security.CspNonce;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import org.springframework.core.io.ClassPathResource;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.stereotype.Controller;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.ResponseBody;
import org.springframework.web.server.ResponseStatusException;

/** Serves the bundled SPA document with a fresh style nonce; assets retain normal static-resource handling. */
@Controller
public class SpaDocumentController {

    /**
     * Handles direct entry and the existing SPA controller's internal forwards.
     *
     * @param request the original or forwarded servlet request
     * @return a complete, non-cacheable document with its own CSP nonce
     * @throws IOException when the packaged document cannot be read
     */
    @GetMapping(value = {"/", "/index.html"}, produces = MediaType.TEXT_HTML_VALUE)
    @ResponseBody
    public ResponseEntity<String> index(final HttpServletRequest request) throws IOException {
        final ClassPathResource index = new ClassPathResource("static/index.html");
        if (!index.exists()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "SPA document is not installed");
        }
        final String template = index.getContentAsString(StandardCharsets.UTF_8);
        final String headEnd = "</head>";
        if (template.indexOf(headEnd) < 0 || template.indexOf(headEnd) != template.lastIndexOf(headEnd)) {
            throw new IllegalStateException("The packaged SPA document must contain one head element");
        }
        final String metadata = "<meta property=\"csp-nonce\" nonce=\"" + CspNonce.getOrCreate(request) + "\">";
        final String document = template.replace(headEnd, metadata + headEnd);
        // A cached body or 304 response could pair an old nonce with a newly generated policy.
        return ResponseEntity.ok()
                .cacheControl(CacheControl.noStore())
                .contentType(new MediaType(MediaType.TEXT_HTML, StandardCharsets.UTF_8))
                .body(document);
    }
}
