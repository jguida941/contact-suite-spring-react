import { randomUUID } from 'node:crypto';
import { expect, test, type Page } from '@playwright/test';

interface Violation {
  directive: string;
  blockedURI: string;
  sourceFile: string;
  lineNumber: number;
  columnNumber: number;
  sample: string;
}

async function observeCsp(page: Page): Promise<Violation[]> {
  const violations: Violation[] = [];
  await page.exposeFunction('recordCspViolation', (violation: Violation) => {
    violations.push(violation);
  });
  await page.addInitScript(() => {
    document.addEventListener('securitypolicyviolation', (event) => {
      const observer = window as unknown as {
        recordCspViolation: (value: Violation) => Promise<void>;
      };
      void observer.recordCspViolation({
        directive: event.effectiveDirective,
        blockedURI: event.blockedURI,
        sourceFile: event.sourceFile,
        lineNumber: event.lineNumber,
        columnNumber: event.columnNumber,
        sample: event.sample,
      });
    });
  });
  return violations;
}

async function expectNoViolations(page: Page, violations: Violation[]): Promise<void> {
  await page.evaluate(() => new Promise<void>((resolve) => requestAnimationFrame(() => resolve())));
  expect(violations, 'trusted application styles/scripts must comply with the enforced policy').toEqual([]);
}

