"""Detached read inputs reused during recursive projections, never a write view."""
from copy import deepcopy


class Snapshot:
    def __init__(self, view):
        self.appliance = view.appliance
        self.dependencies = getattr(view, "dependencies", None)
        self.state = view.runtime()
        self.objects = view.records()

    def runtime(self):
        return self.state

    def records(self):
        return self.objects

    def keys(self):
        return iter(self.objects)

    def get(self, key):
        return deepcopy(self.objects[key])


def snapshot(view):
    return view if isinstance(view, Snapshot) else Snapshot(view)
