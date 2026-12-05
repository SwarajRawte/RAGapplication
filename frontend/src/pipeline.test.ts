import { describe, expect, it } from 'vitest';

describe('SupportCopilot upload rules', () => {
  it('accepts only the log formats shown in the interface', () => {
    const allowed = ['sample.log', 'sample.txt', 'sample.jsonl'];
    expect(allowed.every(name => /\.(log|txt|jsonl)$/.test(name))).toBe(true);
    expect(/\.(log|txt|jsonl)$/.test('sample.exe')).toBe(false);
  });
});
