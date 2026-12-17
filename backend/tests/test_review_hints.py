from app.api.review_hints import duplicate_hint, level_hint, term_hint, title_hint


def test_a_term_found_in_many_ads_is_recommended_and_one_in_few_ads_is_not():
    assert term_hint(8, .9, learned=False) == {'action': 'accept', 'why': 'term_many', 'n': 8, 'p': 90}
    assert term_hint(2, .9, learned=False)['action'] == 'reject'
    assert term_hint(8, .5, learned=False)['action'] == term_hint(3, .9, learned=False)['action'] == 'unsure'


def test_a_learned_skill_in_a_single_ad_is_questioned():
    assert term_hint(1, .9, learned=True)['action'] == 'reject'
    assert term_hint(4, .9, learned=True)['action'] == 'accept'


def test_a_title_is_judged_by_the_skills_of_its_jobs_only_at_the_extremes():
    assert title_hint(12)['action'] == 'on_topic' and title_hint(.5)['action'] == 'off_topic'
    assert title_hint(5)['action'] == title_hint(None)['action'] == 'unsure'


def test_a_level_is_checked_against_the_years_that_the_ad_asks_for():
    assert level_hint('mid', 3) == {'action': 'accept', 'why': 'level_years', 'years': 3, 'implied': 'mid'}
    assert level_hint('senior', 3)['action'] == 'reject' and level_hint('junior', 1)['action'] == 'accept'
    assert level_hint('senior', 6)['action'] == 'accept'


def test_a_level_without_years_is_not_trusted_when_it_is_the_default_guess():
    assert level_hint('mid', None)['action'] == 'reject'
    assert level_hint('senior', None)['action'] == 'unsure'


def test_a_pair_of_the_same_company_and_title_with_the_same_meaning_is_the_same_job():
    assert duplicate_hint(True, True, .6, .95)['action'] == 'same'
    assert duplicate_hint(False, True, .6, .95)['action'] == 'unsure'
    assert duplicate_hint(True, True, .6, None)['action'] == 'unsure'


def test_a_pair_with_little_in_common_is_different_jobs():
    assert duplicate_hint(True, False, .2, .5) == {'action': 'different', 'why': 'dup_different', 'text': 20, 'meaning': 50}
    assert duplicate_hint(True, False, .2, None)['action'] == 'different'
