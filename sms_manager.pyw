from __future__ import annotations

# ── CONSOLE WINDOW SUPPRESSION ────────────────────────────────────────────────
import sys as _sys

if _sys.platform == "win32":
    try:
        import ctypes as _ct

        _hwnd = _ct.windll.kernel32.GetConsoleWindow()
        if _hwnd:
            _ct.windll.user32.ShowWindow(_hwnd, 0)
    except (AttributeError, OSError):
        pass
del _sys
# ──────────────────────────────────────────────────────────────────────────────

"""
================================================================================
📱 ADB SMS MANAGER PRO — Standalone PyQt6 Edition
================================================================================
A fully autonomous, multi-feature Android SMS orchestration suite.
Operates 100% standalone anywhere on any Windows system with dynamic
dependency bootstrapping (PyQt6 and Google Platform-Tools ADB).
Features:
- Live SMS extraction across all folders (Inbox, Sent, Drafts, Failed, Queued)
- Automatic Contact Name resolution from phone contacts
- Smart classification (OTP, Transactions, General)
- Sender categorization (Saved Contacts, Mobile, Landline/Telemarketing, Shortcodes, Unknown)
- Multi-criteria real-time debounced filtering & search
- High-speed batch deletion with safety backup (JSON auto-backup)
- Bulk SMS creator with timestamp spacing & custom status
- CSV import (Append or Overwrite) with duplicate prevention
- On-device duplicate SMS scanner and cleaner
- Auto-elevation and self-healing Platform-Tools ADB installer
================================================================================
"""

import contextlib
import csv
import ctypes
import json
import os
import re
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime
from typing import Any, ClassVar

# ==============================================================================
# AUTO-SETUP & DEPENDENCY BOOTSTRAPPER (Self-Healing)
# ==============================================================================
_REQUIRED = {
    "PyQt6": "PyQt6",
}


def _ensure_packages() -> None:
    missing_pkgs: list[str] = []
    for mod, pkg in _REQUIRED.items():
        try:
            __import__(mod)
        except ImportError:
            if pkg not in missing_pkgs:
                missing_pkgs.append(pkg)

    if missing_pkgs:
        for pkg in missing_pkgs:
            for cmd in [
                [sys.executable, "-m", "pip", "install", "--quiet", pkg],
                [sys.executable, "-m", "pip", "install", "--quiet", "--user", pkg],
            ]:
                try:
                    subprocess.check_call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    break
                except (subprocess.SubprocessError, OSError):
                    continue


_ensure_packages()

from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


# ==============================================================================
# AUTO-ELEVATION (CROSS-PLATFORM GUARD)
# ==============================================================================
def is_admin() -> bool:
    if sys.platform != "win32":
        return True
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin() != 0)
    except (AttributeError, OSError):
        return False


def request_elevation() -> None:
    if sys.platform == "win32" and not is_admin():
        if "--no-elevation" in sys.argv or "--test-mode" in sys.argv or os.environ.get("SKIP_ELEVATION") == "1":
            return
        try:
            rc = ctypes.windll.shell32.ShellExecuteW(
                None, "runas", sys.executable, " ".join(f'"{arg}"' for arg in sys.argv), None, 1
            )
            if rc > 32:
                sys.exit(0)
        except OSError as exc:
            print(f"UAC Elevation declined or failed: {exc!s}")
        # Continue in standard mode if elevation failed or was skipped


