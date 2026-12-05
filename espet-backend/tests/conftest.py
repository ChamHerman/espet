"""Shared pytest setup.

Some sandboxes (including the ML AI Code one) deny writes inside directories
created by ``tempfile.mkdtemp`` because of a restrictive inherited ACL. Keep
the normal behaviour and fall back to a plain ``os.makedirs`` directory only
when a probe file cannot be created there.
"""

import os
import tempfile
import uuid

_real_mkdtemp = tempfile.mkdtemp


def _mkdtemp(suffix=None, prefix=None, dir=None):
    path = _real_mkdtemp(suffix=suffix, prefix=prefix, dir=dir)
    try:
        probe = os.path.join(path, ".write-probe")
        with open(probe, "w"):
            pass
        os.remove(probe)
        return path
    except OSError:
        try:
            os.rmdir(path)
        except OSError:
            pass
    base = dir or tempfile.gettempdir()
    path = os.path.join(
        base,
        f"{prefix or 'tmp'}{uuid.uuid4().hex}{suffix or ''}",
    )
    os.makedirs(path, exist_ok=True)
    return path


tempfile.mkdtemp = _mkdtemp
