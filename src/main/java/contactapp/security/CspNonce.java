package contactapp.security;

import jakarta.servlet.http.HttpServletRequest;
import java.security.SecureRandom;
import java.util.Base64;

/** Shares one unpredictable CSP nonce between a document and its response header, including servlet forwards. */
public final class CspNonce {

    private static final String ATTRIBUTE = CspNonce.class.getName() + ".value";
    private static final SecureRandom RANDOM = new SecureRandom();
    private static final int NONCE_BYTES = 32;

    private CspNonce() {
    }

    /**
     * Returns this request's nonce, generating 256 random bits when first needed.
     *
     * @param request the current servlet request
     * @return a Base64 nonce shared by this request's dispatches
     */
    public static String getOrCreate(final HttpServletRequest request) {
        final Object existing = request.getAttribute(ATTRIBUTE);
        if (existing instanceof String nonce) {
            return nonce;
        }
        final byte[] bytes = new byte[NONCE_BYTES];
        RANDOM.nextBytes(bytes);
        final String nonce = Base64.getEncoder().encodeToString(bytes);
        request.setAttribute(ATTRIBUTE, nonce);
        return nonce;
    }
}
