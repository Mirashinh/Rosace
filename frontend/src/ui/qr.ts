/**
 * A QR code (ISO/IEC 18004) for a short text: bytes, error correction M, versions 1 to 9.
 * Written here because the app needs exactly one, and works offline.
 */

/** Per version: error correction bytes in a block, then the data bytes of every block. */
const BLOCKS: [number, number[]][] = [
  [10, [16]],
  [16, [28]],
  [26, [44]],
  [18, [32, 32]],
  [24, [43, 43]],
  [16, [27, 27, 27, 27]],
  [18, [31, 31, 31, 31]],
  [22, [38, 38, 39, 39]],
  [22, [36, 36, 36, 37, 37]],
];

const MASKS: ((x: number, y: number) => boolean)[] = [
  (x, y) => (x + y) % 2 === 0,
  (_, y) => y % 2 === 0,
  (x) => x % 3 === 0,
  (x, y) => (x + y) % 3 === 0,
  (x, y) => ((y >> 1) + Math.floor(x / 3)) % 2 === 0,
  (x, y) => ((x * y) % 2) + ((x * y) % 3) === 0,
  (x, y) => (((x * y) % 2) + ((x * y) % 3)) % 2 === 0,
  (x, y) => (((x + y) % 2) + ((x * y) % 3)) % 2 === 0,
];

type Square = boolean[][];

/** Rows of dark (true) and light modules, without the white border around them. */
export function qrCode(text: string): Square {
  const bytes = new TextEncoder().encode(text);
  const version = BLOCKS.findIndex(([, blocks]) => bytes.length + 2 <= total(blocks)) + 1;
  if (!version) throw new Error('This text is too long for a QR code');
  const bits = interleave(BLOCKS[version - 1]!, pack(bytes, total(BLOCKS[version - 1]![1])));
  const { modules, reserved } = frame(version);
  place(modules, reserved, bits);
  const choices = MASKS.map((mask, number) => {
    const masked = modules.map((row, y) =>
      row.map((dark, x) => (reserved[y]![x] ? dark : dark !== mask(x, y))),
    );
    writeFormat(masked, number);
    return masked;
  });
  return choices.reduce((best, next) => (penalty(next) < penalty(best) ? next : best));
}

const total = (blocks: number[]) => blocks.reduce((sum, size) => sum + size, 0);

/** Mode, length, text and padding. */
function pack(bytes: Uint8Array, size: number): number[] {
  const nibbles = [4, bytes.length >> 4, bytes.length & 15];
  for (const byte of bytes) nibbles.push(byte >> 4, byte & 15);
  nibbles.push(0);
  const data = Array.from({ length: nibbles.length / 2 }, (_, i) => (nibbles[2 * i]! << 4) | nibbles[2 * i + 1]!);
  for (let pad = 0; data.length < size; pad++) data.push(pad % 2 ? 0x11 : 0xec);
  return data;
}

/** Adds error correction, and mixes the blocks so that one stain does not hit only one of them. */
function interleave([extra, sizes]: [number, number[]], data: number[]): number[] {
  let from = 0;
  const blocks = sizes.map((size) => data.slice(from, (from += size)));
  const checks = blocks.map((block) => correction(block, extra));
  const woven: number[] = [];
  for (const group of [blocks, checks])
    for (let i = 0; i < Math.max(...group.map((b) => b.length)); i++)
      for (const block of group) if (i < block.length) woven.push(block[i]!);
  return woven.flatMap((byte) => Array.from({ length: 8 }, (_, i) => (byte >> (7 - i)) & 1));
}

/** Multiplication in the field of 256 elements that QR codes use. */
function times(a: number, b: number): number {
  let product = 0;
  for (let bit = 7; bit >= 0; bit--) {
    product = (product << 1) ^ ((product >> 7) * 0x11d);
    product ^= ((b >> bit) & 1) * a;
  }
  return product;
}

/** Reed-Solomon: the remainder of dividing the data by a fixed polynomial. */
function correction(data: number[], degree: number): number[] {
  const divisor = [...Array<number>(degree - 1).fill(0), 1];
  let root = 1;
  for (let i = 0; i < degree; i++) {
    for (let j = 0; j < degree; j++) divisor[j] = times(divisor[j]!, root) ^ (divisor[j + 1] ?? 0);
    root = times(root, 2);
  }
  const rest = Array<number>(degree).fill(0);
  for (const byte of data) {
    const factor = byte ^ rest.shift()!;
    rest.push(0);
    divisor.forEach((value, i) => (rest[i]! ^= times(value, factor)));
  }
  return rest;
}

