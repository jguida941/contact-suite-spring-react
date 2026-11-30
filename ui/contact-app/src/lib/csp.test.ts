import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { afterEach, describe, expect, it } from 'vitest';
import { getNonce, setNonce } from 'get-nonce';
import { configureStyleNonce, getCspNonce } from './csp';

afterEach(() => {
  document.querySelector('meta[property="csp-nonce"]')?.remove();
  setNonce('');
});

describe('CSP style ownership', () => {
  it('passes the document nonce to Radix scroll-lock styles before rendering', () => {
    const metadata = document.createElement('meta');
    metadata.setAttribute('property', 'csp-nonce');
    metadata.nonce = 'request-specific-test-nonce';
    document.head.appendChild(metadata);

    configureStyleNonce();

    expect(getCspNonce()).toBe(metadata.nonce);
    expect(getNonce()).toBe(metadata.nonce);
  });

  it('does not invent a nonce for a standalone Vite document', () => {
    configureStyleNonce();
    expect(getCspNonce()).toBeUndefined();
    expect(getNonce()).toBeUndefined();
  });

  it('allows only the exact static CSS shipped by the locked Sonner package', () => {
    const require = createRequire(import.meta.url);
    const entry = require.resolve('sonner');
    const vendorRoot = resolve(dirname(entry), '..');
    const vendor = JSON.parse(readFileSync(join(vendorRoot, 'package.json'), 'utf8'));
    const frontendRoot = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
    const lock = JSON.parse(readFileSync(join(frontendRoot, 'package-lock.json'), 'utf8'));
    expect(vendor.version).toBe(lock.packages['node_modules/sonner'].version);

    // Vite consumes the import export, which can differ from the CommonJS require export.
    const script = readFileSync(join(vendorRoot, vendor.exports['.'].import.default), 'utf8');
    const injections = [...script.matchAll(/__insertCSS\(("(?:[^"\\]|\\.)*")\)/gu)];
    expect(injections, 'review the vendor style contract if the injection format changes').toHaveLength(1);
    const css = JSON.parse(injections[0][1]);
    const hash = 'sha256-' + createHash('sha256').update(css, 'utf8').digest('base64');
    const securityConfig = readFileSync(
      resolve(frontendRoot, '../../src/main/java/contactapp/security/SecurityConfig.java'), 'utf8',
    );
    expect(securityConfig).toContain(`SONNER_STYLE_HASH = "${hash}"`);
  });
});