# ==============================================================================
# ADB MANAGER (Robust Dynamic Engine)
# ==============================================================================
class AdbManager:
    ADB_PATH: str = "adb"
    BASE_DIR: str = os.path.dirname(os.path.abspath(__file__))
    DATA_DIR: str = os.path.join(BASE_DIR, "sms_manager_data")
    PLATFORM_TOOLS_DIR: str = os.path.join(DATA_DIR, "platform-tools")
    LOCAL_ADB_EXE: str = os.path.join(PLATFORM_TOOLS_DIR, "adb.exe" if sys.platform == "win32" else "adb")
    BACKUP_DIR: str = os.path.join(DATA_DIR, "backups")
    CONFIG_FILE: str = os.path.join(DATA_DIR, "config.json")

    DEFAULT_CONFIG: ClassVar[dict[str, Any]] = {
        "theme": "Dark",
        "auto_backup_deletes": True,
        "last_device": None,
        "last_category": "All Categories",
        "last_sender_type": "All Senders",
        "last_status": "All Statuses",
        "last_lengths": "All Lengths",
        "last_search": "",
        "last_mobile": "",
    }

    @staticmethod
    def load_config() -> dict[str, Any]:
        cfg = AdbManager.DEFAULT_CONFIG.copy()
        if os.path.exists(AdbManager.CONFIG_FILE):
            with (
                contextlib.suppress(OSError, json.JSONDecodeError),
                open(AdbManager.CONFIG_FILE, "r", encoding="utf-8") as f,
            ):
                saved = json.load(f)
                if isinstance(saved, dict):
                    cfg.update(saved)
        return cfg

    @staticmethod
    def save_config(cfg: dict[str, Any]) -> None:
        with contextlib.suppress(OSError, TypeError):
            AdbManager.ensure_dirs()
            with open(AdbManager.CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=4)

    @staticmethod
    def ensure_dirs() -> None:
        os.makedirs(AdbManager.DATA_DIR, exist_ok=True)
        os.makedirs(AdbManager.BACKUP_DIR, exist_ok=True)
        os.makedirs(AdbManager.PLATFORM_TOOLS_DIR, exist_ok=True)

    @staticmethod
    def ensure_adb(progress_callback: Any = None) -> tuple[bool, str]:
        AdbManager.ensure_dirs()
        # Check local app data first
        if os.path.exists(AdbManager.LOCAL_ADB_EXE):
            AdbManager.ADB_PATH = AdbManager.LOCAL_ADB_EXE
            return True, "Found local ADB binary."

        # Check existing platform-tools in base directory if present
        legacy_dir = os.path.join(AdbManager.BASE_DIR, "platform-tools")
        legacy_adb = os.path.join(legacy_dir, "adb.exe" if sys.platform == "win32" else "adb")
        if os.path.exists(legacy_adb):
            AdbManager.ADB_PATH = legacy_adb
            return True, "Found ADB binary."

        try:
            creation_flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            res = subprocess.run(["adb", "version"], capture_output=True, creationflags=creation_flags, check=False)
            if res.returncode == 0:
                AdbManager.ADB_PATH = "adb"
                return True, "Found ADB in system PATH."
        except (FileNotFoundError, OSError):
            pass

        if progress_callback:
            progress_callback("ADB missing. Downloading Google Platform Tools...")

        try:
            if sys.platform == "win32":
                url = "https://dl.google.com/android/repository/platform-tools-latest-windows.zip"
            elif sys.platform == "darwin":
                url = "https://dl.google.com/android/repository/platform-tools-latest-darwin.zip"
            else:
                url = "https://dl.google.com/android/repository/platform-tools-latest-linux.zip"

            zip_path = os.path.join(AdbManager.DATA_DIR, "platform-tools.zip")
            urllib.request.urlretrieve(url, zip_path)

            if progress_callback:
                progress_callback("Extracting Platform Tools...")

            with zipfile.ZipFile(zip_path, "r") as zip_ref:
                zip_ref.extractall(AdbManager.DATA_DIR)

            if os.path.exists(zip_path):
                os.remove(zip_path)

            if os.path.exists(AdbManager.LOCAL_ADB_EXE):
                AdbManager.ADB_PATH = AdbManager.LOCAL_ADB_EXE
                return True, "ADB engine installed successfully."
            return False, "Failed to locate extracted adb binary."

        except (urllib.error.URLError, zipfile.BadZipFile, OSError) as exc:
            return False, f"Download failed: {exc!s}"

    @staticmethod
    def run_cmd(cmd: list[str]) -> tuple[str, bool]:
        if cmd[0] == "adb":
            cmd[0] = AdbManager.ADB_PATH

        try:
            creation_flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            res = subprocess.run(
                cmd,
                capture_output=True,
                creationflags=creation_flags,
                check=False,
            )
            stdout = res.stdout.decode("utf-8", errors="ignore").strip() if res.stdout else ""
            stderr = res.stderr.decode("utf-8", errors="ignore").strip() if res.stderr else ""

            if res.returncode == 0:
                return stdout, True
            out_msg = stderr if stderr else stdout
            return out_msg, False
        except (OSError, subprocess.SubprocessError) as exc:
            return str(exc), False

    @staticmethod
    def connect_wireless(ip_address: str) -> tuple[bool, str]:
        output, success = AdbManager.run_cmd(["adb", "connect", ip_address])
        return success, output

    @staticmethod
    def disconnect_wireless(ip_address: str = "") -> tuple[bool, str]:
        cmd = ["adb", "disconnect"]
        if ip_address:
            cmd.append(ip_address)
        output, success = AdbManager.run_cmd(cmd)
        return success, output

    @staticmethod
    def get_devices() -> list[str]:
        output, success = AdbManager.run_cmd(["adb", "devices"])
        if not success:
            return []
        devices: list[str] = []
        for line in output.splitlines()[1:]:
            if "\tdevice" in line:
                devices.append(line.split("\t")[0])
            elif "\tunauthorized" in line:
                devices.append(f"{line.split('\t')[0]} (UNAUTHORIZED)")
        return devices

    @staticmethod
    def fetch_contacts(device_id: str) -> dict[str, str]:
        clean_id = device_id.split(" ")[0]
        contacts_map: dict[str, str] = {}
        for uri in ["content://com.android.contacts/data/phones", "content://contacts/phones"]:
            cmd = ["adb", "-s", clean_id, "shell", "content", "query", "--uri", uri]
            output, success = AdbManager.run_cmd(cmd)
            if not success or not output.strip():
                continue
            for line in output.splitlines():
                name_match = re.search(r"display_name=([^,]+)", line)
                num_match = re.search(r"(?:data1|number)=([^,]+)", line)
                if name_match and num_match:
                    name = name_match.group(1).strip()
                    num = num_match.group(1).strip()
                    clean_num = re.sub(r"\D", "", num)
                    if clean_num and len(clean_num) >= 7:
                        contacts_map[clean_num[-10:]] = name
            if contacts_map:
                break
        return contacts_map

    @staticmethod
    def determine_sender_type(address: str, is_saved: bool) -> str:
        if is_saved:
            return "Saved Contacts"
        if not address or address.lower() in ["unknown", "null", "parse error"]:
            return "Unknown"
        if re.search(r"[a-zA-Z]", address):
            return "Shortcodes / Alpha"

        clean_num = re.sub(r"\D", "", address)
        if clean_num.startswith("140") and len(clean_num) >= 10:
            return "Landline / Telemarketing"

        if clean_num.startswith("91") and len(clean_num) > 10:
            core_num = clean_num[2:]
        elif clean_num.startswith("0") and len(clean_num) > 10:
            core_num = clean_num[1:]
        else:
            core_num = clean_num

        if len(core_num) == 10 and core_num[0] in ["6", "7", "8", "9"]:
            return "Mobile Numbers"
        return "Landline / Telemarketing"

    @staticmethod
    def normalize_phone(value: str) -> str:
        clean_num = re.sub(r"\D", "", value)
        return ("+" if value.strip().startswith("+") else "") + clean_num

    @staticmethod
    def categorize_body(body_val: str) -> str:
        body_lower = body_val.lower()
        if re.search(r"\b(otp|code|verify|verification)\b", body_lower):
            return "OTP"
        if re.search(r"\b(debited|credited|rs\.|inr|emi|balance|loan|transaction)\b", body_lower):
            return "Transaction"
        return "General"

    @staticmethod
    def fetch_sms(device_id: str, contacts_map: dict[str, str], progress_callback: Any = None) -> tuple[list[dict[str, Any]], str]:
        clean_id = device_id.split(" ")[0]
        uris_to_check = [
            "content://sms",
            "content://sms/failed",
            "content://sms/outbox",
            "content://sms/queued",
            "content://sms/sent",
        ]
        all_messages_dict: dict[str, dict[str, Any]] = {}

        sms_types = {"1": "Inbox", "2": "Sent", "3": "Draft", "4": "Outbox", "5": "Failed", "6": "Queued"}
        known_keys = [
            "service_center", "type", "msg_box", "thread_id", "sub_cs", "resp_st", "retr_st",
            "text_only", "locked", "exp", "m_id", "retr_txt_cs", "st", "date_sent", "read",
            "ct_cls", "m_size", "rpt_a", "address", "sub_id", "pri", "tr_id", "resp_txt",
            "ct_l", "m_cls", "d_rpt", "v", "person", "error_code", "_id", "m_type", "status",
            "seen", "creator", "protocol", "reply_path_present", "subject", "rr", "sub",
            "ct_t", "read_status",
        ]

        for uri in uris_to_check:
            if progress_callback:
                progress_callback(f"Aggressively scanning {uri}...")
            cmd = ["adb", "-s", clean_id, "shell", "content", "query", "--uri", uri]
            output, success = AdbManager.run_cmd(cmd)
            if not success or not output.strip():
                continue
            raw_rows = re.split(r"(?:^|\n)Row: \d+ ", output.strip())

            for row_text in raw_rows:
                row_text = row_text.strip()
                if not row_text:
                    continue

                id_match = re.search(r"\b_id=([^,]+)", row_text)
                addr_match = re.search(r"\baddress=([^,]+)", row_text)
                date_match = re.search(r"\bdate=([^,]+)", row_text)
                type_match = re.search(r"\btype=([^,]+)", row_text)
                date_sent_match = re.search(r"\bdate_sent=([^,]+)", row_text)

                id_val = id_match.group(1).strip() if id_match else "ERR"
                if id_val in all_messages_dict and id_val != "ERR":
                    continue

                addr_val = addr_match.group(1).strip() if addr_match else "Unknown"
                date_val = date_match.group(1).strip() if date_match else "0"
                type_val = type_match.group(1).strip() if type_match else "0"
                date_sent_val = date_sent_match.group(1).strip() if date_sent_match else "1"

                body_val = ""
                body_match = re.search(r"\bbody=(.*)", row_text, re.DOTALL)
                if body_match:
                    b_str = body_match.group(1)
                    while True:
                        m = re.search(r", ([a-zA-Z0-9_]+)=([^=]*)$", b_str)
                        if m and m.group(1) in known_keys:
                            b_str = b_str[:m.start()]
                        else:
                            break
                    body_val = b_str.strip()

                if type_val == "2" and date_sent_val == "0":
                    type_val = "5"

                try:
                    ts = 0 if date_val == "null" else int(date_val) / 1000
                    date_readable = (
                        datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
                        if ts > 0
                        else "Unknown Date"
                    )
                except (ValueError, TypeError, OSError):
                    date_readable = "Unknown Date"

                type_str = sms_types.get(type_val, f"Unknown ({type_val})")
                raw_address = addr_val if addr_val != "null" else "Unknown"
                clean_addr = re.sub(r"\D", "", raw_address)
                contact_name = contacts_map.get(clean_addr[-10:]) if clean_addr else None

                display_address = f"{contact_name} ({raw_address})" if contact_name else raw_address
                sender_type = AdbManager.determine_sender_type(raw_address, bool(contact_name))
                line_count = body_val.count("\n") + 1
                category = AdbManager.categorize_body(body_val)

                read_val_match = re.search(r"\bread=([^,]+)", row_text)
                read_val = read_val_match.group(1).strip() if read_val_match else "1"

                all_messages_dict[id_val] = {
                    "id": id_val,
                    "address": raw_address,
                    "display_address": display_address,
                    "sender_type": sender_type,
                    "date_readable": date_readable,
                    "date_raw": date_val,
                    "type_str": type_str,
                    "type_num": type_val,
                    "read": read_val,
                    "category": category,
                    "body": body_val,
                    "line_count": line_count,
                }

        return list(all_messages_dict.values()), "OK"

    @staticmethod
    def insert_sms(
        device_id: str,
        address: str,
        body: str,
        type_num: int = 1,
        date_ms: int | None = None,
        read: int = 1,
    ) -> tuple[str, bool]:
        clean_id = device_id.split(" ")[0]
        if date_ms is None:
            date_ms = int(time.time() * 1000)
        escaped_addr = shlex.quote(str(address))
        escaped_body = shlex.quote(str(body))
        cmd = [
            "adb",
            "-s",
            clean_id,
            "shell",
            f"content insert --uri content://sms --bind address:s:{escaped_addr} --bind body:s:{escaped_body} --bind type:i:{int(type_num)} --bind date:l:{int(date_ms)} --bind read:i:{int(read)}",
        ]
        return AdbManager.run_cmd(cmd)

    @staticmethod
    def delete_sms_batch(device_id: str, sms_ids: list[str]) -> tuple[str, bool]:
        clean_id = device_id.split(" ")[0]
        ids_str = ",".join(map(str, sms_ids))
        cmd = ["adb", "-s", clean_id, "shell", f'content delete --uri content://sms --where "_id IN ({ids_str})"']
        return AdbManager.run_cmd(cmd)

    @staticmethod
    def delete_all_sms(device_id: str) -> tuple[str, bool]:
        clean_id = device_id.split(" ")[0]
        cmd = ["adb", "-s", clean_id, "shell", "content", "delete", "--uri", "content://sms"]
        return AdbManager.run_cmd(cmd)

    @staticmethod
    def mark_sms_read_batch(device_id: str, sms_ids: list[str]) -> tuple[str, bool]:
        clean_id = device_id.split(" ")[0]
        ids_str = ",".join(map(str, sms_ids))
        cmd = [
            "adb",
            "-s",
            clean_id,
            "shell",
            f'content update --uri content://sms --bind read:i:1 --where "_id IN ({ids_str})"',
        ]
        return AdbManager.run_cmd(cmd)

    @staticmethod
    def grant_sms_permissions(device_id: str) -> str:
        clean_id = device_id.split(" ")[0]
        results: list[str] = []
        cmds = [
            ["adb", "-s", clean_id, "shell", "appops", "set", "com.android.shell", "WRITE_SMS", "allow"],
            ["adb", "-s", clean_id, "shell", "appops", "set", "com.android.shell", "READ_SMS", "allow"],
            ["adb", "-s", clean_id, "shell", "pm", "grant", "com.android.shell", "android.permission.READ_SMS"],
            ["adb", "-s", clean_id, "shell", "pm", "grant", "com.android.shell", "android.permission.READ_CONTACTS"],
        ]
        for cmd in cmds:
            out, success = AdbManager.run_cmd(cmd)
            results.append(f"{' '.join(cmd[4:])} -> {'SUCCESS' if success else out}")
        return "\n".join(results)


# ==============================================================================
# QTHREAD BACKGROUND WORKERS
# ==============================================================================
class AdbSetupWorker(QThread):
    status_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(bool, str)

    def run(self) -> None:
        try:
            success, msg = AdbManager.ensure_adb(progress_callback=self.status_signal.emit)
            self.finished_signal.emit(success, msg)
        except (OSError, RuntimeError) as exc:
            self.finished_signal.emit(False, str(exc))


class LoadMessagesWorker(QThread):
    log_signal = pyqtSignal(str)
    status_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(list, str)

    def __init__(self, device_id: str) -> None:
        super().__init__()
        self.device_id = device_id

    def run(self) -> None:
        self.log_signal.emit("Fetching contact name dictionary...")
        contacts_map = AdbManager.fetch_contacts(self.device_id)
        self.log_signal.emit(f"Mapped {len(contacts_map)} contact numbers.")
        messages, err_msg = AdbManager.fetch_sms(
            self.device_id, contacts_map, progress_callback=self.status_signal.emit
        )
        self.finished_signal.emit(messages, err_msg)


