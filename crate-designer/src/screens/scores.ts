// How a plan ranks: each rule of the priority list rates it, and the total places it.
import { h, tr } from '../dom';
import { capital } from '../format';
import type { Strategy } from '../schema/plan.schema';

const signed = (n: number) => (n > 0 ? `+${n}` : n < 0 ? `−${-n}` : '0');
export const most = (plan: Strategy) => plan.scoring.reduce((n, rule) => n + 5 * rule.weight, 0); // every rule rated 5

/** Why a plan ranks where it does: the best has the highest score; any other, how far behind and the rules that put it there. */
export function why(plan: Strategy, best: Strategy) {
  if (plan === best) return `Highest score: ${plan.score} of ${most(plan)}`;
  const behind = best.score! - plan.score!;
  if (!behind) return `Same score as plan ${best.rank}, which ships less volume`;
  const gaps = plan.scoring.map((rule, i) => [rule.rule, rule.points - best.scoring[i].points] as const)
    .filter(([, gap]) => gap).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).slice(0, 3);
  return `${behind} points behind plan ${best.rank}: ${gaps.map(([rule, gap]) => `${rule} ${signed(gap)}`).join(', ')}`;
}

/**
 * A plan's scorecard: each rule of the priority list rates it 1 to 5 on what it measures, by the steps given under it,
 * and counts its weight times over; the total places the plan. Beside a plan that isn't the best, the points it gives up.
 */
export function scorecard(plan: Strategy, best: Strategy) {
  const vs = plan !== best;
  return h('table', { class: 'scorecard' },
    h('thead', {}, tr('th', 'Rule', 'Rating', 'Weight', 'Points', vs && `vs ${best.rank}`)),
    h('tbody', {}, ...plan.scoring.flatMap((rule, i) => [
      h('tr', {}, h('th', {}, h('b', {}, rule.rule), h('small', {}, rule.shown)), h('td', {}, `${rule.rating}/5`), h('td', {}, `× ${rule.weight}`),
        h('td', {}, String(rule.points)), vs && h('td', {}, signed(rule.points - best.scoring[i].points))),
      h('tr', { class: 'scale' }, h('td', { colspan: vs ? '5' : '4' }, `${rule.about} ${capital(rule.scale)}.`)),
    ])),
    h('tfoot', {}, tr('th', 'Total', null, null, `${plan.score} of ${most(plan)}`, vs && signed(plan.score! - best.score!))));
}
