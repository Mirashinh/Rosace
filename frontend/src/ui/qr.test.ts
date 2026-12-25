import { expect, it } from 'vitest';
import { qrCode } from './qr';

const link = 'rosace://pair?host=192.168.1.20&port=8322&code=01234567&name='.padEnd(180, 'Abc-9.');

/** These two, and ten in between, were read back by Apple's barcode reader (Vision) before this was written. */
it.each([
  [link.slice(0, 26), 25, 'e91cc152caf6b172'],
  [link, 53, '1c4f0f8764db8fa9'],
])('draws the code that a camera could read: %s', async (text, size, expected) => {
  const rows = qrCode(text);
  expect(rows).toHaveLength(size);
  const drawn = rows.map((row) => row.map(Number).join('')).join('\n');
  const hash = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(drawn));
  const hex = [...new Uint8Array(hash)].map((b) => b.toString(16).padStart(2, '0')).join('');
  expect(hex.slice(0, 16)).toBe(expected);
});

it('refuses what does not fit', () => {
  expect(() => qrCode(`${link}x`)).toThrow('too long');
});
