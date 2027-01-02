"""e2e coverage for the read-only Goals card on the Plan tab (views.js renderApp /
goals.js renderGoalsCard). Goals ride on the plan payload's `athlete.goals`.

Chromium only (WebKit is left to CI's full e2e run). Same signed-in + stubbed
/api/plan convention as test_plan_glossary.py.
"""

import json

import pytest
from playwright.sync_api import sync_playwright

from conftest import seed_identity, seed_settings

WEEK = {
    'iso_week': '2099-W01', 'meso_block': 'base', 'focus': 'aerobic base',
    'target_volume_m': 10000, 'adaptation_rationale': None, 'sessions': [],
}

OUTCOME_ID = '11111111-1111-1111-1111-111111111111'


def _goal(**over):
    base = {
        'id': OUTCOME_ID, 'status': 'active', 'level': 'outcome', 'parent_id': None,
        'statement': 'Finish the 10k open-water race', 'why': 'SECRET-WHY-TEXT',
        'shared_with': 'SECRET-SHARED-TEXT', 'metric': None, 'target_value': None,
        'target_date': None, 'minimum_version': None, 'review_on': None,
    }
    return {**base, **over}


GOALS = [
    _goal(metric='long_swim_km', target_value=10, target_date='2027-06-01',
          minimum_version='one easy 30 min swim', review_on='2027-01-15'),
    _goal(id='22222222-2222-2222-2222-222222222222', level='process', parent_id=OUTCOME_ID,
          statement='Swim three times a week'),
    _goal(id='44444444-4444-4444-4444-444444444444', level='performance', parent_id=OUTCOME_ID, status='draft',
          statement='Hold a steady 5k', if_then=['If the pool is shut, swim the lake']),
    _goal(id='33333333-3333-3333-3333-333333333333', status='revised', statement='Old retired goal'),
]


def _plan_stub(goals):
    return json.dumps({
        'slug': 'renee', 'athlete': {'name': 'Renee', 'goals': goals}, 'events': [],
        'macro': {'blocks': []}, 'weeks': [WEEK],
    })


def _open(base_url, goals, viewport):
    pw = sync_playwright().start()
    try:
        browser = pw.chromium.launch()
    except Exception as e:
        pw.stop()
        pytest.skip(f'chromium unavailable in this environment: {e}')
    ctx = browser.new_context(viewport=viewport)
    seed_identity(ctx)
    seed_settings(ctx)
    ctx.route('**/api/plan*', lambda route: route.fulfill(
        status=200, content_type='application/json', body=_plan_stub(goals)))
    ctx.route('**/api/plan/load*', lambda route: route.fulfill(
        status=200, content_type='application/json',
        body='{"athlete":"renee","weeks":12,"ctl_atl_tsb":[]}'))
    pg = ctx.new_page()
    pg.goto(base_url)
    return pw, browser, ctx, pg


@pytest.fixture
def goals_page(base_url):
    pw, browser, ctx, pg = _open(base_url, GOALS, {'width': 390, 'height': 844})
    try:
        yield pg
    finally:
        ctx.close()
        browser.close()
        pw.stop()


@pytest.fixture
def empty_page(base_url):
    pw, browser, ctx, pg = _open(base_url, [], {'width': 390, 'height': 844})
    try:
        yield pg
    finally:
        ctx.close()
        browser.close()
        pw.stop()


def test_goals_card_renders_active_goals_nested_on_mobile(goals_page):
    goals_page.wait_for_selector('.goals-card .goal')
    card = goals_page.locator('.goals-card')
    text = card.text_content()
    assert 'Finish the 10k open-water race' in text
    assert 'long swim km 10' in text and 'Jun 1, 2027' in text
    assert 'one easy 30 min swim' in text
    assert 'Review by Jan 15, 2027' in text
    assert 'Old retired goal' not in text
    assert card.locator('.goal-children .goal-statement').all_text_contents() == ['Hold a steady 5k', 'Swim three times a week']
    assert card.locator('.goal-draft').count() == 1
    assert 'If the pool is shut, swim the lake' in text
    box = card.bounding_box()
    assert box['x'] >= 0 and box['x'] + box['width'] <= 390


def test_goals_card_never_shows_private_reflection(goals_page):
    goals_page.wait_for_selector('.goals-card .goal')
    content = goals_page.content()
    assert 'SECRET-WHY-TEXT' not in content
    assert 'SECRET-SHARED-TEXT' not in content


def test_goals_card_empty_state(empty_page):
    empty_page.wait_for_selector('.goals-card')
    assert 'No goals yet' in empty_page.locator('.goals-card').text_content()
    assert 'ask the coach to start a goal conversation' in empty_page.locator('.goals-card').text_content()


def test_goals_card_survives_going_offline(goals_page):
    goals_page.wait_for_selector('.goals-card .goal')
    goals_page.context.set_offline(True)
    goals_page.wait_for_timeout(200)  # online/offline flip re-renders the tab
    assert goals_page.locator('.goals-card .goal-statement').first.is_visible()
    goals_page.context.set_offline(False)
