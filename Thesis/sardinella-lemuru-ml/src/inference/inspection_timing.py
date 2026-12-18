"""Nested, request-local host timings. GPU boundaries use the model adapters' fences."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from time import perf_counter_ns

_active = ContextVar("inspection_timings", default=None)


@contextmanager
def stage(name):
    current = _active.get()
    if current is None:
        yield
        return
    totals, stack = current
    stack.append(0)
    start = perf_counter_ns()
    try:
        yield
    finally:
        elapsed = perf_counter_ns() - start
        children = stack.pop()
        if stack:
            stack[-1] += elapsed
        row = totals.setdefault(name, [0, 0, 0])
        row[0] += 1
        row[1] += elapsed
        row[2] += elapsed - children


def timed(name):
    def decorate(fn):
        @wraps(fn)
        def call(*args, **kwargs):
            if _active.get() is None:
                return fn(*args, **kwargs)
            with stage(name):
                return fn(*args, **kwargs)
        return call
    return decorate


def model_load(fn):
    @wraps(fn)
    def call(self, *args, **kwargs):
        loaded = getattr(self, "model", None) is not None
        start = perf_counter_ns()
        result = fn(self, *args, **kwargs)
        if not loaded and result:
            self.load_ms = round((perf_counter_ns() - start)/1e6, 3)
            self.first_inference_pending = True
        return result
    return call


def profile_frame(fn):
    @wraps(fn)
    def call(*args, **kwargs):
        totals = {}
        token = _active.set((totals, []))
        try:
            with stage('frame'):
                result = fn(*args, **kwargs)
        finally:
            _active.reset(token)
        result['performance']['stage_profile'] = {
            'scope': 'Host wall time. Sum exclusive_ms only. Frame exclusive is unattributed work.',
            'stages': {name: dict(calls=n, inclusive_ms=round(inc/1e6, 3), exclusive_ms=round(exc/1e6, 3))
                       for name, (n, inc, exc) in totals.items()}}
        return result
    return call
