import { describe, it, expect } from 'vitest';
import { SPORTS, sportColorVar, sportCanPushToGarmin, sportUsesPace, sportHasPlannedDistance } from '../../src/sports.js';
import { sportLabel } from '../../src/workouts.js';
import { serializeWorkoutForm, logFormFromDraft } from '../../src/forms.js';
import { renderSessionIcon } from '../../src/icons.js';
import { renderWorkoutDetail } from '../../src/views.js';

const SKI = {
  id: 'w-ski', date: '2026-12-29', sport: 'xc_ski', sport_detail: 'cross_country_skiing', ski_technique: 'classic',
  source: 'fit', distance_m: 10000, duration_min: 75, rpe: 5, notes: null, laps: [], lengths: [], pauses: [],
};

describe('xc_ski', () => {
  it('has a registry entry with its own colour and icon', () => {
    expect(SPORTS.xc_ski.label).toBe('Cross-country ski');
    expect(sportColorVar('xc_ski')).toBe('--c-xc-ski');
    expect(sportCanPushToGarmin('xc_ski')).toBe(false);
    expect(sportUsesPace('xc_ski')).toBe(false);
    expect(sportHasPlannedDistance('xc_ski')).toBe(false);
    expect(renderSessionIcon('xc_ski')).toContain('<svg');
  });

  it('labels by technique and never shows the raw FIT detail', () => {
    expect(sportLabel('xc_ski', 'cross_country_skiing', 'classic')).toBe('Classic ski');
    expect(sportLabel('xc_ski', 'cross_country_skiing', 'skate')).toBe('Skate ski');
    expect(sportLabel('xc_ski')).toBe('Cross-country ski');
  });

  it('stores technique only on a ski workout, defaulting to skate', () => {
    const draft = { sport: 'xc_ski', ski_technique: 'classic', source: 'fit', distance_m: 100, duration_min: 5 };
    const form = logFormFromDraft(draft, { date: '2026-12-29', rpe: '' });
    expect(serializeWorkoutForm(form).ski_technique).toBe('classic');
    expect(serializeWorkoutForm({ ...form, sport: 'bike' })).not.toHaveProperty('ski_technique');
    expect(serializeWorkoutForm({ date: '2026-12-29', sport: 'xc_ski' }).ski_technique).toBe('skate');
    const next = logFormFromDraft({ sport: 'xc_ski' }, form);
    expect(serializeWorkoutForm(next).ski_technique).toBe('skate');
  });

  it('offers the technique select on a ski workout only', () => {
    const html = renderWorkoutDetail(SKI, { online: true, chat: null, editable: true });
    expect(html).toContain('data-a="workout:technique-select"');
    expect(html).toContain('<option value="classic" selected>');
    expect(html).toContain('Classic ski');
    const bike = renderWorkoutDetail({ ...SKI, sport: 'bike', ski_technique: null }, { online: true, chat: null, editable: true });
    expect(bike).not.toContain('workout:technique-select');
    const readOnly = renderWorkoutDetail(SKI, { online: true, chat: null, editable: false });
    expect(readOnly).not.toContain('workout:technique-select');
  });
});
