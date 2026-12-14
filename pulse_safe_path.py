"""Compatibility import; canonical implementation lives in pulse_shared.utils.safe_path."""
from importlib import import_module as _import_module
import sys as _sys

_module = _import_module("pulse_shared.utils.safe_path")
_sys.modules[__name__] = _module
