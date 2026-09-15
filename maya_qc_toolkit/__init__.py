# -*- coding: utf-8 -*-
"""Geometry QC toolkit for Maya.

    import maya_qc_toolkit
    maya_qc_toolkit.show()
"""

from . import qc_checks  # noqa: F401

_dialog = None


def show():
    """Open (or refresh) the Geometry QC dialog."""
    global _dialog
    from . import qc_ui

    if _dialog is not None:
        try:
            _dialog.close()
            _dialog.deleteLater()
        except RuntimeError:
            pass

    _dialog = qc_ui.GeoQCDialog()
    _dialog.show()
    return _dialog