/** Everything that is the same for each text: finders, timing, alignment and version. */
function frame(version: number) {
  const size = version * 4 + 17;
  const square = () => Array.from({ length: size }, () => Array<boolean>(size).fill(false));
  const modules = square();
  const reserved = square();
  const set = (x: number, y: number, dark: boolean) => {
    if (x < 0 || y < 0 || x >= size || y >= size) return;
    modules[y]![x] = dark;
    reserved[y]![x] = true;
  };
  for (let i = 0; i < size; i++) {
    set(6, i, i % 2 === 0);
    set(i, 6, i % 2 === 0);
  }
  for (const [cx, cy] of [[3, 3], [size - 4, 3], [3, size - 4]] as const)
    for (let dy = -4; dy <= 4; dy++)
      for (let dx = -4; dx <= 4; dx++) {
        const ring = Math.max(Math.abs(dx), Math.abs(dy));
        set(cx + dx, cy + dy, ring !== 2 && ring !== 4);
      }
  if (version > 1) {
    const last = size - 7;
    const centres = version < 7 ? [6, last] : [6, (6 + last) / 2, last];
    for (const cy of centres)
      for (const cx of centres) {
        if ((cx === 6 && cy === 6) || (cx === 6 && cy === last) || (cx === last && cy === 6)) continue;
        for (let dy = -2; dy <= 2; dy++)
          for (let dx = -2; dx <= 2; dx++)
            set(cx + dx, cy + dy, Math.max(Math.abs(dx), Math.abs(dy)) !== 1);
      }
  }
  if (version >= 7) {
    const bits = (version << 12) | remainder(version, 0x1f25, 12);
    for (let i = 0; i < 18; i++) {
      const dark = ((bits >> i) & 1) === 1;
      set(size - 11 + (i % 3), Math.floor(i / 3), dark);
      set(Math.floor(i / 3), size - 11 + (i % 3), dark);
    }
  }
  formatPlaces(size).forEach((places) => places.forEach(([x, y]) => set(x, y, false)));
  set(8, size - 8, true);
  return { modules, reserved };
}

function remainder(value: number, polynomial: number, degree: number): number {
  let rest = value;
  for (let i = 0; i < degree; i++) rest = (rest << 1) ^ ((rest >> (degree - 1)) * polynomial);
  return rest;
}

/** Both places of each of the 15 bits that say which mask was used. */
function formatPlaces(size: number): [number, number][][] {
  return Array.from({ length: 15 }, (_, i) => [
    i < 6 ? [8, i] : i === 6 ? [8, 7] : i === 7 ? [8, 8] : i === 8 ? [7, 8] : [14 - i, 8],
    i < 8 ? [size - 1 - i, 8] : [8, size - 15 + i],
  ]);
}

function writeFormat(modules: Square, mask: number) {
  const bits = ((mask << 10) | remainder(mask, 0x537, 10)) ^ 0x5412; // error correction M is 00
  formatPlaces(modules.length).forEach((places, i) =>
    places.forEach(([x, y]) => (modules[y]![x] = ((bits >> i) & 1) === 1)),
  );
}

/** Two columns at a time, from the bottom right, up and down. */
function place(modules: Square, reserved: Square, bits: number[]) {
  const size = modules.length;
  let next = 0;
  let up = true;
  for (let right = size - 1; right > 0; right -= 2) {
    if (right === 6) right = 5; // the column with the timing pattern
    for (let step = 0; step < size; step++) {
      const y = up ? size - 1 - step : step;
      for (const x of [right, right - 1])
        if (!reserved[y]![x]) modules[y]![x] = bits[next++] === 1;
    }
    up = !up;
  }
}

/** How hard a pattern is to read: long runs, blocks, false finders, too dark or too light. */
function penalty(modules: Square): number {
  const size = modules.length;
  const columns = modules.map((_, x) => modules.map((row) => row[x]!));
  let score = 0;
  for (const line of [...modules, ...columns]) {
    const text = line.map((dark) => (dark ? '1' : '0')).join('');
    for (const run of text.match(/0{5,}|1{5,}/g) ?? []) score += run.length - 2;
    for (const finder of ['10111010000', '00001011101'])
      for (let at = text.indexOf(finder); at >= 0; at = text.indexOf(finder, at + 1)) score += 40;
  }
  for (let y = 1; y < size; y++)
    for (let x = 1; x < size; x++) {
      const dark = modules[y]![x];
      if (dark === modules[y]![x - 1] && dark === modules[y - 1]![x] && dark === modules[y - 1]![x - 1])
        score += 3;
    }
  const dark = modules.flat().filter(Boolean).length / size ** 2;
  return score + Math.floor(Math.abs(dark - 0.5) * 20) * 10;
}
