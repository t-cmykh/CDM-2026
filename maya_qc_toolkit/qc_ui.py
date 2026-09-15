# -*- coding: utf-8 -*-
"""Qt UI for the geometry QC toolkit.

Works on Maya 2022-2024 (PySide2) and Maya 2025+ (PySide6) without changes.
"""

try:
    from PySide6 import QtWidgets, QtCore, QtGui
    from shiboken6 import wrapInstance
except ImportError:
    from PySide2 import QtWidgets, QtCore, QtGui
    from shiboken2 import wrapInstance

import maya.cmds as cmds
import maya.OpenMayaUI as omui

from . import qc_checks

STATUS_COLORS = {
    "pass": QtGui.QColor(90, 200, 90),
    "warning": QtGui.QColor(230, 170, 40),
    "fail": QtGui.QColor(220, 80, 80),
}
STATUS_LABELS = {"pass": "OK", "warning": "A VERIFIER", "fail": "ECHEC"}

FIXES = {
    "locked_normals": lambda targets: qc_checks.fix_unlock_normals(targets),
    "hard_edges": lambda targets: qc_checks.fix_soften_edges(targets),
    "uv_sets": lambda targets: qc_checks.fix_rename_uvset_to_map1(targets)[0],
    "unique_names": lambda targets: qc_checks.fix_unique_shape_names(targets),
}
FIX_LABELS = {
    "locked_normals": "Déverrouiller les normales",
    "hard_edges": "Soften les arêtes dures",
    "uv_sets": 'Renommer le UV set en "map1"',
    "unique_names": "Renommer les shapes en doublon",
}


def maya_main_window():
    ptr = omui.MQtUtil.mainWindow()
    return wrapInstance(int(ptr), QtWidgets.QWidget)


