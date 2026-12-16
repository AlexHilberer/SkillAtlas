"""Role of a job, read from its title."""
import re

from sqlalchemy import select

from ..models import Role


def title_matcher(db):
    """Returns title -> role id or None. The order of the roles matters, the first match wins."""
    rules = [(role.id, [re.compile(p, re.I) for p in role.title_patterns])
             for role in db.scalars(select(Role).order_by(Role.id))]

    def match(title: str) -> int | None:
        return next((role_id for role_id, patterns in rules if any(p.search(title) for p in patterns)), None)
    return match