class ExportWorker(QThread):
    finished_signal = pyqtSignal(bool, str, int)

    def __init__(self, file_path: str, data_records: list[dict[str, Any]]) -> None:
        super().__init__()
        self.file_path = file_path
        self.data_records = data_records

    def run(self) -> None:
        try:
            if self.file_path.endswith(".csv"):
                fieldnames = [
                    "address",
                    "body",
                    "date_readable",
                    "date_raw",
                    "type_str",
                    "type_num",
                    "read",
                    "id",
                    "sender_type",
                    "category",
                ]
                with open(self.file_path, mode="w", newline="", encoding="utf-8-sig") as f:
                    writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
                    writer.writeheader()
                    for r in self.data_records:
                        row = dict(r)
                        if "date_raw" not in row or not row["date_raw"]:
                            row["date_raw"] = ""
                        if "type_num" not in row:
                            row["type_num"] = (
                                "1" if row.get("type_str") == "Inbox" else ("2" if row.get("type_str") == "Sent" else "1")
                            )
                        if "read" not in row:
                            row["read"] = "1"
                        writer.writerow(row)
            else:
                with open(self.file_path, mode="w", encoding="utf-8") as f:
                    json.dump(self.data_records, f, indent=2, ensure_ascii=False)
            self.finished_signal.emit(True, self.file_path, len(self.data_records))
        except (OSError, csv.Error, TypeError) as exc:
            self.finished_signal.emit(False, str(exc), 0)


class BulkInsertWorker(QThread):
    progress_signal = pyqtSignal(int, int)
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(int, int)

    def __init__(
        self,
        device_id: str,
        numbers: list[str],
        body: str,
        type_num: int,
        base_ts_ms: int,
        is_read: int,
        use_spacing: bool,
    ) -> None:
        super().__init__()
        self.device_id = device_id
        self.numbers = numbers
        self.body = body
        self.type_num = type_num
        self.base_ts_ms = base_ts_ms
        self.is_read = is_read
        self.use_spacing = use_spacing

    def run(self) -> None:
        success_count, fail_count = 0, 0
        total = len(self.numbers)
        for idx, num in enumerate(self.numbers):
            curr_ts = self.base_ts_ms + (idx * 30000 if self.use_spacing else 0)
            out, ok = AdbManager.insert_sms(
                self.device_id,
                address=num,
                body=self.body,
                type_num=self.type_num,
                date_ms=curr_ts,
                read=self.is_read,
            )
            if ok:
                success_count += 1
            else:
                fail_count += 1
                self.log_signal.emit(f"Failed to insert for {num}: {out}")
            self.progress_signal.emit(idx + 1, total)
        self.finished_signal.emit(success_count, fail_count)


class CsvImportWorker(QThread):
    progress_signal = pyqtSignal(int, int)
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(int, int, int)

    def __init__(
        self,
        device_id: str,
        csv_entries: list[dict[str, Any]],
        mode: str,
        skip_duplicates: bool,
    ) -> None:
        super().__init__()
        self.device_id = device_id
        self.csv_entries = csv_entries
        self.mode = mode
        self.skip_duplicates = skip_duplicates

    def run(self) -> None:
        self.log_signal.emit("Scanning existing phone messages for synchronization & duplicate checks...")
        existing_sms, _ = AdbManager.fetch_sms(self.device_id, {})
        self.log_signal.emit(f"Current phone database contains {len(existing_sms)} messages.")

        existing_keys: set[tuple[str, str]] = set()
        existing_id_map: dict[str, dict[str, Any]] = {}
        for s in existing_sms:
            c_addr = re.sub(r"\D", "", s.get("address", ""))[-10:] or s.get("address", "").strip().lower()
            norm_b = s.get("body", "").strip()
            existing_keys.add((c_addr, norm_b))
            s_id = str(s.get("id", ""))
            if s_id and s_id != "ERR":
                existing_id_map[s_id] = s

        if self.mode == "overwrite":
            csv_ids: set[str] = set()
            csv_keys: set[tuple[str, str]] = set()
            for r in self.csv_entries:
                if r.get("id") and r.get("id") != "ERR":
                    csv_ids.add(str(r.get("id")))
                c_addr = re.sub(r"\D", "", r.get("address", ""))[-10:] or r.get("address", "").strip().lower()
                csv_keys.add((c_addr, r.get("body", "").strip()))

            to_delete_ids: list[str] = []
            for s in existing_sms:
                s_id = str(s.get("id", ""))
                c_addr = re.sub(r"\D", "", s.get("address", ""))[-10:] or s.get("address", "").strip().lower()
                s_key = (c_addr, s.get("body", "").strip())
                if s_id and s_id not in csv_ids and s_key not in csv_keys:
                    to_delete_ids.append(s_id)

            if to_delete_ids:
                self.log_signal.emit(f"Overwrite Mode: Deleting {len(to_delete_ids)} messages from phone not found in CSV...")
                for i in range(0, len(to_delete_ids), 100):
                    batch = to_delete_ids[i:i + 100]
                    AdbManager.delete_sms_batch(self.device_id, batch)

                deleted_set = set(to_delete_ids)
                existing_keys = {
                    (
                        re.sub(r"\D", "", s.get("address", ""))[-10:] or s.get("address", "").strip().lower(),
                        s.get("body", "").strip(),
                    )
                    for s_id, s in existing_id_map.items()
                    if s_id not in deleted_set
                }

        inserted_count, skipped_count, fail_count = 0, 0, 0
        total = len(self.csv_entries)

        for idx, entry in enumerate(self.csv_entries):
            c_addr = re.sub(r"\D", "", entry.get("address", ""))[-10:] or entry.get("address", "").strip().lower()
            key = (c_addr, entry.get("body", "").strip())
            curr_idx = idx + 1

            if self.skip_duplicates and key in existing_keys:
                skipped_count += 1
                self.progress_signal.emit(curr_idx, total)
                continue

            out, ok = AdbManager.insert_sms(
                self.device_id,
                address=entry["address"],
                body=entry["body"],
                type_num=entry["type_num"],
                date_ms=entry["date_ms"],
                read=entry["read"],
            )
            if ok:
                inserted_count += 1
                existing_keys.add(key)
            else:
                fail_count += 1
                self.log_signal.emit(f"Insert failed for {entry['address']}: {out}")
            self.progress_signal.emit(curr_idx, total)

        self.finished_signal.emit(inserted_count, skipped_count, fail_count)


class DedupScanWorker(QThread):
    finished_signal = pyqtSignal(list)

    def __init__(self, device_id: str) -> None:
        super().__init__()
        self.device_id = device_id

    def run(self) -> None:
        messages, _ = AdbManager.fetch_sms(self.device_id, {})
        seen_keys: dict[tuple[str, str, str], str] = {}
        duplicate_ids: list[str] = []
        for m in messages:
            m_id = str(m.get("id", ""))
            if not m_id or m_id == "ERR":
                continue
            c_addr = re.sub(r"\D", "", m.get("address", ""))[-10:] or m.get("address", "").strip().lower()
            key = (c_addr, m.get("body", "").strip(), m.get("type_str", ""))
            if key in seen_keys:
                duplicate_ids.append(m_id)
            else:
                seen_keys[key] = m_id
        self.finished_signal.emit(duplicate_ids)


class DedupDeleteWorker(QThread):
    progress_signal = pyqtSignal(int, int)
    finished_signal = pyqtSignal(int)

    def __init__(self, device_id: str, duplicate_ids: list[str]) -> None:
        super().__init__()
        self.device_id = device_id
        self.duplicate_ids = duplicate_ids

    def run(self) -> None:
        total = len(self.duplicate_ids)
        for i in range(0, total, 100):
            batch = self.duplicate_ids[i:i + 100]
            AdbManager.delete_sms_batch(self.device_id, batch)
            self.progress_signal.emit(min(i + 100, total), total)
        self.finished_signal.emit(total)


class MarkReadWorker(QThread):
    log_signal = pyqtSignal(str)

    def __init__(self, device_id: str, target_ids: list[str]) -> None:
        super().__init__()
        self.device_id = device_id
        self.target_ids = target_ids

    def run(self) -> None:
        out, success = AdbManager.mark_sms_read_batch(self.device_id, self.target_ids)
        self.log_signal.emit(f"Mark Read Success: {success}. Response: {out}")


