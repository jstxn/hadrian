// The planner service (pipeline/app.py), which the dev server passes /api to: asking it, reading what it answers,
// and saying at the top of the page what it refused or why it could not be reached.
import { $, h, put } from './dom';
import type { Order } from './schema/order.schema';
import type { Box, Check, Plan } from './schema/plan.schema';

// The order and the plan are generated from docs/schema (npm run types). A job is one row of the runs list, or the whole job when it is open.
export interface Job {
  id: string; name: string | null; submittedAt: string; status: 'running' | 'done' | 'failed'; tried: number; total: number; error: string | null;
  title?: string; summary?: string | null; outcome?: Plan['outcome'] | null; crates?: Box[]; order?: Order; result?: Plan | null;
  how?: string | null; netKg?: number | null; flagged?: Check[]; // a row of the list: the best plan's way of packing, weight and flagged checks
}
export type Refused = { loc: (string | number)[]; msg: string };

export async function api<T>(path: string, body?: unknown): Promise<{ status: number; data: T }> {
  const response = await fetch(`/api/${path}`, body ? { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) } : {});
  if (!response.ok && response.status !== 422 && response.status !== 404) throw new Error(`the planner service answered ${response.status}`);
  return { status: response.status, data: await response.json() };
}

/** A part of the order, by its number. */
export const partOf = (order: Order | undefined, partNumber: string) => order?.parts.find((part) => part.partNumber === partNumber);
/** A plan's crates one by one: a box type of three alike is three crates. */
export const oneByOne = (boxes: Box[]) => boxes.flatMap((b) => Array<Box>(b.count).fill(b));
/** How many of each part a box holds, whatever its layers: [part number, count], in the order the plan lists them. */
export const held = (box: Box) => [...box.contents.reduce((by, c) => by.set(c.partNumber, (by.get(c.partNumber) ?? 0) + c.count), new Map<string, number>())];
/** The checks that want a look: flagged, or failed. */
export const flagged = (checks: Check[]) => checks.filter((c) => c.result === 'flag' || c.result === 'fail');

/** Mark the fields the service refused, and say why in its words. */
export function showErrors(errors: Refused[]) {
  document.querySelectorAll('[aria-invalid]').forEach((field) => field.removeAttribute('aria-invalid'));
  put('errors', ...errors.map((error) => {
    const field = document.querySelector<HTMLInputElement>(`[data-loc="${CSS.escape(error.loc.slice(1).join('.'))}"]`);
    field?.setAttribute('aria-invalid', 'true');
    return h('li', {}, `${field?.getAttribute('aria-label') ?? error.loc.slice(1).join(' ')}: ${field && !field.value.trim() ? 'please fill this in' : error.msg}`);
  }));
  if (errors.length) $('errors').scrollIntoView({ block: 'nearest' });
}
export const failed = (error: unknown) => showErrors([{ loc: ['', 'Planner service'], msg: `${(error as Error).message}. Is it running on port 8000?` }]);
