"""e2e: an uploaded ski file stays "Cross-country ski" (never falls back to Pool swim), and the
workout detail lets the athlete switch skate/classic. Mocked backend, 390x844."""

import json
import re

import pytest
from playwright.sync_api import sync_playwright

from conftest import BROWSERS, seed_identity, seed_settings

BASE_URL = 'https://coach-api.test'
CORS_HEADERS = {
    'Access-Control-Allow-Origin': '*',
    'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
    'Access-Control-Allow-Headers': 'Authorization, Content-Type',
}
DRAFT = {
    'date': '2026-12-29', 'sport': 'xc_ski', 'discipline': None, 'discipline_override': None, 'sport_detail': 'cross_country_skiing',
    'source': 'fit', 'distance_m': 17046, 'duration_min': 95.6, 'warnings': [],
}
SKI = {
    **DRAFT, 'id': 'w-ski', 'rpe': 6, 'avg_hr': 140, 'max_hr': 165, 'planned_session_id': None,
    'laps': [], 'lengths': [], 'pauses': [], 'notes': None,
}


def _json(route, status, body):
    if route.request.method == 'OPTIONS':
        route.fulfill(status=204, headers=CORS_HEADERS)
        return
    route.fulfill(status=status, content_type='application/json', body=json.dumps(body), headers=CORS_HEADERS)


@pytest.fixture(params=BROWSERS)
def ski_page(request, base_url):
    pw = sync_playwright().start()
    try:
        browser = getattr(pw, request.param['name']).launch()
    except Exception as e:
        pw.stop()
        pytest.skip(f'{request.param["name"]} unavailable in this environment: {e}')
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, service_workers='block')
    seed_identity(ctx)
    seed_settings(ctx, {'baseUrl': BASE_URL, 'token': 'test-token', 'version': 2})
    state = {'workouts': [], 'kind_posts': [], 'saved': []}

    def workouts_route(route):
        if route.request.method == 'POST':
            state['saved'].append(json.loads(route.request.post_data))
            _json(route, 200, SKI)
        else:
            _json(route, 200, state['workouts'])

    def kind_route(route):
        if route.request.method == 'POST':
            body = json.loads(route.request.post_data)
            state['kind_posts'].append(body)
            state['workouts'] = [{**SKI, 'discipline_override': body['discipline']}]
            _json(route, 200, state['workouts'][0])
        else:
            _json(route, 204, {})

    ctx.route('**/api/athlete*', lambda r: _json(r, 200, {'slug': 'renee', 'name': 'Renee', 'race_debriefs': []}))
    ctx.route('**/api/grants*', lambda r: _json(r, 200, []))
    ctx.route('**/api/plan*', lambda r: _json(r, 200, {
        'slug': 'renee', 'name': 'Renee', 'athlete': {'name': 'Renee'}, 'events': [],
        'macro': {'blocks': []}, 'weeks': [],
    }))
    ctx.route('**/api/plan/load*', lambda r: _json(r, 200, {'athlete': 'renee', 'weeks': 12, 'ctl_atl_tsb': []}))
    ctx.route('**/api/feedback*', lambda r: _json(r, 200, []))
    ctx.route('**/api/workouts*', workouts_route)
    ctx.route('**/api/workouts/ingest*', lambda r: _json(r, 200, DRAFT))
    ctx.route(re.compile(r'/api/workouts/[^/]+/kind'), kind_route)
    pg = ctx.new_page()
    errors: list[str] = []
    pg.on('pageerror', lambda e: errors.append(str(e)))
    try:
        yield pg, state, base_url
    finally:
        real = [e for e in errors if 'sw.js load failed' not in e and 'Importing a module script failed' not in e]
        ctx.close()
        browser.close()
        pw.stop()
        assert not real, f'Uncaught JS errors: {real}'


def _no_horizontal_scroll(page):
    return page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1')


