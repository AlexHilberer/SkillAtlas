"""Prefixes every log line of a scrape lane with what the lane is doing, also the lines JobSpy writes itself."""
import logging
import threading

FORMAT = '%(asctime)s %(levelname)s %(name)s %(lane)s%(message)s'
_current = threading.local()


def set_lane(*parts) -> None:
    """Such as ('linkedin', 'Data Engineer', 'Saarland', 'try 2/5'); no parts clears it."""
    _current.text = f"[{' | '.join(str(p) for p in parts if p)}] " if parts else ''


class LaneFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.lane = getattr(_current, 'text', '')
        return True


def install() -> None:
    """For handlers whose format uses FORMAT."""
    for handler in logging.getLogger().handlers:
        handler.addFilter(LaneFilter())
