"""Compatibility alias for the organized permission profile module."""

import sys

from permissions import profiles as _profiles


sys.modules[__name__] = _profiles
