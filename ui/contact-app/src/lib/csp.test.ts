import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { afterEach, describe, expect, it, vi } from 'vitest';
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

  it('allows the empty bootstrap and complete CSS actually inserted by Sonner', async () => {
    const insertions: { element: HTMLStyleElement; initialText: string }[] = [];
    const append = document.head.appendChild.bind(document.head);
    const observer = vi.spyOn(document.head, 'appendChild').mockImplementation(<T extends Node>(node: T): T => {
      if (node instanceof HTMLStyleElement) {
        insertions.push({ element: node, initialText: node.textContent ?? '' });
      }
      return append(node);
    });

    try {
      await import('sonner');
      expect(insertions).toHaveLength(1);
      expect(insertions[0].initialText).toBe('');
      expect(insertions[0].element.textContent).not.toBe('');

      const frontendRoot = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
      const securityConfig = readFileSync(
        resolve(frontendRoot, '../../src/main/java/contactapp/security/SecurityConfig.java'), 'utf8',
      );
      const states = [
        ['SONNER_BOOTSTRAP_STYLE_HASH', insertions[0].initialText],
        ['SONNER_STYLE_HASH', insertions[0].element.textContent ?? ''],
      ];
      for (const [constant, css] of states) {
        const hash = 'sha256-' + createHash('sha256').update(css, 'utf8').digest('base64');
        expect(securityConfig).toContain(`${constant} = "${hash}"`);
      }
    } finally {
      observer.mockRestore();
      insertions.forEach(({ element }) => element.remove());
    }
  });
});
