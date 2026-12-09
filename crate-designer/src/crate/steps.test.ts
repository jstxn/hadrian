// The packing steps of two saved plans: JOB-0002 (three layers on two decks) and JOB-0020 (shafts on cradles, then two part
// types zoned in one box). Run with Node's own test runner: node --test crate-designer/src/crate/steps.test.ts
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import type { Box } from '../schema/plan.schema';
import { steps } from './steps.ts';

const plans: Record<string, Box[]> = JSON.parse(readFileSync(new URL('./steps.sample.json', import.meta.url), 'utf8'));
const said = (box: Box) => steps(box).map((step) => `${step.title}: ${step.says}`);

test('three layers: each deck, then the grooves, parts, gaps and hold-down of its layer', () => {
  assert.deepEqual(said(plans['JOB-0002'][0]), [
    'Layer 1 · slides: d12 cut to 63 mm in x1, x5 and x9; d6 cut to 63 mm in y1, y5 and y9.',
    'Parts: 4 × SG-320, one to a bay.',
    'Close the gaps: East: 4 × w4 + 1¾ in. South: 4 × w4 + 1¾ in.',
    'Deck 1: Lay it flat on the slides of layer 1.',
    'Layer 2 · slides: d12 cut to 43 mm in x2, x5 and x8; d6 cut to 43 mm in y3, y6 and y9.',
    'Parts: 6 × FL-250, one to a bay.',
    'Close the gaps: East: 6 × w4 + ½ in. South: 2 × w4 + ⅞ in, 4 × w4 + ½ in.',
    'Deck 2: Lay it flat on the slides of layer 2.',
    'Layer 3 · slides: d12 cut to 148 mm in x2 and x7; d6 cut to 30 mm in y1, y5 and y9.',
    'Parts: 2 × LC-410, one to a bay.',
    'Close the gaps: East: 2 × w4 + 2¼ in. South: 2 × w4 + 2⅝ in.',
    'Hold down: b1.5 bar in x4, over 2 × LC-410.',
  ]);
});

test('one layer: cradles and their hold-downs, and two part types each under its own bar', () => {
  const [shafts, zoned] = plans['JOB-0020'];
  assert.deepEqual(said(shafts), [
    'Cradles: v6f in x3, x8 and x13.',
    'Parts: 2 × PART-002, in the cradles.',
    'Close the gaps: East: 2 × w8 + 1 in. West: 2 × w8 + 1 in.',
    'Hold down: hv6-88 on the cradles in x3, x8 and x13.',
  ]);
  assert.deepEqual(said(zoned), [
    'Slides: d12 full height in x5 and x6; d6-5 cut to 152 mm in y5; d6-4 cut to 152 mm in y3, y6 and y9.',
    'Parts: 2 × PART-003 and 3 × PART-001, one to a bay.',
    'Close the gaps: North: 1 × w4 + 1¼ in. East: 2 × w4 + 1⅝ in. South: 1 × w4 + 1¼ in, 1 × w4 + 2⅛ in, 2 × w4 + 1¾ in. West: 3 × w4 + ⅝ in.',
    'Hold down: b1.5 bar in x2, over 2 × PART-003; b1.5 bar in x8, over 3 × PART-001.',
  ]);
  // what a step puts in is drawn over what the layer already holds
  const [, parts, gaps] = steps(zoned);
  assert.equal(parts.before.length, 6);
  assert.equal(gaps.before.length, 6 + 5);
});