test('each direct or forwarded document has a fresh nonce and authentication stays enforced', async ({ request }) => {
  const nonces = new Set<string>();
  for (const path of ['/', '/index.html', '/login', '/contacts', '/index.html']) {
    const response = await request.get(path, {
      headers: { 'If-None-Match': '"old-document"', 'If-Modified-Since': 'Wed, 31 Dec 2036 23:59:59 GMT' },
    });
    expect(response.status()).toBe(200);
    const html = await response.text();
    const nonce = html.match(/<meta property="csp-nonce" nonce="([A-Za-z0-9+/=]+)">/u)?.[1];
    expect(nonce).toBeDefined();
    expect(Buffer.from(nonce!, 'base64')).toHaveLength(32);
    expect(nonces.has(nonce!)).toBe(false);
    nonces.add(nonce!);
    expect(response.headers()['content-security-policy']).toContain(`'nonce-${nonce}'`);
    expect(response.headers()['content-security-policy']).not.toMatch(/unsafe-inline|unsafe-eval/u);
    expect(response.headers()['cache-control']).toContain('no-store');
    expect(response.headers()['etag']).toBeUndefined();
    expect(response.headers()['last-modified']).toBeUndefined();
    expect(html).not.toMatch(/http-equiv=["']Content-Security-Policy["']/iu);
  }
  expect((await request.get('/api/v1/contacts')).status()).toBe(401);
  expect((await request.post('/api/v1/contacts', { data: {} })).status()).toBe(403);
});

test('strict CSP preserves login, menus, dialogs, selects, toast styles and Swagger UI', async ({ page, request }) => {
  const violations = await observeCsp(page);
  const scriptErrors: string[] = [];
  page.on('pageerror', (error) => scriptErrors.push(error.message));
  const username = 'csp_' + randomUUID().replaceAll('-', '').slice(0, 12);
  const password = 'Csp-check-1!' + randomUUID();
  const registration = await request.post('/api/auth/register', {
    data: { username, email: `${username}@example.test`, password },
  });
  expect(registration.status()).toBe(201);

  await page.goto('/login');
  await page.getByLabel('Username', { exact: true }).fill(username);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  const userMenu = page.getByRole('button', { name: /^User menu for /u });
  await expect(userMenu).toBeVisible();
  await userMenu.click();
  await expect(page.getByRole('menuitem', { name: 'Sign out', exact: true })).toBeVisible();
  await page.keyboard.press('Escape');

  await page.getByRole('link', { name: 'Contacts', exact: true }).click();
  await page.getByRole('button', { name: 'Add Contact', exact: true }).click();
  const contactForm = page.getByRole('form', { name: 'Create contact form' });
  await expect(contactForm).toBeVisible();
  await expect(page.locator('body')).toHaveCSS('overflow', 'hidden');
  await contactForm.getByLabel('ID', { exact: true }).fill('csp-001');
  await contactForm.getByLabel('First Name', { exact: true }).fill('Nonce');
  await contactForm.getByLabel('Last Name', { exact: true }).fill('Browser');
  await contactForm.getByLabel('Phone', { exact: true }).fill('1234567890');
  await contactForm.getByLabel('Address', { exact: true }).fill('1 Test Way');
  await contactForm.getByRole('button', { name: 'Create', exact: true }).click();
  await expect(page.locator('[data-sonner-toast]').filter({ hasText: 'Contact created successfully' })).toBeVisible();
  await expect(page.locator('[data-sonner-toaster]')).toHaveCSS('position', 'fixed');

  await page.getByRole('link', { name: 'Tasks', exact: true }).click();
  await page.getByRole('button', { name: 'Add Task', exact: true }).click();
  const taskForm = page.getByRole('form', { name: 'Create task form' });
  await taskForm.getByRole('combobox', { name: 'Status', exact: true }).click();
  await page.getByRole('option', { name: 'In Progress', exact: true }).click();
  await expect(taskForm.getByRole('combobox', { name: 'Status', exact: true })).toHaveText('In Progress');
  await taskForm.getByRole('button', { name: 'Cancel', exact: true }).click();
  await expectNoViolations(page, violations);

  await page.goto('/swagger-ui/index.html');
  await expect(page.locator('.swagger-ui .info .title')).toBeVisible();
  await page.locator('.opblock-summary').first().click();
  await expect(page.locator('.opblock-body').first()).toBeVisible();
  await expectNoViolations(page, violations);
  expect(scriptErrors).toEqual([]);
});

test('untrusted inline style and script content remains blocked', async ({ page }) => {
  const violations = await observeCsp(page);
  await page.goto('/login');
  await expect(page.getByRole('form', { name: 'Sign in form' })).toBeVisible();
  await expectNoViolations(page, violations);

  // Sonner briefly inserts an empty style before filling its allowlisted CSS.
  // Authorizing the empty content must not authorize arbitrary later content.
  await page.evaluate(() => {
    const probe = document.createElement('div');
    probe.id = 'csp-empty-then-filled-probe';
    document.body.appendChild(probe);
    const style = document.createElement('style');
    style.id = 'csp-empty-style-probe';
    document.head.appendChild(style);
  });
  await expectNoViolations(page, violations);
  await page.locator('#csp-empty-style-probe').evaluate((element) => {
    element.textContent = '#csp-empty-then-filled-probe { --csp-after-empty: blocked; }';
  });
  await expect.poll(() => violations).toEqual([
    expect.objectContaining({ directive: 'style-src-elem', blockedURI: 'inline' }),
  ]);
  expect(await page.locator('#csp-empty-then-filled-probe').evaluate(
    (element) => getComputedStyle(element).getPropertyValue('--csp-after-empty'),
  )).toBe('');

  await page.evaluate(() => {
    const probe = document.createElement('div');
    probe.id = 'csp-inline-style-probe';
    document.body.appendChild(probe);
    const style = document.createElement('style');
    style.textContent = '#csp-inline-style-probe { --csp-injected: blocked; }';
    document.head.appendChild(style);
    const script = document.createElement('script');
    script.textContent = 'window.cspUntrustedScriptExecuted = true;';
    document.body.appendChild(script);
  });

  await expect.poll(() => violations.some((entry) => entry.directive.startsWith('style-src'))).toBe(true);
  await expect.poll(() => violations.some((entry) => entry.directive.startsWith('script-src'))).toBe(true);
  expect(await page.locator('#csp-inline-style-probe').evaluate(
    (element) => getComputedStyle(element).getPropertyValue('--csp-injected'),
  )).toBe('');
  expect(await page.evaluate(() => (window as unknown as { cspUntrustedScriptExecuted?: boolean })
    .cspUntrustedScriptExecuted)).toBeUndefined();
  await expect.poll(() => violations, {
    message: 'only the three deliberate untrusted probes may violate the policy',
  }).toEqual([
    expect.objectContaining({ directive: 'style-src-elem', blockedURI: 'inline' }),
    expect.objectContaining({ directive: 'style-src-elem', blockedURI: 'inline' }),
    expect.objectContaining({ directive: 'script-src-elem', blockedURI: 'inline' }),
  ]);
});
