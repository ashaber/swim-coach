// Read-only Goals card (IDEA 010 Phase 4): pure grouping/formatting plus the
// HTML template. Goals ride on the plan payload's `athlete.goals`
// (scripts/export_plan_json.export_athlete), so the service worker's cached
// /api/plan response renders this card offline with no extra fetch.
//
// Coach judgment: `why` and `shared_with` are deliberately never rendered --
// the athlete's private reflection stays in chat.

import { esc } from './html.js';
import { parseIsoDate, formatLongDate } from './plan.js';

export const EMPTY_GOALS_TEXT = 'No goals yet — ask the coach to start a goal conversation.';

/** Active goals only; performance/process goals nest under their active
 * parent. A child whose parent is not active becomes its own headline so it
 * is never silently dropped. Returns [{ goal, children }]. */
export function buildGoalsCard(goals) {
  const active = (Array.isArray(goals) ? goals : []).filter((x) => x.status === 'active');
  const ids = new Set(active.map((x) => x.id));
  const heads = active.filter((x) => !x.parent_id || !ids.has(x.parent_id));
  return heads.map((goal) => ({ goal, children: active.filter((x) => x.parent_id === goal.id) }));
}

function dateLabel(iso) {
  return formatLongDate(parseIsoDate(iso));
}

/** "long swim km 10 · by Jun 1, 2027", or "open goal" when nothing is set. */
export function formatGoalTarget(goal) {
  const parts = [];
  if (goal.metric) {
    const metric = goal.metric.replace(/_/g, ' ');
    parts.push(goal.target_value == null ? metric : `${metric} ${goal.target_value}`);
  }
  if (goal.target_date) parts.push(`by ${dateLabel(goal.target_date)}`);
  return parts.length ? parts.join(' · ') : 'open goal';
}

function renderGoal(goal, children = []) {
  const minimum = goal.minimum_version
    ? `<p class="goal-line"><span class="goal-k">Bad-week minimum</span> ${esc(goal.minimum_version)}</p>` : '';
  const review = goal.review_on ? `<p class="goal-line">Review by ${esc(dateLabel(goal.review_on))}</p>` : '';
  const nested = children.length
    ? `<ul class="goal-children">${children.map((c) => `<li>${renderGoal(c)}</li>`).join('')}</ul>` : '';
  return `
        <div class="goal goal-${esc(goal.level)}" data-goal-id="${esc(goal.id)}">
          <p class="goal-statement">${esc(goal.statement)}</p>
          <p class="goal-line goal-target">${esc(formatGoalTarget(goal))}</p>
          ${minimum}${review}${nested}
        </div>`;
}

export function renderGoalsCard(goals) {
  const heads = buildGoalsCard(goals);
  const body = heads.length
    ? heads.map(({ goal, children }) => renderGoal(goal, children)).join('')
    : `<p class="sub goals-empty">${esc(EMPTY_GOALS_TEXT)}</p>`;
  return `
      <section class="panel goals-card" aria-label="Goals">
        <h3>Goals</h3>
        ${body}
      </section>`;
}
