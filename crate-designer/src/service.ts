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
export type Refused = { loc: (string | number)[]; msg: string; type?: string; ctx?: Record<string, unknown>; input?: unknown }; // as the service's 422 lists them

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

/** What a refused field must be, in plain words, by the rule it broke; where the service gave its own reason, that. */
function plain(error: Refused) {
  const key = String(error.loc.at(-1)), ctx = error.ctx ?? {}, kg = /mass/i.test(key);
  const amount = (value: unknown) => `${Number(value).toLocaleString('en')}${key === 'quantity' ? '' : kg ? ' kg' : ' mm'}`;
  switch (error.type) {
    case 'missing': case 'string_too_short': return 'please fill this in';
    case 'float_type': case 'float_parsing':
      return String(error.input).includes(',') ? 'a number without commas, like 12.5 or 1200' : `just the number of ${kg ? 'kg, like 21.5' : 'mm, like 360'}`;
    case 'int_type': case 'int_parsing': case 'int_from_float': return 'a whole number, like 3';
    case 'greater_than': return `must be more than ${amount(ctx.gt)}`;
    case 'greater_than_equal': return `must be at least ${amount(ctx.ge)}`;
    case 'less_than_equal': return `must be at most ${amount(ctx.le)}`;
    case 'string_too_long': return `at most ${ctx.max_length} characters`;
    case 'too_long': return `at most ${ctx.max_length} part types in one order`;
    case 'value_error': return error.msg.replace(/^Value error, /, '');
    default: return error.msg;
  }
}

/** Mark the fields the service refused, and say why in plain words, each thing once. */
export function showErrors(errors: Refused[]) {
  document.querySelectorAll('[aria-invalid]').forEach((field) => field.removeAttribute('aria-invalid'));
  const said = new Set(errors.map((error) => {
    const at = error.loc.slice(1).join('.').replace(/^lines\.(\d+)\.partNumber$/, 'parts.$1.partNumber'); // a row's part number is one field for its line and its part
    const field = document.querySelector<HTMLInputElement>(`[data-loc="${CSS.escape(at)}"]`);
    field?.setAttribute('aria-invalid', 'true');
    const name = field?.getAttribute('aria-label') ?? field?.labels?.[0]?.textContent?.trim() ?? (/^(parts|lines)$/.test(at) ? 'Parts' : at.replace(/\./g, ' '));
    return `${name}: ${field && !field.value.trim() ? 'please fill this in' : plain(error)}`;
  }));
  put('errors', ...[...said].map((line) => h('li', {}, line)));
  if (errors.length) $('errors').scrollIntoView({ block: 'nearest' });
}
export const failed = (error: unknown) => showErrors([{ loc: ['', 'Planner service'], msg: `${(error as Error).message}. Is it running on port 8000?` }]);
