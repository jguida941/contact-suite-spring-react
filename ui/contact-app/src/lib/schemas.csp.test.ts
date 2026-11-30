import { expect, it, vi } from 'vitest';

it('constructs and validates application schemas without attempting dynamic code generation', async () => {
  const { z } = await import('zod');
  const previousJitless = z.config().jitless;
  z.config({ jitless: false });
  const compilation = vi.spyOn(globalThis, 'Function').mockImplementation(function () {
    throw new EvalError('Dynamic code generation is blocked by the packaged CSP');
  });

  try {
    const { contactSchema } = await import('./schemas');
    const contact = {
      id: 'CSP001', firstName: 'Nonce', lastName: 'Browser',
      phone: '1234567890', address: '1 Test Way',
    };

    expect(contactSchema.safeParse(contact).success).toBe(true);
    const invalid = contactSchema.safeParse({ ...contact, phone: 'abcdefghij' });
    expect(invalid.success).toBe(false);
    if (!invalid.success) {
      expect(invalid.error.issues).toEqual(expect.arrayContaining([
        expect.objectContaining({ path: ['phone'], message: 'Phone must only contain digits' }),
      ]));
    }
    expect(compilation).not.toHaveBeenCalled();
  } finally {
    compilation.mockRestore();
    z.config({ jitless: previousJitless });
  }
});
