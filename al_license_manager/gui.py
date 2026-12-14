"""Developer-only desktop GUI application for AL License Manager (PySide6)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .history import default_history_path, default_vault_path, load_history, record_issue
from .keystore import (
    VaultError,
    create_vault,
    export_public_key,
    format_machine_id,
    read_public_key_pem,
    rotate_passphrase,
    unlock_private_key,
)
from .signer import (
    ALL_BUSINESS_MODES,
    ALL_MODULES,
    FEATURE_BUNDLES,
    LICENSE_PLANS,
    decode_and_verify,
    renew_license,
    sign_license,
    transfer_license,
)


class PassphraseDialog(QDialog):
    def __init__(self, title: str, prompt: str, *, confirm: bool = False, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(380)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(prompt))
        form = QFormLayout()
        self.p1 = QLineEdit()
        self.p1.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Passphrase", self.p1)
        self.p2: Optional[QLineEdit] = None
        if confirm:
            self.p2 = QLineEdit()
            self.p2.setEchoMode(QLineEdit.EchoMode.Password)
            form.addRow("Confirm", self.p2)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_passphrase(self) -> str:
        if self.p2 is not None and self.p1.text() != self.p2.text():
            raise VaultError("Passphrases do not match.")
        return self.p1.text()


class LicenseManagerWindow(QMainWindow):
    def __init__(
        self,
        vault_path: Optional[Path] = None,
        history_path: Optional[Path] = None,
    ):
        super().__init__()
        self.vault_path = Path(vault_path or default_vault_path())
        self.history_path = Path(history_path or default_history_path())
        self._private_key = None
        self._public_pem = ""
        self._last_issued: Optional[dict] = None

        self.setWindowTitle("AL License Manager · Offline Ed25519 Authority")
        self.resize(1120, 760)

        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(10)

        # Vault status bar
        vault_box = QGroupBox("Developer Signing Vault (Encrypted Ed25519 Private Key)")
        vault_row = QHBoxLayout(vault_box)
        self.vault_status_lbl = QLabel()
        self.btn_init_vault = QPushButton("Create Vault")
        self.btn_unlock_vault = QPushButton("Unlock Vault")
        self.btn_export_pub = QPushButton("Export Public PEM")
        self.btn_rotate_pw = QPushButton("Change Passphrase")
        self.btn_lock_vault = QPushButton("Lock")
        for b in (self.btn_init_vault, self.btn_unlock_vault, self.btn_export_pub, self.btn_rotate_pw, self.btn_lock_vault):
            vault_row.addWidget(b)
        vault_row.insertWidget(0, self.vault_status_lbl, 1)
        outer.addWidget(vault_box)

        self.tabs = QTabWidget()
        outer.addWidget(self.tabs, 1)

        self._build_issue_tab()
        self._build_renew_transfer_tab()
        self._build_history_tab()

        # Output pane shared across Issue / Renew / Transfer
        out_box = QGroupBox("Generated License Key (AL1-...) & Offline File (.alposlic)")
        out_layout = QVBoxLayout(out_box)
        self.out_key = QTextEdit()
        self.out_key.setReadOnly(True)
        self.out_key.setMaximumHeight(86)
        self.out_key.setPlaceholderText("Unlock the developer vault and click Generate License to issue a signed key...")
        out_layout.addWidget(self.out_key)
        out_actions = QHBoxLayout()
        self.out_meta = QLabel("No license generated in this session.")
        self.btn_copy_key = QPushButton("Copy Key")
        self.btn_save_file = QPushButton("Save .alposlic File...")
        self.btn_copy_key.setEnabled(False)
        self.btn_save_file.setEnabled(False)
        out_actions.addWidget(self.out_meta, 1)
        out_actions.addWidget(self.btn_copy_key)
        out_actions.addWidget(self.btn_save_file)
        out_layout.addLayout(out_actions)
        outer.addWidget(out_box)

        self.btn_init_vault.clicked.connect(self._create_vault)
        self.btn_unlock_vault.clicked.connect(self._unlock_vault)
        self.btn_export_pub.clicked.connect(self._export_public_pem)
        self.btn_rotate_pw.clicked.connect(self._rotate_passphrase)
        self.btn_lock_vault.clicked.connect(self._lock_vault)
        self.btn_copy_key.clicked.connect(self._copy_output_key)
        self.btn_save_file.clicked.connect(self._save_output_file)

        self._refresh_vault_ui()
        self._refresh_history()

    def _build_issue_tab(self) -> None:
        tab = QWidget()
        layout = QHBoxLayout(tab)

        left = QGroupBox("Customer, Machine & Validity")
        form = QFormLayout(left)
        self.in_machine = QLineEdit()
        self.in_machine.setPlaceholderText("e.g. 4B57-DBE9-D4B7-9D17-CF90-116F")
        self.in_customer = QLineEdit()
        self.in_customer.setPlaceholderText("Shop / Business Legal Name *")
        self.in_phone = QLineEdit()
        self.in_email = QLineEdit()
        self.in_shop_code = QLineEdit()
        self.in_plan = QComboBox()
        for key, info in LICENSE_PLANS.items():
            self.in_plan.addItem(info["label"], key)
        self.in_plan.setCurrentIndex(2)  # Annual default
        self.in_days = QSpinBox()
        self.in_days.setRange(1, 3650)
        self.in_days.setValue(365)
        self.in_terminals = QSpinBox()
        self.in_terminals.setRange(1, 500)
        self.in_terminals.setValue(1)
        self.in_notes = QLineEdit()

        form.addRow("Machine ID *", self.in_machine)
        form.addRow("Customer / Shop *", self.in_customer)
        form.addRow("Phone", self.in_phone)
        form.addRow("Email", self.in_email)
        form.addRow("Shop Code", self.in_shop_code)
        form.addRow("Plan", self.in_plan)
        form.addRow("Valid Days", self.in_days)
        form.addRow("Terminal Limit", self.in_terminals)
        form.addRow("Notes", self.in_notes)

        self.in_plan.currentIndexChanged.connect(self._on_plan_changed)
        layout.addWidget(left, 1)

        right = QGroupBox("Allowed Business Modes & Modules")
        rlayout = QVBoxLayout(right)
        self.chk_all_modes = QCheckBox("Allow All Business Modes")
        self.chk_all_modes.setChecked(True)
        rlayout.addWidget(self.chk_all_modes)

        self.mode_checks: dict[str, QCheckBox] = {}
        modes_grid = QHBoxLayout()
        col1, col2 = QVBoxLayout(), QVBoxLayout()
        for idx, mode in enumerate(ALL_BUSINESS_MODES):
            cb = QCheckBox(mode.replace("_", " ").title())
            cb.setChecked(True)
            cb.setEnabled(False)
            self.mode_checks[mode] = cb
            (col1 if idx % 2 == 0 else col2).addWidget(cb)
        modes_grid.addLayout(col1)
        modes_grid.addLayout(col2)
        rlayout.addLayout(modes_grid)
        self.chk_all_modes.toggled.connect(self._on_all_modes_toggled)

        rlayout.addWidget(QLabel("Quick Feature Purchase Bundle:"))
        bundle_row = QHBoxLayout()
        for bkey, binfo in FEATURE_BUNDLES.items():
            b_btn = QPushButton(binfo["label"])
            b_btn.clicked.connect(lambda _chk=False, k=bkey: self._apply_feature_bundle(k))
            bundle_row.addWidget(b_btn)
        rlayout.addLayout(bundle_row)

        rlayout.addWidget(QLabel("Enabled Paid Modules & Add-ons (Select exact bought features):"))
        self.module_checks: dict[str, QCheckBox] = {}
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        mod_container = QWidget()
        mod_grid = QHBoxLayout(mod_container)
        mcols = [QVBoxLayout(), QVBoxLayout(), QVBoxLayout()]
        for idx, mod in enumerate(ALL_MODULES):
            cb = QCheckBox(mod.replace("_", " ").title())
            cb.setChecked(True)
            self.module_checks[mod] = cb
            mcols[idx % 3].addWidget(cb)
        for mc in mcols:
            mc.addStretch(1)
            mod_grid.addLayout(mc)
        scroll.setWidget(mod_container)
        rlayout.addWidget(scroll, 1)

        self.btn_generate = QPushButton("Generate Signed Offline License")
        self.btn_generate.setMinimumHeight(36)
        self.btn_generate.clicked.connect(self._generate_license)
        rlayout.addWidget(self.btn_generate)
        layout.addWidget(right, 1)

        self.tabs.addTab(tab, "Issue License")

    def _build_renew_transfer_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(QLabel("Paste an existing AL1- activation key or open a .alposlic file to Renew or Transfer machine:"))
        top_row = QHBoxLayout()
        self.rt_input = QTextEdit()
        self.rt_input.setMaximumHeight(96)
        btn_load_rt = QPushButton("Load .alposlic...")
        btn_load_rt.clicked.connect(self._load_rt_file)
        top_row.addWidget(self.rt_input, 1)
        top_row.addWidget(btn_load_rt)
        layout.addLayout(top_row)

        actions_row = QHBoxLayout()
        renew_box = QGroupBox("Renew License")
        rform = QFormLayout(renew_box)
        self.rt_plan = QComboBox()
        for k, info in LICENSE_PLANS.items():
            self.rt_plan.addItem(info["label"], k)
        self.rt_plan.setCurrentIndex(2)
        self.rt_days = QSpinBox()
        self.rt_days.setRange(1, 3650)
        self.rt_days.setValue(365)
        self.rt_terminals = QSpinBox()
        self.rt_terminals.setRange(1, 500)
        self.rt_terminals.setValue(1)
        btn_renew = QPushButton("Issue Renewal License")
        btn_renew.clicked.connect(self._renew_license)
        rform.addRow("Plan", self.rt_plan)
        rform.addRow("Days", self.rt_days)
        rform.addRow("Terminals", self.rt_terminals)
        rform.addRow(btn_renew)
        actions_row.addWidget(renew_box)

        trans_box = QGroupBox("Machine Transfer")
        tform = QFormLayout(trans_box)
        self.tr_machine = QLineEdit()
        self.tr_machine.setPlaceholderText("New target Machine ID")
        self.tr_days = QSpinBox()
        self.tr_days.setRange(0, 3650)
        self.tr_days.setValue(0)
        self.tr_days.setSpecialValueText("Keep remaining days")
        btn_transfer = QPushButton("Transfer to New Machine")
        btn_transfer.clicked.connect(self._transfer_license)
        tform.addRow("New Machine ID *", self.tr_machine)
        tform.addRow("Override Days", self.tr_days)
        tform.addRow(btn_transfer)
        actions_row.addWidget(trans_box)
        layout.addLayout(actions_row)
        layout.addStretch(1)
        self.tabs.addTab(tab, "Renew / Transfer")

    def _build_history_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        bar = QHBoxLayout()
        self.hist_search = QLineEdit()
        self.hist_search.setPlaceholderText("Filter history by customer, license ID, or machine ID...")
        self.hist_search.textChanged.connect(self._refresh_history)
        btn_refresh = QPushButton("Refresh")
        btn_refresh.clicked.connect(self._refresh_history)
        bar.addWidget(self.hist_search, 1)
        bar.addWidget(btn_refresh)
        layout.addLayout(bar)

        self.hist_table = QTableWidget(0, 7)
        self.hist_table.setHorizontalHeaderLabels(
            ["Date", "Action", "License ID", "Customer", "Machine ID", "Plan / Expiry", "Terminals"]
        )
        self.hist_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.hist_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.hist_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.hist_table.cellDoubleClicked.connect(self._load_history_row)
        layout.addWidget(self.hist_table, 1)
        self.tabs.addTab(tab, "Issued History")

    def _on_plan_changed(self) -> None:
        plan = self.in_plan.currentData()
        days = LICENSE_PLANS[plan]["days"]
        if days is None:
            self.in_days.setEnabled(False)
        else:
            self.in_days.setEnabled(True)
            self.in_days.setValue(days)

    def _on_all_modes_toggled(self, checked: bool) -> None:
        for cb in self.mode_checks.values():
            cb.setEnabled(not checked)
            if checked:
                cb.setChecked(True)

    def _apply_feature_bundle(self, bundle_key: str) -> None:
        bundle = FEATURE_BUNDLES.get(bundle_key)
        if not bundle:
            return
        modes = bundle["modes"]
        if "all" in modes:
            self.chk_all_modes.setChecked(True)
        else:
            self.chk_all_modes.setChecked(False)
            for m, cb in self.mode_checks.items():
                cb.setEnabled(True)
                cb.setChecked(m in modes)
        allowed_mods = set(bundle["modules"])
        for mod, cb in self.module_checks.items():
            cb.setChecked(mod in allowed_mods)

    def _refresh_vault_ui(self) -> None:
        exists = self.vault_path.exists()
        unlocked = self._private_key is not None
        if not exists:
            self.vault_status_lbl.setText(f"No developer vault found ({self.vault_path}). Click Create Vault.")
        elif unlocked:
            self.vault_status_lbl.setText(f"UNLOCKED · Ready to sign offline licenses ({self.vault_path})")
        else:
            self.vault_status_lbl.setText(f"LOCKED · Vault protected at rest ({self.vault_path})")
        self.btn_unlock_vault.setEnabled(exists and not unlocked)
        self.btn_export_pub.setEnabled(exists)
        self.btn_rotate_pw.setEnabled(exists)
        self.btn_lock_vault.setEnabled(unlocked)

    def _create_vault(self) -> None:
        dlg = PassphraseDialog("Create Encrypted Developer Vault", "Set a strong passphrase (min 8 chars) to encrypt the Ed25519 private signing key:", confirm=True, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            pw = dlg.get_passphrase()
            create_vault(self.vault_path, pw, overwrite=False)
            self._private_key, self._public_pem = unlock_private_key(self.vault_path, pw)
            QMessageBox.information(self, "Vault Created", f"Encrypted Ed25519 vault saved to:\n{self.vault_path}\n\nRemember to export the Public PEM into al_pos_erp/apps/licensing/keys/al_public_key.pem.")
        except VaultError as exc:
            QMessageBox.warning(self, "Vault Error", str(exc))
        self._refresh_vault_ui()

    def _unlock_vault(self) -> None:
        pw, ok = QInputDialog.getText(self, "Unlock Developer Vault", "Enter developer vault passphrase:", QLineEdit.EchoMode.Password)
        if not ok:
            return
        try:
            self._private_key, self._public_pem = unlock_private_key(self.vault_path, pw)
        except VaultError as exc:
            QMessageBox.critical(self, "Unlock Failed", str(exc))
        self._refresh_vault_ui()

    def _lock_vault(self) -> None:
        self._private_key = None
        self._refresh_vault_ui()

    def _export_public_pem(self) -> None:
        default_dest = str(Path(__file__).resolve().parents[1] / "al_pos_erp" / "apps" / "licensing" / "keys" / "al_public_key.pem")
        dest, _ = QFileDialog.getSaveFileName(self, "Export Public Verification Key PEM", default_dest, "PEM Files (*.pem)")
        if not dest:
            return
        try:
            export_public_key(self.vault_path, Path(dest))
            QMessageBox.information(self, "Exported", f"Public verification key saved to:\n{dest}")
        except VaultError as exc:
            QMessageBox.warning(self, "Export Failed", str(exc))

    def _rotate_passphrase(self) -> None:
        old_pw, ok = QInputDialog.getText(self, "Current Passphrase", "Enter current vault passphrase:", QLineEdit.EchoMode.Password)
        if not ok:
            return
        dlg = PassphraseDialog("New Passphrase", "Choose a new passphrase (min 8 chars):", confirm=True, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            rotate_passphrase(self.vault_path, old_pw, dlg.get_passphrase())
            QMessageBox.information(self, "Passphrase Changed", "Encrypted signing vault re-encrypted successfully.")
        except VaultError as exc:
            QMessageBox.critical(self, "Error", str(exc))

    def _require_unlocked(self) -> bool:
        if self._private_key is None:
            self._unlock_vault()
        return self._private_key is not None

    def _set_output(self, issued: dict, action: str) -> None:
        self._last_issued = issued
        record_issue(self.history_path, issued, action=action)
        self.out_key.setPlainText(issued["activation_key"])
        p = issued["payload"]
        exp = p["expiry_date"] or "Lifetime"
        self.out_meta.setText(f"{p['license_id']} · {p['customer']['name']} · {format_machine_id(p['machine_id'])} · Expiry: {exp}")
        self.btn_copy_key.setEnabled(True)
        self.btn_save_file.setEnabled(True)
        self._refresh_history()

    def _generate_license(self) -> None:
        if not self._require_unlocked():
            return
        modes = ["all"] if self.chk_all_modes.isChecked() else [m for m, cb in self.mode_checks.items() if cb.isChecked()]
        modules = [m for m, cb in self.module_checks.items() if cb.isChecked()]
        plan = self.in_plan.currentData()
        try:
            issued = sign_license(
                self._private_key,
                machine_id=self.in_machine.text(),
                customer_name=self.in_customer.text(),
                customer_phone=self.in_phone.text(),
                customer_email=self.in_email.text(),
                shop_code=self.in_shop_code.text(),
                plan=plan,
                valid_days=None if plan == "lifetime" else self.in_days.value(),
                allowed_modes=modes,
                enabled_modules=modules,
                terminal_limit=self.in_terminals.value(),
                notes=self.in_notes.text(),
            )
            self._set_output(issued, "issue")
        except VaultError as exc:
            QMessageBox.warning(self, "Validation Error", str(exc))

    def _load_rt_file(self) -> None:
        fn, _ = QFileDialog.getOpenFileName(self, "Open License File", "", "AL License (*.alposlic *.json);;All Files (*)")
        if fn:
            self.rt_input.setPlainText(Path(fn).read_text(encoding="utf-8"))

    def _renew_license(self) -> None:
        if not self._require_unlocked():
            return
        try:
            pem = self._public_pem or read_public_key_pem(self.vault_path)
            prev = decode_and_verify(self.rt_input.toPlainText(), pem)
            plan = self.rt_plan.currentData()
            issued = renew_license(
                self._private_key,
                prev,
                plan=plan,
                valid_days=None if plan == "lifetime" else self.rt_days.value(),
                terminal_limit=self.rt_terminals.value(),
            )
            self._set_output(issued, "renew")
        except VaultError as exc:
            QMessageBox.warning(self, "Renewal Error", str(exc))

    def _transfer_license(self) -> None:
        if not self._require_unlocked():
            return
        try:
            pem = self._public_pem or read_public_key_pem(self.vault_path)
            prev = decode_and_verify(self.rt_input.toPlainText(), pem)
            days = self.tr_days.value() or None
            issued = transfer_license(self._private_key, prev, new_machine_id=self.tr_machine.text(), valid_days=days)
            self._set_output(issued, "transfer")
        except VaultError as exc:
            QMessageBox.warning(self, "Transfer Error", str(exc))

    def _copy_output_key(self) -> None:
        QApplication.clipboard().setText(self.out_key.toPlainText())
        self.out_meta.setText(self.out_meta.text() + " (Copied!)")

    def _save_output_file(self) -> None:
        if not self._last_issued:
            return
        lid = self._last_issued["payload"]["license_id"]
        fn, _ = QFileDialog.getSaveFileName(self, "Save License File", f"{lid}.alposlic", "AL License (*.alposlic)")
        if fn:
            Path(fn).write_text(json.dumps(self._last_issued["license_document"], indent=2), encoding="utf-8")

    def _refresh_history(self) -> None:
        items = load_history(self.history_path)
        q = (self.hist_search.text() if hasattr(self, "hist_search") else "").strip().lower()
        filtered = [
            it for it in items
            if not q or q in json.dumps(it).lower()
        ]
        self.hist_table.setRowCount(len(filtered))
        for r, item in enumerate(filtered):
            cust = item.get("customer", {})
            exp = item.get("expiry_date") or "Lifetime"
            vals = [
                (item.get("recorded_at") or "")[:19].replace("T", " "),
                str(item.get("action", "issue")).upper(),
                str(item.get("license_id", "")),
                str(cust.get("name", "")),
                str(item.get("machine_id", "")),
                f"{item.get('plan')} ({exp})",
                str(item.get("terminal_limit", 1)),
            ]
            for c, v in enumerate(vals):
                cell = QTableWidgetItem(v)
                cell.setData(Qt.ItemDataRole.UserRole, item)
                self.hist_table.setItem(r, c, cell)

    def _load_history_row(self, row: int, _col: int) -> None:
        item = self.hist_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        if item and item.get("activation_key"):
            self.rt_input.setPlainText(item["activation_key"])
            self.tabs.setCurrentIndex(1)


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    win = LicenseManagerWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
