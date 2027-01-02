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

export const NO_SUPPORTING_TEXT = 'No supporting goals yet — ask the coach to suggest some.';

const SUPPORT_GROUPS = [
  { level: 'performance', label: 'Targets on the way' },
  { level: 'process', label: 'What I do each week' },
  { level: 'outcome', label: 'Also part of this' },
];

/** Active goals, with performance/process goals nested under their active
 * parent. A child whose parent is not active becomes its own headline so it
 * is never silently dropped. A `draft` child (the coach's suggestion, not
 * agreed yet) shows only under an active parent. Returns [{ goal, children }]. */
export function buildGoalsCard(goals) {
  const all = Array.isArray(goals) ? goals : [];
  const active = all.filter((x) => x.status === 'active');
  const ids = new Set(active.map((x) => x.id));
  const heads = active.filter((x) => !x.parent_id || !ids.has(x.parent_id));
  return heads.map((goal) => ({
    goal,
    children: all.filter((x) => x.parent_id === goal.id && (x.status === 'active' || x.status === 'draft')),
  }));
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

function renderSupport(children) {
  return SUPPORT_GROUPS.map(({ level, label }) => {
    const group = children.filter((c) => c.level === level);
    return group.length ? `
          <p class="goal-group">${label}</p>
          <ul class="goal-children">${group.map((c) => `<li>${renderGoal(c)}</li>`).join('')}</ul>` : '';
  }).join('');
}

/** `children` is null for a goal that is itself a supporting goal. */
function renderGoal(goal, children = null) {
  const minimum = goal.minimum_version
    ? `<p class="goal-line"><span class="goal-k">Bad-week minimum</span> ${esc(goal.minimum_version)}</p>` : '';
  const review = goal.review_on ? `<p class="goal-line">Review by ${esc(dateLabel(goal.review_on))}</p>` : '';
  const plans = (goal.if_then ?? []).map((text) => `<p class="goal-line"><span class="goal-k">Plan</span> ${esc(text)}</p>`).join('');
  const draft = goal.status === 'draft' ? '<span class="goal-draft">Suggested, not agreed yet</span>' : '';
  const target = children === null && !goal.metric && !goal.target_date
    ? '' : `<p class="goal-line goal-target">${esc(formatGoalTarget(goal))}</p>`;
  let nested = '';
  if (children?.length) nested = renderSupport(children);
  else if (children && goal.level === 'outcome') nested = `<p class="goal-line goals-none">${esc(NO_SUPPORTING_TEXT)}</p>`;
  return `
        <div class="goal goal-${esc(goal.level)}" data-goal-id="${esc(goal.id)}">
          <p class="goal-statement">${esc(goal.statement)}</p>${draft}
          ${target}${plans}${minimum}${review}${nested}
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
