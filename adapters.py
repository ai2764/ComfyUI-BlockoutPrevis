"""Stable local runtime entry point for authoring and rendering."""
def runtime():
    from . import local_runtime
    return local_runtime
