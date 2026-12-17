"""Recommendations for the cases in the review: plain rules with a reason code, never a decision. The frontend words the reason."""


def hint(action: str, why: str, **params) -> dict:
    return {'action': action, 'why': why, **params}


def term_hint(postings: int, confidence: float, learned: bool) -> dict:
    p = round(confidence * 100)
    if learned:
        return hint('reject', 'learned_few', n=postings) if postings <= 1 else hint('accept', 'learned_ok', n=postings, p=p)
    if postings >= 5 and confidence >= .7:
        return hint('accept', 'term_many', n=postings, p=p)
    return hint('reject', 'term_few', n=postings) if postings <= 2 else hint('unsure', 'term_mid', n=postings, p=p)


def title_hint(avg_skills: float | None) -> dict:
    """The skills that the jobs of a title name. A hint only: a rule on this alone disagreed with the model too often."""
    if avg_skills is None:
        return hint('unsure', 'title_unknown')
    skills = round(avg_skills)
    if avg_skills >= 8:
        return hint('on_topic', 'title_many_skills', n=skills)
    return hint('off_topic', 'title_few_skills', n=skills) if avg_skills <= 2 else hint('unsure', 'title_some_skills', n=skills)


def level_hint(level: str, years_min: int | None) -> dict:
    """The years of experience that an ad asks for imply a level, like `signals.sync_levels`."""
    if years_min is not None:
        implied = 'junior' if years_min <= 1 else 'mid' if years_min <= 4 else 'senior'
        return hint('accept' if level == implied else 'reject', 'level_years', years=years_min, implied=implied)
    return hint('reject', 'level_default') if level == 'mid' else hint('unsure', 'level_no_hint')


def duplicate_hint(same_company: bool, same_title: bool, text_similarity: float, cosine: float | None) -> dict:
    values = {'text': round(text_similarity * 100), 'meaning': None if cosine is None else round(cosine * 100)}
    if same_company and same_title and cosine is not None and cosine >= .9:
        return hint('same', 'dup_same', **values)
    if text_similarity < .4 and (cosine is None or cosine < .85):
        return hint('different', 'dup_different', **values)
    return hint('unsure', 'dup_unsure', **values)
