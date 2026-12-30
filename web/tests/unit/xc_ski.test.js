import { readFileSync } from 'node:fs';
import { describe, it, expect } from 'vitest';
import { SPORTS, sportDisciplines, sportColorVar, sportCanPushToGarmin, sportUsesPace, sportHasPlannedDistance } from '../../src/sports.js';
import { sportLabel, workoutLabel, declaredSportLabels } from '../../src/workouts.js';
import { serializeWorkoutForm, logFormFromDraft, profileFormFromAthlete } from '../../src/forms.js';
import { renderSessionIcon } from '../../src/icons.js';
import { renderWorkoutDetail } from '../../src/views.js';

const SKI = {
  id: 'w-ski', date: '2026-12-29', sport: 'xc_ski', sport_detail: 'cross_country_skiing', discipline: null, discipline_override: 'classic',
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

  it('has a label for every discipline the engine declares, and no others', () => {
    const models = readFileSync(new URL('../../../engine/swim_coach/models.py', import.meta.url), 'utf8');
    const block = models.match(/^DISCIPLINES[^{]*\{([^}]*)\}/m)[1];
    const declared = Object.fromEntries([...block.matchAll(/"(\w+)":\s*\(([^)]*)\)/g)]
      .map(([, sport, values]) => [sport, [...values.matchAll(/"(\w+)"/g)].map((m) => m[1])]));
    expect(declared.xc_ski).toEqual(['skate', 'classic']);
    const labelled = Object.fromEntries(Object.keys(SPORTS)
      .filter((sport) => sportDisciplines(sport).length > 0)
      .map((sport) => [sport, sportDisciplines(sport).map((d) => d.value)]));
    expect(labelled).toEqual(declared);
    Object.keys(declared).forEach((sport) => sportDisciplines(sport).forEach((d) => {
      expect(d.name).toBeTruthy();
      expect(d.label).toBeTruthy();
    }));
  });

  it('labels a workout by choice, then device value, then the skate default', () => {
    expect(workoutLabel(SKI)).toBe('Classic ski');
    expect(workoutLabel({ ...SKI, discipline: 'classic', discipline_override: 'skate' })).toBe('Skate ski');
    expect(workoutLabel({ ...SKI, discipline: 'classic', discipline_override: null })).toBe('Classic ski');
    expect(workoutLabel({ ...SKI, discipline_override: null })).toBe('Skate ski');
    expect(workoutLabel({ sport: 'bike', sport_detail: 'cycling/mountain' })).toBe('Bike · MTB');
    expect(sportLabel('xc_ski')).toBe('Cross-country ski');
  });

  it('sends only a known discipline, and only while the sport still has it', () => {
    const draft = { sport: 'xc_ski', discipline: 'classic', source: 'fit', distance_m: 100, duration_min: 5 };
    const form = logFormFromDraft(draft, { date: '2026-12-29', rpe: '' });
    expect(serializeWorkoutForm(form).discipline).toBe('classic');
    expect(serializeWorkoutForm({ ...form, sport: 'bike' })).not.toHaveProperty('discipline');
    expect(serializeWorkoutForm({ date: '2026-12-29', sport: 'xc_ski' })).not.toHaveProperty('discipline');
    const next = logFormFromDraft({ sport: 'xc_ski' }, form);
    expect(serializeWorkoutForm(next)).not.toHaveProperty('discipline');
  });

  it('offers the discipline select on a ski workout only', () => {
    const html = renderWorkoutDetail(SKI, { online: true, chat: null, editable: true });
    expect(html).toContain('data-a="workout:discipline-select"');
    expect(html).toContain('<option value="classic" selected>');
    expect(html).toContain('Classic ski');
    const unknown = renderWorkoutDetail({ ...SKI, discipline_override: null }, { online: true, chat: null, editable: true });
    const select = unknown.match(/<select[^>]*workout:discipline-select[\s\S]*?<\/select>/)[0];
    expect(select).toContain('<option value="" selected>Not set</option>');
    expect(select).toContain('<option value="skate">');
    expect(unknown).toContain('Skate ski');
    const bike = renderWorkoutDetail({ ...SKI, sport: 'bike', discipline_override: null }, { online: true, chat: null, editable: true });
    expect(bike).not.toContain('workout:discipline-select');
    const readOnly = renderWorkoutDetail(SKI, { online: true, chat: null, editable: false });
    expect(readOnly).not.toContain('workout:discipline-select');
  });

  it('lists the disciplines an athlete does on the profile, else the sport', () => {
    expect(declaredSportLabels(['bike', 'xc_ski'], { xc_ski: ['skate'] })).toEqual(['Bike', 'Skate ski']);
    expect(declaredSportLabels(['xc_ski'], { xc_ski: ['skate', 'classic'] })).toEqual(['Skate ski', 'Classic ski']);
    expect(declaredSportLabels(['xc_ski'], undefined)).toEqual(['Cross-country ski']);
    expect(profileFormFromAthlete({ name: 'A', sports: ['xc_ski'], disciplines: { xc_ski: ['skate'] } }).disciplines)
      .toEqual({ xc_ski: ['skate'] });
  });
});
