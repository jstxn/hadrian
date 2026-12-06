import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { designCrate, PROFILE_STEP, type Vec3 } from './crate.ts';

const meta = JSON.parse(readFileSync(new URL('../public/parts/parts.json', import.meta.url), 'utf8'));
// parts.json extents are Z-up (x, y, z); the engine wants Y-up (x, up, z)
const upright = (d: number[]): Vec3 => [d[0], d[2], d[1]];
const overlaps = (a: { pos: Vec3; size: Vec3 }, b: { pos: Vec3; size: Vec3 }) =>
  [0, 1, 2].every((k) => Math.abs(a.pos[k] - b.pos[k]) < (a.size[k] + b.size[k]) / 2 - 0.5);

for (const p of meta.parts)
  for (const qty of p.suggested_quantities)
    test(`${p.id} × ${qty}`, () => {
      const size = upright(p.dimensions_mm);
      const d = designCrate({ name: p.name, size, massKg: p.mass_kg }, { qty, clearance: 5, support: 'auto', across: 0 });
      const parts = d.placements.map((pl) => ({ pos: pl.pos, size: (pl.yaw ? [size[2], size[1], size[0]] : size) as Vec3 }));

      assert.equal(parts.length, qty);
      assert.equal(d.support, p.id === 'PART-002' ? 'cradles' : 'blocks');
      for (const a of parts) {
        for (const k of [0, 2]) assert.ok(Math.abs(a.pos[k]) + a.size[k] / 2 <= d.inner[k] / 2 + 1e-6, 'part outside the walls');
        assert.ok(a.pos[1] - a.size[1] / 2 >= d.floorY - 1e-6, 'part below the floor');
        assert.ok(a.pos[1] + a.size[1] / 2 <= d.floorY + d.inner[1], 'part above the lid');
        for (const b of parts) if (a !== b) assert.ok(!overlaps(a, b), 'parts overlap');
        // no wood through a part's box, except cradles and hold-downs, which are shaped to round parts
        for (const m of d.members)
          if (!(d.support === 'cradles' && (m.kind === 'cradle' || m.kind === 'holddown')))
            assert.ok(!overlaps(a, m), `${m.kind} at ${m.pos.map(Math.round)} runs through a part`);
      }
      assert.ok(Math.abs(d.summary.netKg - qty * p.mass_kg) < 1e-9);
      assert.ok(Math.abs(d.summary.grossKg - d.summary.netKg - d.summary.tareKg) < 1e-9);
      assert.ok(d.outer.every((v, k) => v > d.inner[k]));
    });

test('cradles fit the shaft body, not its widest collar', () => {
  // 1530 mm shaft: 44 mm radius body, one 86 mm collar in the middle
  const profile = Array.from({ length: 153 }, (_, b) => (Math.abs(b * PROFILE_STEP - 765) < 20 ? 86 : 44));
  const d = designCrate({ name: 'shaft', size: [1530, 172, 172], massKg: 27, profile }, { qty: 1, clearance: 5, support: 'auto', across: 0 });
  const cradles = d.members.filter((m) => m.kind === 'cradle');
  assert.equal(cradles.length, 3);
  // the end cradles sit on the 44 mm body; the middle one is under the collar
  assert.deepEqual(cradles.map((m) => m.notches![0].depth), [44, 86, 44]);
  // the axis is set by the largest notch radius: 38 mm of wood under a V for r = 86
  assert.ok(Math.abs(d.placements[0].pos[1] - (d.floorY + 38 + 86 * Math.SQRT2)) < 1e-9);
});

test('bad input is refused with a plain message', () => {
  const part = { name: 'x', size: [100, 100, 100] as Vec3, massKg: 5 };
  const o = { qty: 1, clearance: 5, support: 'auto' as const, across: 0 };
  assert.throws(() => designCrate(part, { ...o, qty: 0 }), /Quantity/);
  assert.throws(() => designCrate({ ...part, massKg: 0 }, o), /mass/);
  assert.throws(() => designCrate({ ...part, size: [0, 1, 1] }, o), /size/);
});
