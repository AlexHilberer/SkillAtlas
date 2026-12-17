"""Turns a JobSpy row into plain JSON values."""
import math
from datetime import date, datetime

DROPPED_FIELDS = {'emails', 'company_logo'}


def clean_row(row: dict) -> dict:
    out = {}
    for key, value in row.items():
        if key in DROPPED_FIELDS or value is None or (isinstance(value, float) and math.isnan(value)):
            continue
        if isinstance(value, (date, datetime)):
            value = value.isoformat()[:10]
        elif hasattr(value, 'item'):
            value = value.item()
        out[key] = value
    return out
