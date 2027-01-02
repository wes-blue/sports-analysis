"""A pytest plugin for the coverage check: the tests do not see LibreOffice, also where it is installed.

Some tests run only with LibreOffice and would reach more lines there, so the result would depend on the computer.
"""

import shutil

_which = shutil.which


def _without_office(cmd, *args, **kwargs):
    return None if cmd in ("soffice", "libreoffice") else _which(cmd, *args, **kwargs)


shutil.which = _without_office