class GeoQCDialog(QtWidgets.QDialog):

    def __init__(self, parent=None):
        super(GeoQCDialog, self).__init__(parent or maya_main_window())
        self.setWindowTitle("Geometry QC")
        self.setMinimumSize(720, 560)
        self.setWindowFlags(self.windowFlags() & ~QtCore.Qt.WindowContextHelpButtonHint)

        self._results = []
        self._check_boxes = {}

        self._build_ui()
        self._connect_signals()

    # -- UI construction ---------------------------------------------------

    def _build_ui(self):
        main_layout = QtWidgets.QVBoxLayout(self)

        main_layout.addLayout(self._build_scope_row())
        main_layout.addWidget(self._build_checks_group())

        run_row = QtWidgets.QHBoxLayout()
        self.run_button = QtWidgets.QPushButton("Lancer le QC")
        self.run_button.setMinimumHeight(32)
        run_row.addWidget(self.run_button)
        main_layout.addLayout(run_row)

        self.results_tree = QtWidgets.QTreeWidget()
        self.results_tree.setHeaderLabels(["Check", "Statut", "Détails"])
        self.results_tree.setColumnWidth(0, 220)
        self.results_tree.setColumnWidth(1, 90)
        self.results_tree.setAlternatingRowColors(True)
        main_layout.addWidget(self.results_tree, 1)

        bottom_row = QtWidgets.QHBoxLayout()
        self.summary_label = QtWidgets.QLabel("Aucun check lancé.")
        bottom_row.addWidget(self.summary_label, 1)

        self.fix_button = QtWidgets.QPushButton("Corriger la sélection")
        self.fix_button.setEnabled(False)
        bottom_row.addWidget(self.fix_button)

        self.export_button = QtWidgets.QPushButton("Exporter le rapport...")
        bottom_row.addWidget(self.export_button)
        main_layout.addLayout(bottom_row)

        hint = QtWidgets.QLabel("Double-cliquer une ligne pour sélectionner les objets dans la scène.")
        hint.setStyleSheet("color: gray; font-style: italic;")
        main_layout.addWidget(hint)

    def _build_scope_row(self):
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Portée :"))
        self.scope_combo = QtWidgets.QComboBox()
        self.scope_combo.addItem("Sélection si non vide, sinon toute la scène", "auto")
        self.scope_combo.addItem("Sélection uniquement", "selection")
        self.scope_combo.addItem("Toute la scène", "scene")
        row.addWidget(self.scope_combo)
        row.addStretch(1)
        return row

    def _build_checks_group(self):
        group = QtWidgets.QGroupBox("Checks à exécuter")
        grid = QtWidgets.QGridLayout(group)
        for i, (key, label, _func) in enumerate(qc_checks.CHECKS):
            box = QtWidgets.QCheckBox(label)
            box.setChecked(True)
            self._check_boxes[key] = box
            grid.addWidget(box, i // 2, i % 2)
        return group

    def _connect_signals(self):
        self.run_button.clicked.connect(self.run_checks)
        self.export_button.clicked.connect(self.export_report)
        self.fix_button.clicked.connect(self.apply_fix)
        self.results_tree.itemDoubleClicked.connect(self._select_from_item)
        self.results_tree.itemSelectionChanged.connect(self._update_fix_button)

    # -- Behaviour -----------------------------------------------------------

    def _enabled_keys(self):
        return {key for key, box in self._check_boxes.items() if box.isChecked()}

    def run_checks(self):
        scope = self.scope_combo.currentData()
        meshes = qc_checks.get_target_meshes(scope)

        self.results_tree.clear()

        if not meshes:
            self.summary_label.setText("Aucune géométrie trouvée pour cette portée.")
            self._results = []
            return

        self._results = qc_checks.run_checks(meshes, self._enabled_keys())
        self._populate_tree(self._results)
        self._update_summary(len(meshes))

    def _populate_tree(self, results):
        for key_label, result in zip(self._checked_keys_labels(), results):
            key, _label = key_label
            top_item = QtWidgets.QTreeWidgetItem([result.name, STATUS_LABELS[result.status], result.message])
            self._colorize(top_item, result.status)
            top_item.setData(0, QtCore.Qt.UserRole, key)
            top_item.setData(0, QtCore.Qt.UserRole + 1, result.flat_targets())

            for detail, target in zip(result.items, result.targets):
                row_targets = list(target) if isinstance(target, (list, tuple)) else [target]
                child = QtWidgets.QTreeWidgetItem(["", "", detail])
                child.setData(0, QtCore.Qt.UserRole + 1, row_targets)
                top_item.addChild(child)

            self.results_tree.addTopLevelItem(top_item)
            top_item.setExpanded(result.status != "pass")

    def _checked_keys_labels(self):
        return [(key, label) for key, label, _func in qc_checks.CHECKS if key in self._enabled_keys()]

    def _colorize(self, item, status):
        color = STATUS_COLORS[status]
        item.setForeground(1, QtGui.QBrush(color))
        font = item.font(1)
        font.setBold(True)
        item.setFont(1, font)

    def _update_summary(self, mesh_count):
        failed = sum(1 for r in self._results if r.status == "fail")
        warned = sum(1 for r in self._results if r.status == "warning")
        passed = sum(1 for r in self._results if r.status == "pass")

        if failed:
            verdict = "PUBLISH BLOQUÉ"
        elif warned:
            verdict = "PUBLISH POSSIBLE - à vérifier"
        else:
            verdict = "PUBLISH OK"

        self.summary_label.setText(
            "{} sur {} objets - {} OK / {} à vérifier / {} échec(s)".format(
                verdict, mesh_count, passed, warned, failed
            )
        )

    def _select_from_item(self, item, _column):
        targets = item.data(0, QtCore.Qt.UserRole + 1)
        if targets:
            cmds.select(targets, replace=True)

    def _update_fix_button(self):
        item = self._selected_fixable_item()
        if item is None:
            self.fix_button.setEnabled(False)
            self.fix_button.setText("Corriger la sélection")
            return
        key = self._top_level_key(item)
        self.fix_button.setEnabled(True)
        self.fix_button.setText(FIX_LABELS[key])

    def _selected_fixable_item(self):
        items = self.results_tree.selectedItems()
        if not items:
            return None
        item = items[0]
        key = self._top_level_key(item)
        if key in FIXES:
            return item
        return None

    def _top_level_key(self, item):
        node = item
        while node.parent() is not None:
            node = node.parent()
        return node.data(0, QtCore.Qt.UserRole)

    def apply_fix(self):
        item = self._selected_fixable_item()
        if item is None:
            return
        top_item = item
        while top_item.parent() is not None:
            top_item = top_item.parent()
        key = top_item.data(0, QtCore.Qt.UserRole)
        targets = item.data(0, QtCore.Qt.UserRole + 1) or top_item.data(0, QtCore.Qt.UserRole + 1)

        if not targets:
            return

        FIXES[key](targets)
        self.run_checks()

    def export_report(self):
        if not self._results:
            QtWidgets.QMessageBox.information(self, "Geometry QC", "Lancez un check avant d'exporter.")
            return

        path, _filter = QtWidgets.QFileDialog.getSaveFileName(
            self, "Exporter le rapport QC", "geometry_qc_report.txt", "Text (*.txt)"
        )
        if not path:
            return

        lines = ["Geometry QC report", "=" * 40, ""]
        for result in self._results:
            lines.append("[{}] {} - {}".format(STATUS_LABELS[result.status], result.name, result.message))
            for detail in result.items:
                lines.append("    - {}".format(detail))
            lines.append("")

        with open(path, "w") as report_file:
            report_file.write("\n".join(lines))

        self.summary_label.setText("Rapport exporté : {}".format(path))
