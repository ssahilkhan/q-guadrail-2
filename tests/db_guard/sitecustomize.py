"""Installs the database guard in every Python child process of the test run.

``tests/conftest.py`` puts this directory first on ``PYTHONPATH``.
"""

import os
import runpy
import sys

_HERE = os.path.normcase(os.path.dirname(os.path.abspath(__file__)))

# Only one `sitecustomize` is ever imported, so run the one we shadow. It goes
# first so that anything it patches is in place before pymongo is imported.
for _entry in sys.path:
    _candidate = os.path.abspath(os.path.join(_entry or ".", "sitecustomize.py"))
    if os.path.normcase(os.path.dirname(_candidate)) != _HERE and os.path.isfile(_candidate):
        runpy.run_path(_candidate)
        break

try:
    import qg_test_db_guard

    qg_test_db_guard.install()
except ModuleNotFoundError as exc:
    if exc.name != "pymongo":  # an interpreter without pymongo cannot connect
        raise
