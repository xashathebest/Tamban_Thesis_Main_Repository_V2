"""Configurable triage thresholds and explicit calibration coverage."""
import json
import math

from src.annotation.store import AnnotationError


def policy(store):
    with store.connection() as db:
        row = db.execute("SELECT value FROM meta WHERE key='review_confidence_policy'").fetchone()
    return {'medium': .45, 'high': .8, 'calibration': None, **(json.loads(row[0]) if row else {})}


def configure(store, values):
    current = policy(store)
    for key in ('medium', 'high'):
        if key in values:
            value = values[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise AnnotationError('Confidence thresholds must be finite numbers.')
            current[key] = value
    if not 0 <= current['medium'] < current['high'] <= 1:
        raise AnnotationError('Confidence thresholds must satisfy 0 <= medium < high <= 1.')
    with store.connection(write=True) as db:
        db.execute("INSERT OR REPLACE INTO meta VALUES ('review_confidence_policy',?)", (json.dumps(current, allow_nan=False),))
    return current


def triage(document, settings):
    quality = dict((document.get('automation') or {}).get('review_quality') or {})
    score = float(quality.get('score', 0))
    quality['score'] = score
    quality['level'] = 'high' if score >= settings['high'] else 'medium' if score >= settings['medium'] else 'low'
    quality['thresholds'] = {k: settings[k] for k in ('medium', 'high')}
    quality['calibrated'] = bool(settings.get('calibration', {}).get('complete')) if settings.get('calibration') else False
    return quality