class DeleteBatchWorker(QThread):
    progress_signal = pyqtSignal(int, int)
    log_signal = pyqtSignal(str)
    sanity_warning_signal = pyqtSignal(str)
    finished_signal = pyqtSignal()

    def __init__(self, device_id: str, target_ids: list[str], initial_db_count: int) -> None:
        super().__init__()
        self.device_id = device_id
        self.target_ids = target_ids
        self.initial_db_count = initial_db_count

    def run(self) -> None:
        success_count, batch_size, total = 0, 100, len(self.target_ids)
        if total == 0:
            self.finished_signal.emit()
            return

        for i in range(0, total, batch_size):
            batch = self.target_ids[i:i + batch_size]
            current_batch_num = (i // batch_size) + 1
            total_batches = (total + batch_size - 1) // batch_size
            self.log_signal.emit(f"Processing batch {current_batch_num}/{total_batches} (Deleting {len(batch)} messages)...")

            out, success = AdbManager.delete_sms_batch(self.device_id, batch)
            if success:
                success_count += len(batch)
            else:
                self.log_signal.emit(f"Batch {current_batch_num} failed: {out}")

            self.progress_signal.emit(min(i + batch_size, total), total)

        self.log_signal.emit(f"Operation completed. ADB reported {success_count} success responses.")
        self.log_signal.emit("Running database sanity check...")
        time.sleep(1)
        post_operation_messages, _ = AdbManager.fetch_sms(self.device_id, {})
        post_count = len(post_operation_messages)
        if post_count >= self.initial_db_count and total > 0:
            warn_msg = (
                "SANITY CHECK FAILED: Deletion blocked by phone OS.\n"
                "Fix: Check phone's Developer Options for 'USB Debugging (Security Settings)' and turn it ON."
            )
            self.log_signal.emit(warn_msg)
            self.sanity_warning_signal.emit(warn_msg)

        self.finished_signal.emit()


# ==============================================================================
# THEME STYLESHEETS
# ==============================================================================
def _build_stylesheet(mode: str) -> str:
    if mode == "Light":
        bg_main = "#f3f4f6"
        bg_panel = "#ffffff"
        bg_sidebar = "#e5e7eb"
        bg_input = "#ffffff"
        fg_text = "#111827"
        fg_muted = "#4b5563"
        border = "#d1d5db"
        table_alt = "#f9fafb"
        table_sel = "#3b82f6"
        header_bg = "#e5e7eb"
        console_bg = "#f8fafc"
    else:
        bg_main = "#0d1117"
        bg_panel = "#161b22"
        bg_sidebar = "#11161d"
        bg_input = "#0d1117"
        fg_text = "#e6edf3"
        fg_muted = "#8b949e"
        border = "#30363d"
        table_alt = "#1c2128"
        table_sel = "#1f538d"
        header_bg = "#21262d"
        console_bg = "#0b0f14"

    return f"""
        QMainWindow, QDialog {{
            background-color: {bg_main};
            color: {fg_text};
            font-family: "Segoe UI", Arial, sans-serif;
            font-size: 13px;
        }}
        QWidget {{
            color: {fg_text};
        }}
        QFrame#sidebar {{
            background-color: {bg_sidebar};
            border-right: 1px solid {border};
        }}
        QFrame#main_panel, QFrame#table_frame, QFrame#console_frame {{
            background-color: {bg_panel};
            border: 1px solid {border};
            border-radius: 8px;
        }}
        QLabel#logo_label {{
            font-size: 19px;
            font-weight: 700;
            color: {fg_text};
            padding: 6px 0px;
        }}
        QLabel#stats_label, QLabel#status_label {{
            font-weight: 600;
        }}
        QLabel#muted_label {{
            color: {fg_muted};
            font-style: italic;
            font-size: 12px;
        }}
        QLineEdit, QComboBox, QPlainTextEdit {{
            background-color: {bg_input};
            color: {fg_text};
            border: 1px solid {border};
            border-radius: 6px;
            padding: 6px 10px;
        }}
        QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{
            border: 1px solid #3b82f6;
        }}
        QComboBox QAbstractItemView {{
            background-color: {bg_panel};
            color: {fg_text};
            border: 1px solid {border};
            selection-background-color: {table_sel};
        }}
        QPushButton {{
            background-color: #2563eb;
            color: #ffffff;
            border: none;
            border-radius: 6px;
            padding: 7px 14px;
            font-weight: 600;
        }}
        QPushButton:hover {{
            background-color: #1d4ed8;
        }}
        QPushButton:pressed {{
            background-color: #1e40af;
        }}
        QPushButton#btn_wireless {{ background-color: #3498DB; }}
        QPushButton#btn_wireless:hover {{ background-color: #2980B9; }}
        QPushButton#btn_disconnect {{ background-color: #E67E22; }}
        QPushButton#btn_disconnect:hover {{ background-color: #D35400; }}
        QPushButton#btn_perm_fix {{ background-color: #27AE60; }}
        QPushButton#btn_perm_fix:hover {{ background-color: #1E8449; }}
        QPushButton#btn_create_sms {{ background-color: #16A085; }}
        QPushButton#btn_create_sms:hover {{ background-color: #117A65; }}
        QPushButton#btn_import_csv {{ background-color: #2980B9; }}
        QPushButton#btn_import_csv:hover {{ background-color: #1F618D; }}
        QPushButton#btn_deselect_all {{ background-color: #555555; }}
        QPushButton#btn_deselect_all:hover {{ background-color: #444444; }}
        QPushButton#btn_reset_filters {{ background-color: #4A235A; }}
        QPushButton#btn_reset_filters:hover {{ background-color: #5B2C6F; }}
        QPushButton#btn_delete_selected {{ background-color: #C0392B; }}
        QPushButton#btn_delete_selected:hover {{ background-color: #922B21; }}
        QPushButton#btn_mark_read {{ background-color: #2980B9; }}
        QPushButton#btn_mark_read:hover {{ background-color: #1F618D; }}
        QPushButton#btn_delete_keyword {{ background-color: #8E44AD; }}
        QPushButton#btn_delete_keyword:hover {{ background-color: #732D91; }}
        QPushButton#btn_dedup_phone {{ background-color: #D35400; }}
        QPushButton#btn_dedup_phone:hover {{ background-color: #BA4A00; }}
        QPushButton#btn_success {{ background-color: #27AE60; }}
        QPushButton#btn_success:hover {{ background-color: #1E8449; }}
        QPushButton#btn_cancel {{ background-color: #7F8C8D; }}
        QPushButton#btn_cancel:hover {{ background-color: #95A5A6; }}
        QTableWidget {{
            background-color: {bg_panel};
            alternate-background-color: {table_alt};
            color: {fg_text};
            gridline-color: {border};
            border: none;
            selection-background-color: {table_sel};
            selection-color: #ffffff;
        }}
        QHeaderView::section {{
            background-color: {header_bg};
            color: {fg_text};
            border: none;
            border-bottom: 1px solid {border};
            border-right: 1px solid {border};
            padding: 6px 8px;
            font-weight: 700;
        }}
        QPlainTextEdit#console_textbox {{
            background-color: {console_bg};
            color: {fg_text};
            font-family: "Consolas", "Courier New", monospace;
            font-size: 12px;
            border: none;
        }}
        QProgressBar {{
            background-color: {bg_input};
            border: 1px solid {border};
            border-radius: 5px;
            text-align: center;
            height: 16px;
        }}
        QProgressBar::chunk {{
            background-color: #3b82f6;
            border-radius: 4px;
        }}
        QCheckBox, QRadioButton {{
            spacing: 8px;
            font-size: 13px;
        }}
    """


# ==============================================================================
# MAIN GUI APPLICATION (PyQt6)
# ==============================================================================
class SMSManagerApp(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("ADB SMS Manager Pro - Ultimate All-Inclusive")
        self.resize(1450, 880)

        self.messages: list[dict[str, Any]] = []
        self.filtered_messages: list[dict[str, Any]] = []
        self.current_device: str | None = None
        self.cfg: dict[str, Any] = AdbManager.load_config()
        self.auto_backup_enabled: bool = bool(self.cfg.get("auto_backup_deletes", True))
        self._sort_reverse: dict[str, bool] = {}
        self._active_threads: list[QThread] = []

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(300)
        self._search_timer.timeout.connect(self.apply_filters)

        self.setup_ui()
        self.apply_theme(self.cfg.get("theme", "Dark"))

        self.log_console("Initializing environment...")
        self.log_console("Running with elevated rights." if is_admin() else "Running under standard user rights.")
        self.start_progress("Initializing ADB Engine...", mode="indeterminate")

        worker = AdbSetupWorker()
        worker.status_signal.connect(self.update_status_threadsafe)
        worker.finished_signal.connect(self._on_adb_setup_done)
        self._track_thread(worker)
        worker.start()

    def _track_thread(self, thread: QThread) -> None:
        self._active_threads.append(thread)
        thread.finished.connect(lambda t=thread: self._cleanup_thread(t))

    def _cleanup_thread(self, thread: QThread) -> None:
        if thread in self._active_threads:
            self._active_threads.remove(thread)
        thread.deleteLater()

    def _on_adb_setup_done(self, success: bool, msg: str) -> None:
        if success:
            self.stop_progress("ADB Ready.")
            self.refresh_devices()
        else:
            self.stop_progress(f"ADB Error: {msg}")
            QMessageBox.critical(self, "Setup Error", msg)

    def update_status_threadsafe(self, text: str) -> None:
        self.status_label.setText(text)
        self.log_console(text)

    def log_console(self, msg: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.console_textbox.appendPlainText(f"[{timestamp}] {msg}")
        scrollbar = self.console_textbox.verticalScrollBar()
        if scrollbar is not None:
            scrollbar.setValue(scrollbar.maximum())

    def setup_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # -- SIDEBAR --
        self.sidebar = QFrame()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(250)
        sidebar_layout = QVBoxLayout(self.sidebar)
        sidebar_layout.setContentsMargins(15, 20, 15, 15)
        sidebar_layout.setSpacing(8)

        self.logo_label = QLabel("SMS Ultimate API")
        self.logo_label.setObjectName("logo_label")
        self.logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sidebar_layout.addWidget(self.logo_label)

        self.device_menu = QComboBox()
        self.device_menu.addItem("No Device")
        self.device_menu.currentTextChanged.connect(self.on_device_select)
        sidebar_layout.addWidget(self.device_menu)

        self.btn_refresh = QPushButton("🔄 Refresh Devices")
        self.btn_refresh.clicked.connect(self.refresh_devices)
        sidebar_layout.addWidget(self.btn_refresh)

        self.btn_wireless = QPushButton("📶 Connect Wireless")
        self.btn_wireless.setObjectName("btn_wireless")
        self.btn_wireless.clicked.connect(self.connect_wireless_modal)
        sidebar_layout.addWidget(self.btn_wireless)

        self.btn_disconnect = QPushButton("❌ Disconnect All IP")
        self.btn_disconnect.setObjectName("btn_disconnect")
        self.btn_disconnect.clicked.connect(self.disconnect_wireless)
        sidebar_layout.addWidget(self.btn_disconnect)

        self.btn_perm_fix = QPushButton("🛡️ Fix Permissions")
        self.btn_perm_fix.setObjectName("btn_perm_fix")
        self.btn_perm_fix.clicked.connect(self.fix_permissions)
        sidebar_layout.addWidget(self.btn_perm_fix)

        self.btn_load_sms = QPushButton("📩 Load Messages")
        self.btn_load_sms.clicked.connect(self.load_messages_threaded)
        sidebar_layout.addWidget(self.btn_load_sms)

        self.btn_create_sms = QPushButton("✍️ Bulk SMS Creator")
        self.btn_create_sms.setObjectName("btn_create_sms")
        self.btn_create_sms.clicked.connect(self.open_bulk_sms_dialog)
        sidebar_layout.addWidget(self.btn_create_sms)

        self.btn_import_csv = QPushButton("📥 Import SMS (CSV)")
        self.btn_import_csv.setObjectName("btn_import_csv")
        self.btn_import_csv.clicked.connect(self.open_import_csv_dialog)
        sidebar_layout.addWidget(self.btn_import_csv)

        self.btn_export = QPushButton("💾 Export / Download CSV")
        self.btn_export.clicked.connect(self.export_data)
        sidebar_layout.addWidget(self.btn_export)

        self.backup_switch = QCheckBox("Auto Backup Deletes")
        self.backup_switch.setChecked(self.auto_backup_enabled)
        self.backup_switch.toggled.connect(self.toggle_backup)
        sidebar_layout.addSpacing(8)
        sidebar_layout.addWidget(self.backup_switch)

        sidebar_layout.addStretch(1)

        self.theme_switch = QCheckBox("Light Mode")
        self.theme_switch.setChecked(self.cfg.get("theme", "Dark") == "Light")
        self.theme_switch.toggled.connect(self.toggle_theme)
        sidebar_layout.addWidget(self.theme_switch)

        root_layout.addWidget(self.sidebar)

        # -- MAIN AREA --
        main_container = QWidget()
        main_outer = QVBoxLayout(main_container)
        main_outer.setContentsMargins(12, 12, 12, 12)
        main_outer.setSpacing(10)

        self.main_frame = QFrame()
        self.main_frame.setObjectName("main_panel")
        main_layout = QVBoxLayout(self.main_frame)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(8)

        # -- TOP BAR (FILTERS) --
        filter_row_1 = QHBoxLayout()
        filter_row_1.setSpacing(10)

        self.search_entry = QLineEdit()
        self.search_entry.setPlaceholderText("🔍 Keyword Search (Body/Name)...")
        self.search_entry.setMinimumWidth(250)
        if self.cfg.get("last_search"):
            self.search_entry.setText(str(self.cfg.get("last_search", "")))
        self.search_entry.textChanged.connect(self.debounce_filter)
        filter_row_1.addWidget(self.search_entry)

        self.mobile_entry = QLineEdit()
        self.mobile_entry.setPlaceholderText("📱 Exact Number...")
        self.mobile_entry.setFixedWidth(170)
        if self.cfg.get("last_mobile"):
            self.mobile_entry.setText(str(self.cfg.get("last_mobile", "")))
        self.mobile_entry.textChanged.connect(self.debounce_filter)
        filter_row_1.addWidget(self.mobile_entry)

        self.sender_type_menu = QComboBox()
        self.sender_type_menu.addItems([
            "All Senders",
            "Saved Contacts",
            "Mobile Numbers",
            "Landline / Telemarketing",
            "Shortcodes / Alpha",
            "Unknown",
        ])
        self.sender_type_menu.setCurrentText(str(self.cfg.get("last_sender_type", "All Senders")))
        self.sender_type_menu.currentTextChanged.connect(self.apply_filters)
        filter_row_1.addWidget(self.sender_type_menu)

        self.lines_menu = QComboBox()
        self.lines_menu.addItems(["All Lengths", "1 Line (Short)", "2 Lines", "3+ Lines (Long)"])
        self.lines_menu.setCurrentText(str(self.cfg.get("last_lengths", "All Lengths")))
        self.lines_menu.currentTextChanged.connect(self.apply_filters)
        filter_row_1.addWidget(self.lines_menu)
        filter_row_1.addStretch(1)

        main_layout.addLayout(filter_row_1)

        filter_row_2 = QHBoxLayout()
        filter_row_2.setSpacing(8)

        self.category_menu = QComboBox()
        self.category_menu.addItems(["All Categories", "General", "OTP", "Transaction"])
        self.category_menu.setCurrentText(str(self.cfg.get("last_category", "All Categories")))
        self.category_menu.currentTextChanged.connect(self.apply_filters)
        filter_row_2.addWidget(self.category_menu)

        self.status_menu = QComboBox()
        self.status_menu.addItems(["All Statuses", "Inbox", "Sent", "Failed", "Draft", "Queued", "Outbox"])
        self.status_menu.setCurrentText(str(self.cfg.get("last_status", "All Statuses")))
        self.status_menu.currentTextChanged.connect(self.apply_filters)
        filter_row_2.addWidget(self.status_menu)

        self.btn_select_all = QPushButton("Select All")
        self.btn_select_all.clicked.connect(self.select_all_items)
        filter_row_2.addWidget(self.btn_select_all)

        self.btn_deselect_all = QPushButton("Unselect")
        self.btn_deselect_all.setObjectName("btn_deselect_all")
        self.btn_deselect_all.clicked.connect(self.deselect_all_items)
        filter_row_2.addWidget(self.btn_deselect_all)

        self.btn_reset_filters = QPushButton("🔄 Reset Filters")
        self.btn_reset_filters.setObjectName("btn_reset_filters")
        self.btn_reset_filters.clicked.connect(self.reset_filters)
        filter_row_2.addWidget(self.btn_reset_filters)

        filter_row_2.addStretch(1)

        self.stats_label = QLabel("Total: 0 | Displayed: 0")
        self.stats_label.setObjectName("stats_label")
        filter_row_2.addWidget(self.stats_label)

        main_layout.addLayout(filter_row_2)

        # -- TABLE --
        self.table_frame = QFrame()
        self.table_frame.setObjectName("table_frame")
        table_layout = QVBoxLayout(self.table_frame)
        table_layout.setContentsMargins(2, 2, 2, 2)

        self.columns = ("ID", "Type", "Category", "Sender Type", "Address", "Date", "Message")
        self.tree = QTableWidget(0, len(self.columns))
        self.tree.setHorizontalHeaderLabels(list(self.columns))
        self.tree.setAlternatingRowColors(True)
        self.tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        v_header = self.tree.verticalHeader()
        if v_header is not None:
            v_header.setVisible(False)
            v_header.setDefaultSectionSize(28)

        h_header = self.tree.horizontalHeader()
        if h_header is not None:
            h_header.sectionClicked.connect(self._on_header_clicked)
            h_header.setStretchLastSection(True)

        for idx, width in enumerate([60, 70, 80, 140, 150, 140, 350]):
            self.tree.setColumnWidth(idx, width)

        self.tree.cellDoubleClicked.connect(self.open_message_detail)
        table_layout.addWidget(self.tree)
        main_layout.addWidget(self.table_frame, stretch=1)

        # -- CONSOLE --
        self.console_frame = QFrame()
        self.console_frame.setObjectName("console_frame")
        self.console_frame.setFixedHeight(130)
        console_layout = QVBoxLayout(self.console_frame)
        console_layout.setContentsMargins(6, 6, 6, 6)

        self.console_textbox = QPlainTextEdit()
        self.console_textbox.setObjectName("console_textbox")
        self.console_textbox.setReadOnly(True)
        console_layout.addWidget(self.console_textbox)
        main_layout.addWidget(self.console_frame)

        # -- BOTTOM BAR --
        bottom_bar = QHBoxLayout()
        bottom_bar.setSpacing(10)

        self.btn_delete_selected = QPushButton("🗑️ Delete Selected")
        self.btn_delete_selected.setObjectName("btn_delete_selected")
        self.btn_delete_selected.clicked.connect(self.delete_selected)
        bottom_bar.addWidget(self.btn_delete_selected)

        self.btn_mark_read = QPushButton("✔️ Mark Selected as Read")
        self.btn_mark_read.setObjectName("btn_mark_read")
        self.btn_mark_read.clicked.connect(self.mark_selected_read)
        bottom_bar.addWidget(self.btn_mark_read)

        self.btn_delete_keyword = QPushButton("🧨 Delete ALL Filtered")
        self.btn_delete_keyword.setObjectName("btn_delete_keyword")
        self.btn_delete_keyword.clicked.connect(self.delete_displayed)
        bottom_bar.addWidget(self.btn_delete_keyword)

        self.btn_dedup_phone = QPushButton("🔍 Clean Phone Duplicates")
        self.btn_dedup_phone.setObjectName("btn_dedup_phone")
        self.btn_dedup_phone.clicked.connect(self.scan_and_remove_duplicates)
        bottom_bar.addWidget(self.btn_dedup_phone)

        bottom_bar.addStretch(1)

        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedWidth(200)
        self.progress_bar.setVisible(False)
        bottom_bar.addWidget(self.progress_bar)

        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("status_label")
        bottom_bar.addWidget(self.status_label)

        main_layout.addLayout(bottom_bar)
        main_outer.addWidget(self.main_frame)
        root_layout.addWidget(main_container, stretch=1)

    # --- UI Theme & Settings ---
    def toggle_backup(self, checked: bool) -> None:
        self.auto_backup_enabled = bool(checked)
        self.cfg["auto_backup_deletes"] = self.auto_backup_enabled
        AdbManager.save_config(self.cfg)

    def apply_theme(self, mode: str) -> None:
        app = QApplication.instance()
        if app is not None and isinstance(app, QApplication):
            app.setStyleSheet(_build_stylesheet(mode))
        else:
            self.setStyleSheet(_build_stylesheet(mode))

    def toggle_theme(self, checked: bool) -> None:
        mode = "Light" if checked else "Dark"
        self.apply_theme(mode)
        self.cfg["theme"] = mode
        AdbManager.save_config(self.cfg)

    # --- ADB Connection Methods ---
    def refresh_devices(self) -> None:
        devices = AdbManager.get_devices()
        self.device_menu.blockSignals(True)
        self.device_menu.clear()
        if devices:
            self.device_menu.addItems(devices)
            last_dev = self.cfg.get("last_device")
            chosen = last_dev if (last_dev and last_dev in devices) else devices[0]
            self.device_menu.setCurrentText(chosen)
            self.device_menu.blockSignals(False)
            self.current_device = chosen
            self.cfg["last_device"] = chosen
            AdbManager.save_config(self.cfg)
            self.log_console(f"Detected device(s): {', '.join(devices)}")
            self.status_label.setText(
                "Tap 'Allow USB Debugging' on phone!"
                if "(UNAUTHORIZED)" in self.current_device
                else f"Connected: {self.current_device}"
            )
        else:
            self.device_menu.addItem("No Device")
            self.device_menu.setCurrentText("No Device")
            self.device_menu.blockSignals(False)
            self.current_device = None
            self.status_label.setText("No ADB devices detected.")
            self.log_console("No active ADB connection found.")

    def connect_wireless_modal(self) -> None:
        ip, ok = QInputDialog.getText(
            self, "Wireless ADB", "Enter Device IP (e.g., 192.168.1.5:5555):"
        )
        if ok and ip.strip():
            self.log_console(f"Attempting connection to {ip.strip()}...")
            _success, out = AdbManager.connect_wireless(ip.strip())
            self.log_console(f"Wireless Connect: {out}")
            self.refresh_devices()

    def disconnect_wireless(self) -> None:
        _success, out = AdbManager.disconnect_wireless()
        self.log_console(f"Disconnected Network Devices: {out}")
        self.refresh_devices()

    def fix_permissions(self) -> None:
        if not self.current_device or "(UNAUTHORIZED)" in self.current_device:
            QMessageBox.critical(self, "Error", "Connect an authorized ADB device first.")
            return
        self.log_console("Requesting ADB shell SMS write permissions...")
        res = AdbManager.grant_sms_permissions(self.current_device)
        self.log_console(f"Permission grant log:\n{res}")

    def on_device_select(self, choice: str) -> None:
        self.current_device = choice if choice and choice != "No Device" else None
        if self.current_device:
            self.cfg["last_device"] = self.current_device
            AdbManager.save_config(self.cfg)

    # --- Progress ---
    def start_progress(self, text: str, mode: str = "indeterminate") -> None:
        if mode == "indeterminate":
            self.progress_bar.setRange(0, 0)
        else:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
        self.progress_bar.setVisible(True)
        self.status_label.setText(text)

    def stop_progress(self, text: str = "Ready") -> None:
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)
        self.status_label.setText(text)

    def _update_progress_determinate(self, current: int, total: int) -> None:
        percentage = int((current / total) * 100) if total > 0 else 0
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(percentage)
        self.status_label.setText(f"Processing {current} / {total} ({percentage}%)")

    # --- Data Retrieval & Filters ---
    def load_messages_threaded(self) -> None:
        if not self.current_device or "(UNAUTHORIZED)" in self.current_device:
            QMessageBox.critical(self, "Error", "No valid authorized device selected.")
            return
        self.start_progress("Querying Universal DB...", mode="indeterminate")
        self.log_console(f"Loading data from {self.current_device}...")

        worker = LoadMessagesWorker(self.current_device)
        worker.log_signal.connect(self.log_console)
        worker.status_signal.connect(self.update_status_threadsafe)
        worker.finished_signal.connect(self._on_messages_loaded)
        self._track_thread(worker)
        worker.start()

    def _on_messages_loaded(self, messages: list[dict[str, Any]], err_msg: str) -> None:
        self.messages = messages
        self.apply_filters()
        if messages:
            msg_count = len(self.messages)
            self.stop_progress(f"Loaded {msg_count} messages.")
            self.log_console(f"Successfully retrieved {msg_count} records.")
        else:
            self.stop_progress("0 messages fetched.")
            self.log_console(f"Fetch completed: 0 messages returned. ({err_msg})")

    def debounce_filter(self, _text: str = "") -> None:
        self._search_timer.start()

    def apply_filters(self, _arg: Any = None) -> None:
        query = self.search_entry.text().lower()
        mobile_query = self.mobile_entry.text().lower()
        sender_filter = self.sender_type_menu.currentText()
        cat_filter = self.category_menu.currentText()
        stat_filter = self.status_menu.currentText()
        line_filter = self.lines_menu.currentText()

        # Update saved filter preferences
        self.cfg["last_search"] = self.search_entry.text()
        self.cfg["last_mobile"] = self.mobile_entry.text()
        self.cfg["last_sender_type"] = sender_filter
        self.cfg["last_category"] = cat_filter
        self.cfg["last_status"] = stat_filter
        self.cfg["last_lengths"] = line_filter
        AdbManager.save_config(self.cfg)

        filtered: list[dict[str, Any]] = []
        for msg in self.messages:
            if sender_filter != "All Senders" and msg.get("sender_type") != sender_filter:
                continue
            if cat_filter != "All Categories" and msg.get("category") != cat_filter:
                continue
            if stat_filter != "All Statuses" and msg.get("type_str") != stat_filter:
                continue

            lines = msg.get("line_count", 1)
            if line_filter == "1 Line (Short)" and lines != 1:
                continue
            if line_filter == "2 Lines" and lines != 2:
                continue
            if line_filter == "3+ Lines (Long)" and lines < 3:
                continue

            if mobile_query and mobile_query.replace(" ", "") not in msg["address"].lower().replace(" ", ""):
                continue
            if query and query not in msg["body"].lower() and query not in msg["display_address"].lower():
                continue
            filtered.append(msg)

        self.filtered_messages = filtered
        self.update_table()

    def update_table(self) -> None:
        self.tree.setRowCount(0)
        self.tree.setRowCount(len(self.filtered_messages))
        center_cols = {0, 1, 2, 3}

        for row_idx, msg in enumerate(self.filtered_messages):
            values = (
                str(msg["id"]),
                str(msg["type_str"]),
                str(msg["category"]),
                str(msg["sender_type"]),
                str(msg["display_address"]),
                str(msg["date_readable"]),
                str(msg["body"]),
            )
            for col_idx, val in enumerate(values):
                item = QTableWidgetItem(val)
                if col_idx in center_cols:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                else:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                self.tree.setItem(row_idx, col_idx, item)

        self.stats_label.setText(f"Total: {len(self.messages)} | Displayed: {len(self.filtered_messages)}")

    def _on_header_clicked(self, logical_index: int) -> None:
        if 0 <= logical_index < len(self.columns):
            self._sort_by_column(self.columns[logical_index])

    def _sort_by_column(self, col: str) -> None:
        rev = not self._sort_reverse.get(col, False)
        self._sort_reverse[col] = rev
        field_map = {
            "ID": "id",
            "Type": "type_str",
            "Category": "category",
            "Sender Type": "sender_type",
            "Address": "display_address",
            "Date": "date_raw",
            "Message": "body",
        }
        key = field_map.get(col, "id")
        with contextlib.suppress(ValueError, TypeError, KeyError):
            if key in ("id", "date_raw"):
                self.filtered_messages.sort(
                    key=lambda m: int(m.get(key, 0)) if str(m.get(key, "")).isdigit() else 0,
                    reverse=rev,
                )
            else:
                self.filtered_messages.sort(key=lambda m: str(m.get(key, "")).lower(), reverse=rev)
        self.update_table()

    def _get_selected_row_indices(self) -> list[int]:
        sel_model = self.tree.selectionModel()
        if sel_model is None:
            return []
        return sorted({idx.row() for idx in sel_model.selectedRows()})

    def _get_row_values(self, row: int) -> tuple[str, ...]:
        return tuple(
            self.tree.item(row, c).text() if self.tree.item(row, c) is not None else ""
            for c in range(len(self.columns))
        )

    def select_all_items(self) -> None:
        self.tree.selectAll()

    def deselect_all_items(self) -> None:
        self.tree.clearSelection()

    def reset_filters(self) -> None:
        self.search_entry.blockSignals(True)
        self.mobile_entry.blockSignals(True)
        self.sender_type_menu.blockSignals(True)
        self.lines_menu.blockSignals(True)
        self.category_menu.blockSignals(True)
        self.status_menu.blockSignals(True)

        self.search_entry.clear()
        self.mobile_entry.clear()
        self.sender_type_menu.setCurrentText("All Senders")
        self.lines_menu.setCurrentText("All Lengths")
        self.category_menu.setCurrentText("All Categories")
        self.status_menu.setCurrentText("All Statuses")

        self.search_entry.blockSignals(False)
        self.mobile_entry.blockSignals(False)
        self.sender_type_menu.blockSignals(False)
        self.lines_menu.blockSignals(False)
        self.category_menu.blockSignals(False)
        self.status_menu.blockSignals(False)

        self.apply_filters()
        self.log_console("Filters reset to default (All Messages).")

    def open_message_detail(self, row: int = -1, _col: int = 0) -> None:
        if row < 0:
            rows = self._get_selected_row_indices()
            if not rows:
                return
            row = rows[0]
        if row >= self.tree.rowCount():
            return

        vals = self._get_row_values(row)
        dlg = QDialog(self)
        dlg.setWindowTitle(f"SMS Detail - ID #{vals[0]}")
        dlg.resize(550, 420)

        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(6)

        lbl_addr = QLabel(f"From/To: {vals[4]}")
        lbl_addr.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        layout.addWidget(lbl_addr)

        lbl_meta = QLabel(f"Status: {vals[1]}  |  Sender: {vals[3]}  |  Category: {vals[2]}")
        lbl_meta.setObjectName("muted_label")
        layout.addWidget(lbl_meta)

        lbl_date = QLabel(f"Date: {vals[5]}")
        layout.addWidget(lbl_date)

        txt = QPlainTextEdit()
        txt.setPlainText(vals[6])
        txt.setReadOnly(True)
        layout.addWidget(txt, stretch=1)

        btn_close = QPushButton("Close")
        btn_close.setObjectName("btn_cancel")
        btn_close.clicked.connect(dlg.accept)
        layout.addWidget(btn_close, alignment=Qt.AlignmentFlag.AlignRight)

        dlg.exec()

    # --- Actions (Export / Mark Read / Backup / Delete) ---
    def save_backup(self, records_to_backup: list[dict[str, Any]]) -> None:
        if not self.auto_backup_enabled or not records_to_backup:
            return
        AdbManager.ensure_dirs()
        backup_file = os.path.join(AdbManager.BACKUP_DIR, f"sms_backup_{datetime.now():%Y%m%d_%H%M%S}.json")
        try:
            with open(backup_file, "w", encoding="utf-8") as f:
                json.dump(records_to_backup, f, indent=2, ensure_ascii=False)
            self.log_console(f"Safety Backup: Saved {len(records_to_backup)} items to {backup_file}")
        except (OSError, TypeError) as exc:
            self.log_console(f"Backup Warning: Failed to write recovery file ({exc!s})")

    def export_data(self) -> None:
        messages_to_export = self.filtered_messages if self.filtered_messages else self.messages
        if not messages_to_export:
            QMessageBox.warning(
                self, "Warning", "No messages loaded to export. Please load messages from your device first."
            )
            return

        default_name = f"sms_database_{datetime.now():%Y%m%d_%H%M%S}.csv"
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export SMS Database",
            default_name,
            "CSV File (Standard) (*.csv);;JSON File (*.json)",
        )
        if not file_path:
            return

        worker = ExportWorker(file_path, messages_to_export)
        worker.finished_signal.connect(self._on_export_done)
        self._track_thread(worker)
        worker.start()

    def _on_export_done(self, ok: bool, detail: str, count: int) -> None:
        if ok:
            QMessageBox.information(self, "Export Successful", f"Saved {count} messages to:\n{detail}")
            self.log_console(f"Exported {count} records to {detail}")
        else:
            QMessageBox.critical(self, "Export Failed", detail)

    # --- Bulk SMS Creator Modal ---
    def open_bulk_sms_dialog(self) -> None:
        if not self.current_device or "(UNAUTHORIZED)" in self.current_device:
            QMessageBox.critical(self, "Error", "Please connect and select an authorized ADB device first.")
            return

        dlg = QDialog(self)
        dlg.setWindowTitle("✍️ Bulk SMS Creator - Direct to Phone")
        dlg.resize(700, 740)
        dlg.setModal(True)

        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(8)

        title_lbl = QLabel("Create SMS Entries (Direct phone database insertion)")
        title_lbl.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        layout.addWidget(title_lbl)

        sub_lbl = QLabel("Enter bulk numbers, date/time, and message. Each number gets an SMS entry created.")
        sub_lbl.setObjectName("muted_label")
        layout.addWidget(sub_lbl)

        lbl_nums = QLabel("Mobile Numbers (comma, space, or newline separated):")
        lbl_nums.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        layout.addWidget(lbl_nums)

        num_txt = QPlainTextEdit()
        num_txt.setFixedHeight(90)
        layout.addWidget(num_txt)

        count_lbl = QLabel("Detected Valid Numbers: 0")
        layout.addWidget(count_lbl)

        def update_number_count() -> None:
            raw = num_txt.toPlainText()
            tokens = [t.strip() for t in re.split(r"[\r\n,;]+", raw) if t.strip()]
            count_lbl.setText(f"Detected Valid Numbers: {len(tokens)}")

        num_txt.textChanged.connect(update_number_count)

        lbl_body = QLabel("SMS Content / Message Body:")
        lbl_body.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        layout.addWidget(lbl_body)

        msg_txt = QPlainTextEdit()
        msg_txt.setFixedHeight(110)
        layout.addWidget(msg_txt)

        date_grid = QGridLayout()
        date_lbl = QLabel("Date & Time (YYYY-MM-DD HH:MM:SS):")
        date_lbl.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        date_grid.addWidget(date_lbl, 0, 0)

        date_entry = QLineEdit(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        date_entry.setFixedWidth(220)
        date_grid.addWidget(date_entry, 1, 0)

        btn_now = QPushButton("Current Time")
        btn_now.clicked.connect(lambda: date_entry.setText(datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        date_grid.addWidget(btn_now, 1, 1)
        date_grid.setColumnStretch(2, 1)
        layout.addLayout(date_grid)

        status_grid = QGridLayout()
        status_lbl = QLabel("SMS Status:")
        status_lbl.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        status_grid.addWidget(status_lbl, 0, 0)

        status_menu = QComboBox()
        status_menu.addItems(["Received (Inbox)", "Sent", "Draft", "Outbox", "Failed", "Queued"])
        status_grid.addWidget(status_menu, 1, 0)

        read_switch = QCheckBox("Mark as Read")
        read_switch.setChecked(True)
        status_grid.addWidget(read_switch, 1, 1)
        status_grid.setColumnStretch(2, 1)
        layout.addLayout(status_grid)

        spacing_switch = QCheckBox("Offset consecutive messages by 30 seconds (avoids identical timestamps)")
        layout.addWidget(spacing_switch)

        layout.addStretch(1)

        def do_execute_create() -> None:
            raw_nums = num_txt.toPlainText()
            numbers = [n.strip() for n in re.split(r"[\r\n,;]+", raw_nums) if n.strip()]
            body = msg_txt.toPlainText().strip()
            date_str = date_entry.text().strip()

            if not numbers:
                QMessageBox.warning(dlg, "Input Required", "Please enter at least one mobile number.")
                return
            if not body:
                QMessageBox.warning(dlg, "Input Required", "Please enter SMS message body text.")
                return

            try:
                base_dt = datetime.strptime(date_str, "%Y-%m-%d %H:%M:%S")
                base_ts_ms = int(base_dt.timestamp() * 1000)
            except ValueError:
                QMessageBox.critical(
                    dlg,
                    "Invalid Date",
                    "Date format must be exactly YYYY-MM-DD HH:MM:SS\nExample: 2026-09-24 15:30:00",
                )
                return

            status_map = {
                "Received (Inbox)": 1,
                "Sent": 2,
                "Draft": 3,
                "Outbox": 4,
                "Failed": 5,
                "Queued": 6,
            }
            type_num = status_map.get(status_menu.currentText(), 1)
            is_read = 1 if read_switch.isChecked() else 0
            use_spacing = spacing_switch.isChecked()

            dlg.accept()
            total_numbers = len(numbers)
            self.start_progress(f"Creating {total_numbers} SMS entries on device...", mode="determinate")
            self.log_console(f"Starting bulk SMS injection: {total_numbers} numbers...")

            worker = BulkInsertWorker(
                self.current_device or "", numbers, body, type_num, base_ts_ms, is_read, use_spacing
            )
            worker.progress_signal.connect(self._update_progress_determinate)
            worker.log_signal.connect(self.log_console)
            worker.finished_signal.connect(self._on_bulk_insert_done)
            self._track_thread(worker)
            worker.start()

        btn_row = QHBoxLayout()
        btn_execute = QPushButton("🚀 Execute & Insert to Phone")
        btn_execute.setObjectName("btn_success")
        btn_execute.setMinimumHeight(40)
        btn_execute.clicked.connect(do_execute_create)
        btn_row.addWidget(btn_execute, stretch=1)

        btn_cancel = QPushButton("Cancel")
        btn_cancel.setObjectName("btn_cancel")
        btn_cancel.setMinimumHeight(40)
        btn_cancel.clicked.connect(dlg.reject)
        btn_row.addWidget(btn_cancel)
        layout.addLayout(btn_row)

        dlg.exec()

    def _on_bulk_insert_done(self, success_count: int, fail_count: int) -> None:
        self.log_console(f"Bulk creation complete: {success_count} inserted, {fail_count} failed.")
        QMessageBox.information(
            self,
            "Completed",
            f"Bulk SMS creation finished!\n\nSuccessfully inserted: {success_count}\nFailed: {fail_count}",
        )
        self.load_messages_threaded()

    # --- CSV Import Modal (Overwrite / Append with exact duplicate checking) ---
    def open_import_csv_dialog(self) -> None:
        if not self.current_device or "(UNAUTHORIZED)" in self.current_device:
            QMessageBox.critical(self, "Error", "Please connect and select an authorized ADB device first.")
            return

        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select SMS CSV File to Import",
            "",
            "CSV Files (*.csv);;All Files (*.*)",
        )
        if not file_path:
            return

        entries_to_import: list[dict[str, Any]] = []
        try:
            with open(file_path, mode="r", encoding="utf-8-sig", errors="ignore") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    addr = (
                        row.get("address")
                        or row.get("Address")
                        or row.get("number")
                        or row.get("Number")
                        or row.get("mobile")
                        or row.get("phone")
                        or ""
                    )
                    body = (
                        row.get("body")
                        or row.get("Body")
                        or row.get("message")
                        or row.get("Message")
                        or row.get("text")
                        or ""
                    )

                    if not addr.strip() or not body.strip():
                        continue

                    raw_id = row.get("id") or row.get("ID") or row.get("_id") or ""
                    type_num = row.get("type_num") or row.get("Type_Num") or row.get("type") or ""
                    type_str = row.get("type_str") or row.get("Type") or row.get("status") or ""
                    date_raw = row.get("date_raw") or row.get("Date_Raw") or row.get("date") or ""
                    read = row.get("read") or row.get("Read") or "1"
                    date_readable = row.get("date_readable") or row.get("Date") or ""

                    if not str(type_num).isdigit():
                        t_lower = str(type_str).lower()
                        if "sent" in t_lower:
                            final_type = 2
                        elif "draft" in t_lower:
                            final_type = 3
                        elif "outbox" in t_lower:
                            final_type = 4
                        elif "failed" in t_lower:
                            final_type = 5
                        elif "queue" in t_lower:
                            final_type = 6
                        else:
                            final_type = 1
                    else:
                        final_type = int(type_num)

                    if str(date_raw).isdigit() and int(date_raw) > 100000000000:
                        date_ms = int(date_raw)
                    elif str(date_raw).isdigit() and int(date_raw) > 100000000:
                        date_ms = int(date_raw) * 1000
                    elif date_readable:
                        try:
                            dt = datetime.strptime(date_readable.strip(), "%Y-%m-%d %H:%M:%S")
                            date_ms = int(dt.timestamp() * 1000)
                        except ValueError:
                            date_ms = int(time.time() * 1000)
                    else:
                        date_ms = int(time.time() * 1000)

                    read_int = 1 if str(read).strip() in ["1", "true", "True"] else 0

                    entries_to_import.append({
                        "id": str(raw_id).strip(),
                        "address": addr.strip(),
                        "body": body.strip(),
                        "type_num": final_type,
                        "date_ms": date_ms,
                        "read": read_int,
                    })
        except (OSError, csv.Error, KeyError) as exc:
            QMessageBox.critical(self, "CSV Read Error", f"Failed to read CSV:\n{exc!s}")
            return

        if not entries_to_import:
            QMessageBox.warning(self, "Warning", "No valid SMS rows with address & body found in the selected CSV.")
            return

        dlg = QDialog(self)
        dlg.setWindowTitle("📥 Import SMS CSV Options")
        dlg.resize(560, 420)
        dlg.setModal(True)

        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        title_lbl = QLabel("CSV Import Confirmation")
        title_lbl.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        layout.addWidget(title_lbl)

        info_lbl = QLabel(
            f"File: {os.path.basename(file_path)}\nTotal valid SMS rows to process: {len(entries_to_import)}"
        )
        layout.addWidget(info_lbl)

        mode_group = QButtonGroup(dlg)
        rb_append = QRadioButton("Append entries from CSV (Add new, keep existing phone SMS)")
        rb_append.setChecked(True)
        rb_overwrite = QRadioButton("Overwrite / Sync (Remove phone SMS that are NOT in CSV)")
        mode_group.addButton(rb_append)
        mode_group.addButton(rb_overwrite)
        layout.addWidget(rb_append)
        layout.addWidget(rb_overwrite)

        chk_dupes = QCheckBox("Check phone for exact duplicates (skip if address + body already exists)")
        chk_dupes.setChecked(True)
        layout.addWidget(chk_dupes)

        warn_box = QPlainTextEdit()
        warn_box.setReadOnly(True)
        warn_box.setFixedHeight(95)
        warn_box.setPlainText(
            "Notice:\n"
            "• 'Overwrite': Will delete phone SMS not present in the CSV file.\n"
            "• 'Append': Keeps all current SMS and only inserts items from CSV.\n"
            "• Duplicate prevention avoids creating duplicate records if an SMS with the same address and body is already on the phone."
        )
        layout.addWidget(warn_box)

        def start_import() -> None:
            mode = "overwrite" if rb_overwrite.isChecked() else "append"
            skip_duplicates = chk_dupes.isChecked()
            dlg.accept()

            if mode == "overwrite":
                ans = QMessageBox.question(
                    self,
                    "CRITICAL CONFIRMATION",
                    "You selected OVERWRITE.\nAny SMS currently on the phone that is NOT present in this CSV will be permanently DELETED from the phone.\n\nAre you sure you want to proceed?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                )
                if ans != QMessageBox.StandardButton.Yes:
                    return

            self.start_progress("Preparing CSV import...", mode="determinate")
            self.log_console(f"Starting CSV Import (Mode: {mode.upper()}, Skip duplicates: {skip_duplicates})...")
            worker = CsvImportWorker(self.current_device or "", entries_to_import, mode, skip_duplicates)
            worker.progress_signal.connect(self._update_progress_determinate)
            worker.log_signal.connect(self.log_console)
            worker.finished_signal.connect(self._on_csv_import_done)
            self._track_thread(worker)
            worker.start()

        btn_box = QHBoxLayout()
        btn_ok = QPushButton("Start Import")
        btn_ok.setObjectName("btn_success")
        btn_ok.setMinimumHeight(36)
        btn_ok.clicked.connect(start_import)
        btn_box.addWidget(btn_ok, stretch=1)

        btn_cancel = QPushButton("Cancel")
        btn_cancel.setObjectName("btn_cancel")
        btn_cancel.setMinimumHeight(36)
        btn_cancel.clicked.connect(dlg.reject)
        btn_box.addWidget(btn_cancel)
        layout.addLayout(btn_box)

        dlg.exec()

    def _on_csv_import_done(self, inserted_count: int, skipped_count: int, fail_count: int) -> None:
        summary = (
            f"CSV Import Finished!\n\nInserted: {inserted_count}\n"
            f"Skipped (Duplicates): {skipped_count}\nFailed: {fail_count}"
        )
        self.log_console(summary.replace("\n", " "))
        QMessageBox.information(self, "Import Complete", summary)
        self.load_messages_threaded()

    # --- Phone Duplicate SMS Scanner & Cleaner ---
    def scan_and_remove_duplicates(self) -> None:
        if not self.current_device or "(UNAUTHORIZED)" in self.current_device:
            QMessageBox.critical(self, "Error", "Please connect and select an authorized ADB device first.")
            return

        ans = QMessageBox.question(
            self,
            "Check Duplicates",
            "Scan phone SMS database for exact duplicate messages (identical phone number and identical text) and safely remove redundant copies?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return

        self.start_progress("Scanning phone for duplicate SMS entries...", mode="indeterminate")
        self.log_console("Starting exact duplicate scan across phone database...")

        worker = DedupScanWorker(self.current_device)
        worker.finished_signal.connect(self._on_dedup_scan_done)
        self._track_thread(worker)
        worker.start()

    def _on_dedup_scan_done(self, duplicate_ids: list[str]) -> None:
        if not duplicate_ids:
            self.stop_progress("No duplicates found.")
            self.log_console("Duplicate check complete: 0 duplicate entries found.")
            QMessageBox.information(self, "Duplicates Clean", "No duplicate SMS records found on your phone!")
            return

        dupe_count = len(duplicate_ids)
        self.log_console(f"Found {dupe_count} exact duplicate SMS records on phone.")

        ans = QMessageBox.question(
            self,
            "Duplicates Found",
            f"Found {dupe_count} duplicate SMS entries.\n\nKeep the original and delete the {dupe_count} redundant copies?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            self.stop_progress("Duplicate deletion cancelled.")
            return

        self.start_progress(f"Removing {dupe_count} duplicates...", mode="determinate")
        worker = DedupDeleteWorker(self.current_device or "", duplicate_ids)
        worker.progress_signal.connect(self._update_progress_determinate)
        worker.finished_signal.connect(self._on_dedup_delete_done)
        self._track_thread(worker)
        worker.start()

    def _on_dedup_delete_done(self, dupe_count: int) -> None:
        self.log_console(f"Successfully purged {dupe_count} duplicate SMS records.")
        QMessageBox.information(self, "Duplicates Removed", f"Cleaned {dupe_count} duplicate SMS entries from your phone.")
        self.load_messages_threaded()

    def mark_selected_read(self) -> None:
        selected_rows = self._get_selected_row_indices()
        if not selected_rows:
            QMessageBox.warning(self, "Warning", "No messages selected.")
            return
        target_ids = [
            self._get_row_values(r)[0]
            for r in selected_rows
            if self._get_row_values(r)[0] != "ERR"
        ]
        self.log_console(f"Marking {len(target_ids)} items as read...")

        worker = MarkReadWorker(self.current_device or "", target_ids)
        worker.log_signal.connect(self.log_console)
        self._track_thread(worker)
        worker.start()

    def delete_selected(self) -> None:
        selected_rows = self._get_selected_row_indices()
        if not selected_rows:
            QMessageBox.warning(self, "Warning", "No messages selected.")
            return

        ans = QMessageBox.question(
            self,
            "Confirm Deletion",
            f"Permanently delete {len(selected_rows)} selected messages?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return

        targets_to_backup: list[dict[str, Any]] = []
        target_ids: list[str] = []
        for row in selected_rows:
            vals = self._get_row_values(row)
            if vals[0] == "ERR":
                continue
            target_ids.append(vals[0])
            targets_to_backup.append({
                "id": vals[0],
                "type": vals[1],
                "category": vals[2],
                "sender_type": vals[3],
                "address": vals[4],
                "date": vals[5],
                "body": vals[6],
            })

        self.save_backup(targets_to_backup)
        self.start_progress("Starting batch deletion...", mode="determinate")
        self.log_console(f"Initializing batch deletion for {len(target_ids)} messages...")

        worker = DeleteBatchWorker(self.current_device or "", target_ids, len(self.messages))
        worker.progress_signal.connect(self._update_progress_determinate)
        worker.log_signal.connect(self.log_console)
        worker.sanity_warning_signal.connect(lambda m: QMessageBox.warning(self, "Deletion Blocked", m))
        worker.finished_signal.connect(self.load_messages_threaded)
        self._track_thread(worker)
        worker.start()

    def delete_displayed(self) -> None:
        valid_items = [msg for msg in self.filtered_messages if msg["id"] != "ERR"]
        match_count = len(valid_items)
        if match_count == 0:
            QMessageBox.warning(self, "Warning", "No valid messages to delete.")
            return

        ans = QMessageBox.question(
            self,
            "CRITICAL WARNING",
            f"Delete ALL {match_count} currently displayed valid messages?\n\nProceed?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return

        self.save_backup(valid_items)
        target_ids = [msg["id"] for msg in valid_items]
        self.start_progress(f"Deleting {match_count} displayed items...", mode="determinate")
        self.log_console(f"Sending shell command to purge {match_count} displayed IDs.")

        worker = DeleteBatchWorker(self.current_device or "", target_ids, len(self.messages))
        worker.progress_signal.connect(self._update_progress_determinate)
        worker.log_signal.connect(self.log_console)
        worker.sanity_warning_signal.connect(lambda m: QMessageBox.warning(self, "Deletion Blocked", m))
        worker.finished_signal.connect(self.load_messages_threaded)
        self._track_thread(worker)
        worker.start()


if __name__ == "__main__":
    if "--version" in sys.argv:
        print("ADB SMS Manager Pro v2.5.0 (Standalone & Self-Healing)")
        sys.exit(0)
    request_elevation()
    qt_app = QApplication(sys.argv)
    window = SMSManagerApp()
    window.show()
    sys.exit(qt_app.exec())
