"""Immutable, JSON-compatible pixel coordinates shared across evidence snapshots."""


class FrozenSequence(tuple):
    def __new__(cls, values=()):
        return super().__new__(cls, (cls(v) if isinstance(v, (list,tuple)) else v for v in values))

    def __deepcopy__(self, memo):
        # Pixel coordinates contain only immutable numeric scalars/sequences.
        return self