def test_uploaded_ski_file_keeps_the_ski_sport_on_save(ski_page):
    page, state, url = ski_page
    page.goto(url)
    page.click('[data-a="tab:dashboard"]')
    page.wait_for_selector('text=Nothing logged or missed yet.')
    page.click('[data-a="log:toggle-manual"]')
    page.set_input_files('[data-a="log:file-select"]', files=[{'name': 'ski.fit', 'mimeType': 'application/octet-stream', 'buffer': b'x'}])
    page.wait_for_selector('.conn-result.ok')
    assert 'Skate ski' in page.locator('.conn-result.ok').inner_text()
    assert page.locator('select[data-field="sport"]').input_value() == 'xc_ski'
    assert _no_horizontal_scroll(page)
    page.locator('[data-form="log"][data-field="rpe"]').fill('6')
    with page.expect_response(lambda r: r.request.method == 'POST' and r.url.split('?')[0].endswith('/api/workouts')):
        page.click('[data-a="log:submit"]')
    assert [(p['sport'], 'discipline' in p) for p in state['saved']] == [('xc_ski', False)]


def test_discipline_select_switches_to_classic(ski_page):
    page, state, url = ski_page
    state['workouts'] = [SKI]
    page.goto(url)
    page.click('[data-a="tab:dashboard"]')
    page.click('.hist-row')
    page.wait_for_selector('select[data-a="workout:discipline-select"]')
    assert page.locator('.detail-header h3').inner_text() == 'Skate ski'
    page.select_option('select[data-a="workout:discipline-select"]', 'classic')
    page.wait_for_selector('.detail-header h3:has-text("Classic ski")')
    assert state['kind_posts'] == [{'discipline': 'classic'}]
    assert _no_horizontal_scroll(page)


def test_skate_can_be_recorded_in_one_step_when_the_discipline_is_unknown(ski_page):
    page, state, url = ski_page
    state['workouts'] = [SKI]
    page.goto(url)
    page.click('[data-a="tab:dashboard"]')
    page.click('.hist-row')
    select = page.locator('select[data-a="workout:discipline-select"]')
    select.wait_for()
    assert select.input_value() == ''
    with page.expect_response(lambda r: r.request.method == 'POST' and '/kind' in r.url):
        select.select_option('skate')
    page.wait_for_function("document.querySelector('select[data-a=\"workout:discipline-select\"]')?.value === 'skate'")
    assert state['kind_posts'] == [{'discipline': 'skate'}]


def _split(terrain, **extra):
    return {'terrain': terrain, 'duration_s': 1500, 'distance_m': 5600, 'avg_speed_mps': 3.7, 'avg_hr': 158,
            'ascent_m': 90, 'descent_m': 90, **extra}


ANALYTICS = {'ski': {
    'duration_s': 4912, 'distance_m': 17046, 'ascent_m': 259, 'descent_m': 266,
    'terrain': [
        _split('climb', m_per_beat=1.058, first_half_m_per_beat=1.088, second_half_m_per_beat=1.016,
               vertical_m_per_h=311, mean_grade_pct=3.0),
        _split('flat', m_per_beat=1.4, first_half_m_per_beat=1.36, second_half_m_per_beat=1.422),
        _split('descent'),
    ],
    'climbs': [{'start_offset_s': 4089, 'duration_s': 350, 'distance_m': 1080, 'gain_m': 26.4, 'mean_grade_pct': 2.4,
                'avg_speed_mps': 3.06, 'avg_hr': 173.9, 'vertical_m_per_h': 272}],
    'notes': ['Snow and wax change glide: compare the same venue in similar conditions.'],
}}


def test_terrain_section_fits_a_phone_screen(ski_page):
    page, state, url = ski_page
    state['workouts'] = [{**SKI, 'analytics': ANALYTICS}]
    page.goto(url)
    page.click('[data-a="tab:dashboard"]')
    page.click('.hist-row')
    section = page.locator('.ski-terrain')
    section.wait_for()
    text = section.inner_text()
    assert 'Flat: 1.40 m per heartbeat (first half 1.36, second half 1.42)' in text
    assert section.locator('table').count() == 2
    assert _no_horizontal_scroll(page)
    wraps = section.locator('.laps-table-wrap')
    assert wraps.nth(0).evaluate('el => el.scrollWidth <= el.clientWidth + 1'), 'terrain table should not need scrolling'
