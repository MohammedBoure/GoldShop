"""Compatibility alias for the organized permission catalog."""

import sys

from permissions import catalog as _catalog


sys.modules[__name__] = _catalog
