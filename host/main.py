"""
VM Manager — Windows GUI host application.
Communicates with Ubuntu NUC via SSH (Paramiko, key-based auth only).
"""
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from PyQt5.QtCore import QThread, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont
from PyQt5.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
    QFormLayout,
    QFrame,
    QInputDialog,
    QListWidget,
    QListWidgetItem,
    QDialog,
    QDialogButtonBox,
)

import config as cfg
from ssh_client import SSHClient

# ── Catppuccin Mocha dark palette ─────────────────────────────────────────────
STYLE = """
QMainWindow, QWidget {
    background-color: #1e1e2e;
    color: #cdd6f4;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 10pt;
}
QGroupBox {
    border: 1px solid #45475a;
    border-radius: 6px;
    margin-top: 12px;
    padding-top: 8px;
    color: #89b4fa;
    font-weight: bold;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
}
QLineEdit, QSpinBox, QComboBox {
    background-color: #313244;
    border: 1px solid #45475a;
    border-radius: 4px;
    padding: 4px 8px;
    color: #cdd6f4;
    min-height: 22px;
}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {
    border-color: #89b4fa;
}
QComboBox::drop-down { border: none; }
QComboBox QAbstractItemView {
    background-color: #313244;
    color: #cdd6f4;
    selection-background-color: #45475a;
}
QPushButton {
    background-color: #313244;
    border: 1px solid #45475a;
    border-radius: 4px;
    padding: 5px 12px;
    color: #cdd6f4;
    min-height: 26px;
}
QPushButton:hover  { background-color: #45475a; }
QPushButton:pressed { background-color: #585b70; }
QPushButton:disabled { color: #585b70; border-color: #313244; }
QPushButton#btn_create {
    background-color: #a6e3a1;
    color: #1e1e2e;
    font-weight: bold;
    border: none;
}
QPushButton#btn_create:hover  { background-color: #94e2d5; }
QPushButton#btn_connect {
    background-color: #89b4fa;
    color: #1e1e2e;
    font-weight: bold;
    border: none;
}
QPushButton#btn_connect:hover { background-color: #74c7ec; }
QPushButton#btn_start  { color: #a6e3a1; border-color: #a6e3a1; }
QPushButton#btn_stop   { color: #fab387; border-color: #fab387; }
QPushButton#btn_force  { color: #f38ba8; border-color: #f38ba8; }
QPushButton#btn_delete { color: #f38ba8; border-color: #f38ba8; }
QTableWidget {
    background-color: #181825;
    border: 1px solid #45475a;
    border-radius: 4px;
    gridline-color: #313244;
    alternate-background-color: #1e1e2e;
}
QTableWidget::item { padding: 4px 8px; }
QTableWidget::item:selected {
    background-color: #313244;
    color: #cdd6f4;
}
QHeaderView::section {
    background-color: #313244;
    color: #89b4fa;
    border: none;
    border-right: 1px solid #45475a;
    padding: 6px 8px;
    font-weight: bold;
}
QTextEdit {
    background-color: #181825;
    border: 1px solid #45475a;
    border-radius: 4px;
    color: #a6e3a1;
    font-family: "Consolas", "Courier New", monospace;
    font-size: 9pt;
}
QScrollBar:vertical {
    background: #181825;
    width: 8px;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #45475a;
    border-radius: 4px;
    min-height: 20px;
}
QScrollBar::handle:vertical:hover { background: #585b70; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QStatusBar {
    background-color: #181825;
    color: #6c7086;
    border-top: 1px solid #45475a;
    font-size: 9pt;
}
QLabel#lbl_status_ok  { color: #a6e3a1; font-weight: bold; }
QLabel#lbl_status_err { color: #f38ba8; font-weight: bold; }
QSplitter::handle { background-color: #45475a; }
QFrame#sep { background-color: #45475a; }
"""

STATUS_COLORS = {"running": "#a6e3a1", "stopped": "#f38ba8", "unknown": "#fab387"}


# ── Worker thread ──────────────────────────────────────────────────────────────

class Worker(QThread):
    done = pyqtSignal(object, str)   # (result_dict, tag)

    def __init__(self, func: Callable, tag: str, *args, **kwargs):
        super().__init__()
        self._func = func
        self._tag = tag
        self._args = args
        self._kwargs = kwargs

    def run(self) -> None:
        try:
            result = self._func(*self._args, **self._kwargs)
        except Exception as e:
            result = {"error": str(e)}
        self.done.emit(result, self._tag)


