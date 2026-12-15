"""Compatibility import; canonical implementation lives in pulse_shared.utils.application_duplicates."""
from importlib import import_module as _import_module
import sys as _sys

_module = _import_module("pulse_shared.utils.application_duplicates")
_sys.modules[__name__] = _module
