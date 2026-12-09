// Numbers, dates and colours as the page and the 3D view write them.
import type { Box, Pick, Plan, Strategy } from './schema/plan.schema';

export const num = (value: number) => String(Math.round(value * 10) / 10);
export const kg = (value: number) => `${num(value)} kg`;
export const lb = (kg: number) => `${Math.round(kg * 2.20462)} lb`;
export const mm = (value: number) => `${num(value)} mm`;
export const dims = (values: number[]) => values.map((value) => Math.round(value)).join(' × ');
/** Sizes in mm as whole inches: 66 × 34 × 17 in. */
export const inches = (values: number[]) => `${dims(values.map((value) => value / 25.4))} in`;
/** A volume in m³ as cubic feet: 39.4 ft³. */
export const ft3 = (m3: number) => `${num(m3 * 35.3147)} ft³`;
/** Inches in eighths, as packing is cut: 1.75 is 1¾. */
export const eighths = (value: number) => {
  const all = Math.round(value * 8), whole = Math.floor(all / 8);
  return `${whole || all % 8 ? (whole || '') : '0'}${['', '⅛', '¼', '⅜', '½', '⅝', '¾', '⅞'][all % 8]}`;
};
/** What each kind of packing piece is called. */
export const KINDS: Record<Pick['kind'], string> = { slide: 'slide', deck: 'deck', cradle: 'cradle', holddown: 'hold-down', bar: 'bar', wedges: 'wedge', packing: 'packing strip' };
/** A packing piece's code as the shop calls it: w4, or packing 1¾ for a strip that comes in thicknesses. */
export const code = (piece: { piece: string; thicknessIn: number | null }) => (piece.thicknessIn != null ? `${piece.piece} ${eighths(piece.thicknessIn)}` : piece.piece);
export const capital = (sentence: string) => sentence.charAt(0).toUpperCase() + sentence.slice(1);
export const crates = (n: number) => `${n === 1 ? 'One' : n} crate${n === 1 ? '' : 's'}`;
/** Words as a list: a, b and c. */
export const and = (words: string[]) => (words.length > 1 ? `${words.slice(0, -1).join(', ')} and ${words.at(-1)}` : (words[0] ?? ''));
/** A count of things: 1 part, 3 parts. */
export const many = (n: number, thing: string) => `${n} ${thing}${n > 1 ? 's' : ''}`;
/** When a job came in, as Dec 8, 2026, 6:48 PM. */
export const when = (date: string) => new Date(date).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' });
/** A box type of a plan, with how many when more than one: B40, 2 × B64. */
export const boxName = (box: Box) => `${box.count > 1 ? `${box.count} × ` : ''}${box.boxType}`;
/** The answer to an order in a few words: 2 crates, a carton, or why there is no plan of crates. */
export const answer = (outcome: Plan['outcome'] | undefined, strategy: Strategy | undefined) =>
  !strategy ? (outcome === 'custom_crate' ? 'A custom crate is needed' : 'No crate plan yet') : strategy.boxCount ? crates(strategy.boxCount) : 'A carton will do';
/** What an order comes to when it is not crates, in a word or two. */
export const NO_CRATE: Record<string, string> = { carton: 'Carton', custom_crate: 'Custom crate', ask_customer: 'Needs details', over_limit: 'Over the limit' };
/** A colour of the 3D view as CSS writes it. */
export const hex = (color: number) => `#${color.toString(16).padStart(6, '0')}`;