# ── Favorites dialog ───────────────────────────────────────────────────────────

class FavoritesDialog(QDialog):
    load_requested = pyqtSignal(dict)

    def __init__(self, app_config: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Favorite Configurations")
        self.setMinimumWidth(400)
        self._app_config = app_config

        layout = QVBoxLayout(self)
        self._list = QListWidget()
        layout.addWidget(self._list)

        btn_row = QHBoxLayout()
        btn_load = QPushButton("Load Selected")
        btn_del  = QPushButton("Delete Selected")
        btn_close = QPushButton("Close")
        btn_row.addWidget(btn_load)
        btn_row.addWidget(btn_del)
        btn_row.addStretch()
        btn_row.addWidget(btn_close)
        layout.addLayout(btn_row)

        self._populate()
        btn_load.clicked.connect(self._load)
        btn_del.clicked.connect(self._delete)
        btn_close.clicked.connect(self.accept)

    def _populate(self) -> None:
        self._list.clear()
        for fav in self._app_config.get("favorites", []):
            item = QListWidgetItem(
                f"{fav['name']}  —  {fav.get('template','?')} | "
                f"{fav.get('cpu','?')} vCPU | {fav.get('ram','?')} MB | "
                f"{fav.get('disk','?')} GB | {fav.get('network','?')}"
            )
            item.setData(Qt.UserRole, fav)
            self._list.addItem(item)

    def _load(self) -> None:
        item = self._list.currentItem()
        if item:
            self.load_requested.emit(item.data(Qt.UserRole))
            self.accept()

    def _delete(self) -> None:
        item = self._list.currentItem()
        if item:
            fav = item.data(Qt.UserRole)
            cfg.remove_favorite(self._app_config, fav["name"])
            cfg.save(self._app_config)
            self._populate()


# ── Main window ────────────────────────────────────────────────────────────────

class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("VM Manager")
        self.setMinimumSize(1150, 720)

        self._app_config = cfg.load()
        self._ssh = SSHClient()
        self._workers: list[Worker] = []
        self._current_profile: dict = {}

        self._build_ui()
        self._apply_style()
        self._populate_profile_combo()
        self._set_connected(False)

        # Auto-refresh VM list every 30 s when connected
        self._refresh_timer = QTimer(self)
        self._refresh_timer.timeout.connect(self._refresh_vms)
        self._refresh_timer.setInterval(30_000)

    # ── UI construction ────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(8, 8, 8, 8)
        root_layout.setSpacing(8)

        # Left panel (fixed 290px)
        left = QWidget()
        left.setFixedWidth(290)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(6)
        left_layout.addWidget(self._build_connection_panel())
        left_layout.addWidget(self._build_create_panel())
        left_layout.addStretch()
        root_layout.addWidget(left)

        # Right panel (stretches)
        right_splitter = QSplitter(Qt.Vertical)
        right_splitter.addWidget(self._build_vm_list_panel())
        right_splitter.addWidget(self._build_log_panel())
        right_splitter.setStretchFactor(0, 6)
        right_splitter.setStretchFactor(1, 4)
        root_layout.addWidget(right_splitter, 1)

        self._status_bar = QStatusBar()
        self.setStatusBar(self._status_bar)
        self._status_bar.showMessage("Disconnected")

    def _build_connection_panel(self) -> QGroupBox:
        box = QGroupBox("Connection")
        layout = QVBoxLayout(box)
        layout.setSpacing(4)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.setSpacing(4)

        self._cmb_profile = QComboBox()
        self._cmb_profile.currentTextChanged.connect(self._on_profile_selected)
        form.addRow("Profile:", self._cmb_profile)

        self._txt_host = QLineEdit()
        self._txt_host.setPlaceholderText("192.168.1.100")
        form.addRow("Host:", self._txt_host)

        self._spn_port = QSpinBox()
        self._spn_port.setRange(1, 65535)
        self._spn_port.setValue(22)
        form.addRow("Port:", self._spn_port)

        self._txt_user = QLineEdit()
        self._txt_user.setPlaceholderText("vmuser")
        form.addRow("Username:", self._txt_user)

        key_row = QHBoxLayout()
        self._txt_key = QLineEdit()
        self._txt_key.setPlaceholderText("~/.ssh/id_rsa")
        btn_browse_key = QPushButton("...")
        btn_browse_key.setFixedWidth(28)
        btn_browse_key.clicked.connect(self._browse_key)
        key_row.addWidget(self._txt_key)
        key_row.addWidget(btn_browse_key)
        form.addRow("SSH Key:", key_row)

        self._txt_script = QLineEdit()
        self._txt_script.setPlaceholderText("/opt/vm_manager/vm_manager.py")
        form.addRow("Script:", self._txt_script)

        layout.addLayout(form)

        btn_row = QHBoxLayout()
        self._btn_connect = QPushButton("Connect")
        self._btn_connect.setObjectName("btn_connect")
        self._btn_connect.clicked.connect(self._toggle_connect)

        btn_save_profile = QPushButton("Save Profile")
        btn_save_profile.clicked.connect(self._save_profile)

        btn_row.addWidget(self._btn_connect)
        btn_row.addWidget(btn_save_profile)
        layout.addLayout(btn_row)

        self._lbl_conn_status = QLabel("● Disconnected")
        self._lbl_conn_status.setObjectName("lbl_status_err")
        self._lbl_conn_status.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._lbl_conn_status)

        return box

    def _build_create_panel(self) -> QGroupBox:
        box = QGroupBox("Create VM")
        layout = QVBoxLayout(box)
        layout.setSpacing(4)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.setSpacing(4)

        self._txt_vm_name = QLineEdit()
        self._txt_vm_name.setPlaceholderText("my-ubuntu-vm")
        form.addRow("Name:", self._txt_vm_name)

        self._cmb_template = QComboBox()
        self._cmb_template.addItems(["Ubuntu", "Fedora", "Windows"])
        form.addRow("Template:", self._cmb_template)

        self._spn_cpu = QSpinBox()
        self._spn_cpu.setRange(1, 64)
        self._spn_cpu.setValue(2)
        form.addRow("CPU Cores:", self._spn_cpu)

        self._spn_ram = QSpinBox()
        self._spn_ram.setRange(512, 131072)
        self._spn_ram.setSingleStep(512)
        self._spn_ram.setValue(4096)
        self._spn_ram.setSuffix(" MB")
        form.addRow("RAM:", self._spn_ram)

        self._spn_disk = QSpinBox()
        self._spn_disk.setRange(10, 4096)
        self._spn_disk.setValue(50)
        self._spn_disk.setSuffix(" GB")
        form.addRow("Disk:", self._spn_disk)

        self._cmb_network = QComboBox()
        self._cmb_network.addItems(["NAT", "Bridged"])
        self._cmb_network.setToolTip(
            "NAT: VM shares the NUC's IP.\n"
            "Bridged: VM appears as its own device on the LAN."
        )
        form.addRow("Network:", self._cmb_network)

        layout.addLayout(form)

        self._btn_create = QPushButton("Create VM")
        self._btn_create.setObjectName("btn_create")
        self._btn_create.clicked.connect(self._create_vm)
        layout.addWidget(self._btn_create)

        fav_row = QHBoxLayout()
        btn_save_fav = QPushButton("Save Favorite")
        btn_load_fav = QPushButton("Load Favorite")
        btn_save_fav.clicked.connect(self._save_favorite)
        btn_load_fav.clicked.connect(self._load_favorite)
        fav_row.addWidget(btn_save_fav)
        fav_row.addWidget(btn_load_fav)
        layout.addLayout(fav_row)

        return box

    def _build_vm_list_panel(self) -> QGroupBox:
        box = QGroupBox("Virtual Machines")
        layout = QVBoxLayout(box)
        layout.setSpacing(4)

        self._tbl_vms = QTableWidget()
        self._tbl_vms.setColumnCount(7)
        self._tbl_vms.setHorizontalHeaderLabels(
            ["Name", "Template", "CPU", "RAM (MB)", "Disk (GB)", "Network", "Status"]
        )
        self._tbl_vms.setSelectionBehavior(QTableWidget.SelectRows)
        self._tbl_vms.setEditTriggers(QTableWidget.NoEditTriggers)
        self._tbl_vms.setAlternatingRowColors(True)
        self._tbl_vms.verticalHeader().setVisible(False)
        hdr = self._tbl_vms.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        for col in range(1, 7):
            hdr.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        layout.addWidget(self._tbl_vms)

        btn_row = QHBoxLayout()

        self._btn_start = QPushButton("Start")
        self._btn_start.setObjectName("btn_start")
        self._btn_start.clicked.connect(self._start_vm)

        self._btn_stop = QPushButton("Stop")
        self._btn_stop.setObjectName("btn_stop")
        self._btn_stop.clicked.connect(lambda: self._stop_vm(force=False))

        self._btn_force = QPushButton("Force Stop")
        self._btn_force.setObjectName("btn_force")
        self._btn_force.clicked.connect(lambda: self._stop_vm(force=True))

        self._btn_delete = QPushButton("Delete")
        self._btn_delete.setObjectName("btn_delete")
        self._btn_delete.clicked.connect(self._delete_vm)

        self._btn_refresh = QPushButton("Refresh")
        self._btn_refresh.clicked.connect(self._refresh_vms)

        for btn in (self._btn_start, self._btn_stop, self._btn_force, self._btn_delete):
            btn_row.addWidget(btn)
        btn_row.addStretch()
        btn_row.addWidget(self._btn_refresh)
        layout.addLayout(btn_row)

        return box

    def _build_log_panel(self) -> QGroupBox:
        box = QGroupBox("Remote Logs  (last 20 entries from NUC)")
        layout = QVBoxLayout(box)
        layout.setSpacing(4)

        self._txt_logs = QTextEdit()
        self._txt_logs.setReadOnly(True)
        self._txt_logs.setPlaceholderText("Connect to NUC and click 'Refresh Logs'…")
        layout.addWidget(self._txt_logs)

        btn_row = QHBoxLayout()
        btn_refresh_logs = QPushButton("Refresh Logs")
        btn_refresh_logs.clicked.connect(self._refresh_logs)
        btn_row.addStretch()
        btn_row.addWidget(btn_refresh_logs)
        layout.addLayout(btn_row)

        return box

    # ── Style ──────────────────────────────────────────────────────────────────

    def _apply_style(self) -> None:
        self.setStyleSheet(STYLE)

    # ── Profile management ─────────────────────────────────────────────────────

    def _populate_profile_combo(self) -> None:
        self._cmb_profile.blockSignals(True)
        self._cmb_profile.clear()
        for p in self._app_config.get("profiles", []):
            self._cmb_profile.addItem(p["name"])
        last = self._app_config.get("last_profile", "")
        idx = self._cmb_profile.findText(last)
        if idx >= 0:
            self._cmb_profile.setCurrentIndex(idx)
            self._on_profile_selected(last)
        self._cmb_profile.blockSignals(False)

    def _on_profile_selected(self, name: str) -> None:
        profile = cfg.get_profile(self._app_config, name)
        self._txt_host.setText(profile.get("host", ""))
        self._spn_port.setValue(profile.get("port", 22))
        self._txt_user.setText(profile.get("username", ""))
        self._txt_key.setText(profile.get("key_path", ""))
        self._txt_script.setText(profile.get("remote_script", "/opt/vm_manager/vm_manager.py"))
        self._current_profile = profile.copy()

    def _save_profile(self) -> None:
        profile = self._collect_profile()
        cfg.upsert_profile(self._app_config, profile)
        self._app_config["last_profile"] = profile["name"]
        cfg.save(self._app_config)
        self._populate_profile_combo()
        self._status_bar.showMessage(f"Profile '{profile['name']}' saved.")

    def _collect_profile(self) -> dict:
        name = self._cmb_profile.currentText().strip() or "Intel NUC"
        return {
            "name": name,
            "host": self._txt_host.text().strip(),
            "port": self._spn_port.value(),
            "username": self._txt_user.text().strip(),
            "key_path": self._txt_key.text().strip(),
            "remote_script": self._txt_script.text().strip()
                             or "/opt/vm_manager/vm_manager.py",
            "python_path": "/usr/bin/python3",
        }

    def _browse_key(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select SSH Private Key", str(Path.home() / ".ssh"), "All Files (*)"
        )
        if path:
            self._txt_key.setText(path)

    # ── Connection ─────────────────────────────────────────────────────────────

    def _toggle_connect(self) -> None:
        if self._ssh.is_connected():
            self._ssh.disconnect()
            self._set_connected(False)
            self._refresh_timer.stop()
        else:
            self._do_connect()

    def _do_connect(self) -> None:
        profile = self._collect_profile()
        if not profile["host"]:
            QMessageBox.warning(self, "Missing Host", "Enter the NUC hostname or IP address.")
            return
        if not profile["key_path"]:
            QMessageBox.warning(self, "Missing Key", "Provide the path to your SSH private key.")
            return

        self._btn_connect.setEnabled(False)
        self._status_bar.showMessage(f"Connecting to {profile['host']}…")

        worker = Worker(
            self._ssh.connect,
            "connect",
            profile["host"],
            profile["port"],
            profile["username"],
            profile["key_path"],
        )
        worker.done.connect(self._on_connect_done)
        self._track_worker(worker)
        self._current_profile = profile
        worker.start()

    def _on_connect_done(self, result: Any, _tag: str) -> None:
        self._btn_connect.setEnabled(True)
        if isinstance(result, dict) and "error" in result:
            self._set_connected(False)
            QMessageBox.critical(self, "Connection Failed", result["error"])
            self._status_bar.showMessage("Connection failed.")
        else:
            self._set_connected(True)
            host = self._current_profile.get("host", "")
            self._status_bar.showMessage(f"Connected to {host}")
            self._refresh_timer.start()
            self._refresh_vms()
            self._refresh_logs()

    def _set_connected(self, connected: bool) -> None:
        if connected:
            self._lbl_conn_status.setText("● Connected")
            self._lbl_conn_status.setObjectName("lbl_status_ok")
            self._btn_connect.setText("Disconnect")
        else:
            self._lbl_conn_status.setText("● Disconnected")
            self._lbl_conn_status.setObjectName("lbl_status_err")
            self._btn_connect.setText("Connect")
        self._lbl_conn_status.setStyleSheet(
            "color: #a6e3a1; font-weight: bold;" if connected
            else "color: #f38ba8; font-weight: bold;"
        )
        for btn in (self._btn_create, self._btn_start, self._btn_stop,
                    self._btn_force, self._btn_delete, self._btn_refresh):
            btn.setEnabled(connected)

    # ── VM operations ──────────────────────────────────────────────────────────

    def _refresh_vms(self) -> None:
        if not self._ssh.is_connected():
            return
        self._run_op(self._ssh.list_vms, "list", self._current_profile)

    def _create_vm(self) -> None:
        name = self._txt_vm_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Missing Name", "Enter a VM name.")
            return
        import re
        if not re.match(r"^[a-zA-Z0-9_-]+$", name):
            QMessageBox.warning(
                self, "Invalid Name",
                "VM name must only contain letters, numbers, hyphens, and underscores."
            )
            return

        self._run_op(
            self._ssh.create_vm,
            "create",
            self._current_profile,
            name,
            self._cmb_template.currentText(),
            self._spn_cpu.value(),
            self._spn_ram.value(),
            self._spn_disk.value(),
            self._cmb_network.currentText(),
        )

    def _start_vm(self) -> None:
        name = self._selected_vm_name()
        if name:
            self._run_op(self._ssh.start_vm, "start", self._current_profile, name)

    def _stop_vm(self, force: bool = False) -> None:
        name = self._selected_vm_name()
        if not name:
            return
        if force:
            ans = QMessageBox.question(
                self, "Force Stop",
                f"Hard power-off '{name}'? Unsaved data in the VM may be lost.",
                QMessageBox.Yes | QMessageBox.No,
            )
            if ans != QMessageBox.Yes:
                return
        self._run_op(self._ssh.stop_vm, "stop", self._current_profile, name, force)

    def _delete_vm(self) -> None:
        name = self._selected_vm_name()
        if not name:
            return
        ans = QMessageBox.question(
            self, "Delete VM",
            f"Permanently delete '{name}' and all its files?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if ans == QMessageBox.Yes:
            self._run_op(self._ssh.delete_vm, "delete", self._current_profile, name)

    def _refresh_logs(self) -> None:
        if not self._ssh.is_connected():
            return
        self._run_op(self._ssh.get_logs, "logs", self._current_profile, 20)

    # ── Generic async runner ───────────────────────────────────────────────────

    def _run_op(self, func: Callable, tag: str, *args, **kwargs) -> None:
        self._set_busy(True)
        worker = Worker(func, tag, *args, **kwargs)
        worker.done.connect(self._on_op_done)
        self._track_worker(worker)
        worker.start()

    def _on_op_done(self, result: Any, tag: str) -> None:
        self._set_busy(False)
        if not isinstance(result, dict):
            return

        if "error" in result:
            QMessageBox.warning(self, "Operation Failed", result["error"])
            self._status_bar.showMessage(f"Error: {result['error'][:80]}")
            return

        if tag == "list":
            self._populate_vm_table(result.get("vms", []))
            self._status_bar.showMessage("VM list refreshed.")

        elif tag == "create":
            self._status_bar.showMessage(result.get("success", "VM created."))
            self._txt_vm_name.clear()
            self._refresh_vms()
            self._refresh_logs()

        elif tag in ("start", "stop", "delete"):
            self._status_bar.showMessage(result.get("success", "Done."))
            self._refresh_vms()
            self._refresh_logs()

        elif tag == "logs":
            self._populate_logs(result.get("logs", []))

        elif tag == "connect":
            pass  # handled separately

    # ── Table population ───────────────────────────────────────────────────────

    def _populate_vm_table(self, vms: List[dict]) -> None:
        self._tbl_vms.setRowCount(len(vms))
        for row, vm in enumerate(vms):
            status = vm.get("status", "unknown")
            color = STATUS_COLORS.get(status, STATUS_COLORS["unknown"])

            cells = [
                vm.get("name", ""),
                vm.get("template", ""),
                str(vm.get("cpu", "-")),
                str(vm.get("ram", "-")),
                str(vm.get("disk", "-")),
                vm.get("network", "-"),
                status.capitalize(),
            ]
            for col, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignCenter)
                if col == 6:  # Status column
                    item.setForeground(QColor(color))
                self._tbl_vms.setItem(row, col, item)

        self._tbl_vms.resizeColumnsToContents()
        self._tbl_vms.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)

    def _populate_logs(self, lines: List[str]) -> None:
        self._txt_logs.setPlainText("\n".join(lines))
        self._txt_logs.moveCursor(self._txt_logs.textCursor().End)

    # ── Favorites ──────────────────────────────────────────────────────────────

    def _save_favorite(self) -> None:
        name = self._txt_vm_name.text().strip()
        if not name:
            name, ok = QInputDialog.getText(self, "Favorite Name", "Name for this configuration:")
            if not ok or not name:
                return

        fav_cfg = {
            "template": self._cmb_template.currentText(),
            "cpu": self._spn_cpu.value(),
            "ram": self._spn_ram.value(),
            "disk": self._spn_disk.value(),
            "network": self._cmb_network.currentText(),
        }
        cfg.add_favorite(self._app_config, name, fav_cfg)
        cfg.save(self._app_config)
        self._status_bar.showMessage(f"Favorite '{name}' saved.")

    def _load_favorite(self) -> None:
        dlg = FavoritesDialog(self._app_config, self)
        dlg.load_requested.connect(self._apply_favorite)
        dlg.exec_()

    def _apply_favorite(self, fav: dict) -> None:
        self._txt_vm_name.setText(fav.get("name", ""))
        tmpl = fav.get("template", "Ubuntu")
        idx = self._cmb_template.findText(tmpl, Qt.MatchFixedString)
        if idx >= 0:
            self._cmb_template.setCurrentIndex(idx)
        self._spn_cpu.setValue(int(fav.get("cpu", 2)))
        self._spn_ram.setValue(int(fav.get("ram", 4096)))
        self._spn_disk.setValue(int(fav.get("disk", 50)))
        net = fav.get("network", "NAT")
        idx2 = self._cmb_network.findText(net, Qt.MatchFixedString)
        if idx2 >= 0:
            self._cmb_network.setCurrentIndex(idx2)

    # ── Helpers ────────────────────────────────────────────────────────────────

    def _selected_vm_name(self) -> Optional[str]:
        row = self._tbl_vms.currentRow()
        if row < 0:
            QMessageBox.information(self, "No Selection", "Select a VM from the list first.")
            return None
        item = self._tbl_vms.item(row, 0)
        return item.text() if item else None

    def _set_busy(self, busy: bool) -> None:
        self.setCursor(Qt.WaitCursor if busy else Qt.ArrowCursor)
        self._btn_create.setEnabled(not busy and self._ssh.is_connected())

    def _track_worker(self, worker: Worker) -> None:
        self._workers.append(worker)
        worker.finished.connect(lambda: self._workers.remove(worker) if worker in self._workers else None)

    def closeEvent(self, event) -> None:
        self._ssh.disconnect()
        event.accept()


# ── Entry point ────────────────────────────────────────────────────────────────

def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
