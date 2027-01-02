import { describe, it, expect } from 'vitest';
import { buildGoalsCard, formatGoalTarget, renderGoalsCard, EMPTY_GOALS_TEXT, NO_SUPPORTING_TEXT } from '../../src/goals.js';

const g = (over) => ({
  id: 'g1', status: 'active', level: 'outcome', parent_id: null, statement: 'Swim the channel',
  why: 'PRIVATE-WHY', shared_with: 'PRIVATE-SHARED', metric: null, target_value: null,
  target_date: null, minimum_version: null, review_on: null, ...over,
});

describe('buildGoalsCard', () => {
  it('returns no headlines for missing or empty goals', () => {
    expect(buildGoalsCard(undefined)).toEqual([]);
    expect(buildGoalsCard([])).toEqual([]);
  });

  it('keeps active goals only', () => {
    const out = buildGoalsCard([g({ id: 'a' }), g({ id: 'b', status: 'draft' }), g({ id: 'c', status: 'revised' })]);
    expect(out.map((x) => x.goal.id)).toEqual(['a']);
  });

  it('nests performance/process goals under their outcome by parent_id', () => {
    const out = buildGoalsCard([
      g({ id: 'o' }),
      g({ id: 'p1', level: 'performance', parent_id: 'o' }),
      g({ id: 'p2', level: 'process', parent_id: 'o' }),
    ]);
    expect(out).toHaveLength(1);
    expect(out[0].children.map((c) => c.id)).toEqual(['p1', 'p2']);
  });

  it('promotes a child to a headline when its parent is not active', () => {
    const out = buildGoalsCard([g({ id: 'p', level: 'process', parent_id: 'gone' })]);
    expect(out.map((x) => x.goal.id)).toEqual(['p']);
  });
});

describe('formatGoalTarget', () => {
  it('labels an open goal', () => {
    expect(formatGoalTarget(g({}))).toBe('open goal');
  });
  it('shows metric, target and date when set', () => {
    expect(formatGoalTarget(g({ metric: 'long_swim_km', target_value: 10, target_date: '2027-06-01' })))
      .toBe('long swim km 10 · by Jun 1, 2027');
  });
  it('shows a date alone without calling it open', () => {
    expect(formatGoalTarget(g({ target_date: '2027-06-01' }))).toBe('by Jun 1, 2027');
  });
});

describe('supporting goals', () => {
  const head = g({ id: 'o', statement: 'Finish the 100' });
  const ftp = g({ id: 'p', level: 'performance', parent_id: 'o', statement: 'Lift threshold', metric: 'ftp_watts', target_value: 280 });
  const habit = g({ id: 'h', level: 'process', parent_id: 'o', statement: 'Ride long on Saturday', status: 'draft', if_then: ['If it rains, ski instead'] });

  it('groups targets and weekly habits under the headline goal', () => {
    const html = renderGoalsCard([habit, head, ftp]);
    expect(html.indexOf('Targets on the way')).toBeLessThan(html.indexOf('What I do each week'));
    expect(html).toContain('ftp watts 280');
    expect(html).toContain('If it rains, ski instead');
    expect(html).not.toContain(NO_SUPPORTING_TEXT);
  });

  it('marks only the coach suggestion as not agreed', () => {
    expect(renderGoalsCard([head, ftp, habit]).split('Suggested, not agreed yet')).toHaveLength(2);
    expect(renderGoalsCard([head, ftp])).not.toContain('Suggested');
  });

  it('never shows a suggestion without an active parent', () => {
    expect(renderGoalsCard([g({ id: 'd', status: 'draft' })])).toContain(EMPTY_GOALS_TEXT);
    expect(renderGoalsCard([{ ...head, status: 'revised' }, habit])).toContain(EMPTY_GOALS_TEXT);
  });

  it('says how to get supporting goals when an outcome goal has none', () => {
    expect(renderGoalsCard([head])).toContain(NO_SUPPORTING_TEXT);
    expect(renderGoalsCard([g({ level: 'process' })])).not.toContain(NO_SUPPORTING_TEXT);
  });
});

describe('renderGoalsCard', () => {
  it('renders the empty state', () => {
    expect(renderGoalsCard([])).toContain(EMPTY_GOALS_TEXT);
  });
  it('renders minimum and review lines, escapes, and never leaks why/shared_with', () => {
    const html = renderGoalsCard([
      g({ statement: '<b>x</b>', minimum_version: 'one easy swim', review_on: '2027-01-15' }),
      g({ id: 'p', level: 'process', parent_id: 'g1', statement: 'Swim 3x' }),
    ]);
    expect(html).toContain('&lt;b&gt;x&lt;/b&gt;');
    expect(html).toContain('Bad-week minimum');
    expect(html).toContain('one easy swim');
    expect(html).toContain('Review by Jan 15, 2027');
    expect(html).toContain('Swim 3x');
    expect(html).not.toContain('PRIVATE');
  });
});
