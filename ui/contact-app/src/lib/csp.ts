import { setNonce } from 'get-nonce';

/** Read the nonce property, which browsers hide from ordinary attribute selectors. */
export function getCspNonce(): string | undefined {
  return document.querySelector<HTMLMetaElement>('meta[property="csp-nonce"]')?.nonce || undefined;
}

/** Configure Radix's shared scroll-lock stylesheet before mounting React. */
export function configureStyleNonce(): void {
  const nonce = getCspNonce();
  if (nonce) setNonce(nonce);
}
