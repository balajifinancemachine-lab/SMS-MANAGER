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
📱 ADB SMS MANAGER PRO — Standalone CustomTkinter Edition
================================================================================
A fully autonomous, multi-feature Android SMS orchestration suite.
Operates 100% standalone anywhere on any Windows system with dynamic
dependency bootstrapping (CustomTkinter and Google Platform-Tools ADB).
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
import threading
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Any, ClassVar

# ==============================================================================
# AUTO-SETUP & DEPENDENCY BOOTSTRAPPER (Self-Healing)
# ==============================================================================
_REQUIRED = {
    "customtkinter": "customtkinter",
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

import customtkinter as ctk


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
# MAIN GUI APPLICATION
# ==============================================================================
class SMSManagerApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.title("ADB SMS Manager Pro - Ultimate All-Inclusive")
        self.geometry("1450x880")
        ctk.set_appearance_mode("Dark")
        ctk.set_default_color_theme("blue")

        self.messages: list[dict[str, Any]] = []
        self.filtered_messages: list[dict[str, Any]] = []
        self.current_device: str | None = None
        self.auto_backup_enabled: bool = True
        self._search_timer: Any = None
        self._sort_reverse: dict[str, bool] = {}

        self.setup_ui()
        self.log_console("Initializing environment...")
        self.log_console("Running with elevated rights." if is_admin() else "Running under standard user rights.")
        self.start_progress("Initializing ADB Engine...", mode="indeterminate")
        threading.Thread(target=self._setup_adb, daemon=True).start()

    def _setup_adb(self) -> None:
        try:
            success, msg = AdbManager.ensure_adb(progress_callback=self.update_status_threadsafe)
            if success:
                self.after(0, lambda: self.stop_progress("ADB Ready."))
                self.after(0, self.refresh_devices)
            else:
                self.after(0, lambda: self.stop_progress(f"ADB Error: {msg}"))
                self.after(0, lambda m=msg: messagebox.showerror("Setup Error", m))
        except (OSError, RuntimeError) as exc:
            err_msg = str(exc)
            self.after(0, lambda m=err_msg: self.log_console(f"ADB setup error: {m}"))

    def update_status_threadsafe(self, text: str) -> None:
        self.after(0, lambda: self.status_label.configure(text=text))
        self.after(0, lambda: self.log_console(text))

    def log_console(self, msg: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.console_textbox.configure(state="normal")
        self.console_textbox.insert("end", f"[{timestamp}] {msg}\n")
        self.console_textbox.see("end")
        self.console_textbox.configure(state="disabled")

    def setup_ui(self) -> None:
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # -- SIDEBAR --
        self.sidebar = ctk.CTkFrame(self, width=250, corner_radius=0)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_rowconfigure(13, weight=1)

        self.logo_label = ctk.CTkLabel(self.sidebar, text="SMS Ultimate API", font=ctk.CTkFont(size=22, weight="bold"))
        self.logo_label.grid(row=0, column=0, padx=15, pady=(20, 10))

        self.device_var = ctk.StringVar(value="No Device")
        self.device_menu = ctk.CTkOptionMenu(self.sidebar, variable=self.device_var, command=self.on_device_select)
        self.device_menu.grid(row=1, column=0, padx=15, pady=6)

        self.btn_refresh = ctk.CTkButton(self.sidebar, text="🔄 Refresh Devices", command=self.refresh_devices)
        self.btn_refresh.grid(row=2, column=0, padx=15, pady=5)

        self.btn_wireless = ctk.CTkButton(
            self.sidebar,
            text="📶 Connect Wireless",
            fg_color="#3498DB",
            hover_color="#2980B9",
            command=self.connect_wireless_modal,
        )
        self.btn_wireless.grid(row=3, column=0, padx=15, pady=5)

        self.btn_disconnect = ctk.CTkButton(
            self.sidebar,
            text="❌ Disconnect All IP",
            fg_color="#E67E22",
            hover_color="#D35400",
            command=self.disconnect_wireless,
        )
        self.btn_disconnect.grid(row=4, column=0, padx=15, pady=5)

        self.btn_perm_fix = ctk.CTkButton(
            self.sidebar,
            text="🛡️ Fix Permissions",
            fg_color="#27AE60",
            hover_color="#1E8449",
            command=self.fix_permissions,
        )
        self.btn_perm_fix.grid(row=5, column=0, padx=15, pady=5)

        self.btn_load_sms = ctk.CTkButton(self.sidebar, text="📩 Load Messages", command=self.load_messages_threaded)
        self.btn_load_sms.grid(row=6, column=0, padx=15, pady=5)

        # -- Bulk SMS Creation & CSV Features --
        self.btn_create_sms = ctk.CTkButton(
            self.sidebar,
            text="✍️ Bulk SMS Creator",
            fg_color="#16A085",
            hover_color="#117A65",
            command=self.open_bulk_sms_dialog,
        )
        self.btn_create_sms.grid(row=7, column=0, padx=15, pady=5)

        self.btn_import_csv = ctk.CTkButton(
            self.sidebar,
            text="📥 Import SMS (CSV)",
            fg_color="#2980B9",
            hover_color="#1F618D",
            command=self.open_import_csv_dialog,
        )
        self.btn_import_csv.grid(row=8, column=0, padx=15, pady=5)

        self.btn_export = ctk.CTkButton(self.sidebar, text="💾 Export / Download CSV", command=self.export_data)
        self.btn_export.grid(row=9, column=0, padx=15, pady=5)

        self.cfg = AdbManager.load_config()
        self.auto_backup_enabled = bool(self.cfg.get("auto_backup_deletes", True))

        self.backup_switch = ctk.CTkSwitch(self.sidebar, text="Auto Backup Deletes", command=self.toggle_backup)
        if self.auto_backup_enabled:
            self.backup_switch.select()
        else:
            self.backup_switch.deselect()
        self.backup_switch.grid(row=10, column=0, padx=15, pady=12)

        self.theme_switch = ctk.CTkSwitch(self.sidebar, text="Light Mode", command=self.toggle_theme)
        if self.cfg.get("theme", "Dark") == "Light":
            self.theme_switch.select()
        else:
            self.theme_switch.deselect()
        self.theme_switch.grid(row=14, column=0, padx=15, pady=15)

        # -- MAIN AREA --
        self.main_frame = ctk.CTkFrame(self)
        self.main_frame.grid(row=0, column=1, padx=10, pady=10, sticky="nsew")
        self.main_frame.grid_rowconfigure(2, weight=1)
        self.main_frame.grid_columnconfigure(0, weight=1)

        # -- TOP BAR (FILTERS) --
        self.top_bar = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.top_bar.grid(row=0, column=0, padx=10, pady=5, sticky="ew")

        self.filter_row_1 = ctk.CTkFrame(self.top_bar, fg_color="transparent")
        self.filter_row_1.pack(fill="x", pady=2)

        self.search_entry = ctk.CTkEntry(
            self.filter_row_1, placeholder_text="🔍 Keyword Search (Body/Name)...", width=250
        )
        if self.cfg.get("last_search"):
            self.search_entry.insert(0, self.cfg.get("last_search", ""))
        self.search_entry.pack(side="left", padx=(0, 10))
        self.search_entry.bind("<KeyRelease>", self.debounce_filter)

        self.mobile_entry = ctk.CTkEntry(self.filter_row_1, placeholder_text="📱 Exact Number...", width=160)
        if self.cfg.get("last_mobile"):
            self.mobile_entry.insert(0, self.cfg.get("last_mobile", ""))
        self.mobile_entry.pack(side="left", padx=(0, 10))
        self.mobile_entry.bind("<KeyRelease>", self.debounce_filter)

        self.sender_type_var = ctk.StringVar(value=self.cfg.get("last_sender_type", "All Senders"))
        self.sender_type_menu = ctk.CTkOptionMenu(
            self.filter_row_1,
            variable=self.sender_type_var,
            values=[
                "All Senders",
                "Saved Contacts",
                "Mobile Numbers",
                "Landline / Telemarketing",
                "Shortcodes / Alpha",
                "Unknown",
            ],
            command=self.apply_filters,
        )
        self.sender_type_menu.pack(side="left", padx=(0, 10))

        self.lines_var = ctk.StringVar(value=self.cfg.get("last_lengths", "All Lengths"))
        self.lines_menu = ctk.CTkOptionMenu(
            self.filter_row_1,
            variable=self.lines_var,
            values=["All Lengths", "1 Line (Short)", "2 Lines", "3+ Lines (Long)"],
            command=self.apply_filters,
        )
        self.lines_menu.pack(side="left", padx=(0, 10))

        self.filter_row_2 = ctk.CTkFrame(self.top_bar, fg_color="transparent")
        self.filter_row_2.pack(fill="x", pady=5)

        self.category_var = ctk.StringVar(value=self.cfg.get("last_category", "All Categories"))
        self.category_menu = ctk.CTkOptionMenu(
            self.filter_row_2,
            variable=self.category_var,
            values=["All Categories", "General", "OTP", "Transaction"],
            command=self.apply_filters,
        )
        self.category_menu.pack(side="left", padx=(0, 10))

        self.status_var = ctk.StringVar(value=self.cfg.get("last_status", "All Statuses"))
        self.status_menu = ctk.CTkOptionMenu(
            self.filter_row_2,
            variable=self.status_var,
            values=["All Statuses", "Inbox", "Sent", "Failed", "Draft", "Queued", "Outbox"],
            command=self.apply_filters,
        )
        self.status_menu.pack(side="left", padx=(0, 10))

        self.btn_select_all = ctk.CTkButton(self.filter_row_2, text="Select All", width=70, command=self.select_all_items)
        self.btn_select_all.pack(side="left", padx=3)

        self.btn_deselect_all = ctk.CTkButton(
            self.filter_row_2, text="Unselect", width=65, fg_color="#555", hover_color="#444", command=self.deselect_all_items
        )
        self.btn_deselect_all.pack(side="left", padx=3)

        self.btn_reset_filters = ctk.CTkButton(
            self.filter_row_2,
            text="🔄 Reset Filters",
            width=95,
            fg_color="#4A235A",
            hover_color="#5B2C6F",
            command=self.reset_filters,
        )
        self.btn_reset_filters.pack(side="left", padx=5)

        self.stats_label = ctk.CTkLabel(self.filter_row_2, text="Total: 0 | Displayed: 0", font=ctk.CTkFont(weight="bold"))
        self.stats_label.pack(side="right", padx=5)

        # -- TREEVIEW (TABLE) --
        self.table_frame = ctk.CTkFrame(self.main_frame)
        self.table_frame.grid(row=2, column=0, padx=10, pady=(0, 5), sticky="nsew")

        self.style = ttk.Style()
        self.apply_table_theme("Dark")

        columns = ("ID", "Type", "Category", "Sender Type", "Address", "Date", "Message")
        self.tree = ttk.Treeview(self.table_frame, columns=columns, show="headings", selectmode="extended")

        for col, width in zip(columns, [60, 70, 80, 140, 150, 130, 350], strict=False):
            self.tree.heading(col, text=col, command=lambda c=col: self._sort_by_column(c))
            self.tree.column(col, width=width, anchor="center" if col in ["ID", "Type", "Category", "Sender Type"] else "w")

        self.tree.bind("<Double-1>", self.open_message_detail)

        self.scrollbar = ttk.Scrollbar(self.table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscroll=self.scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        # -- CONSOLE --
        self.console_frame = ctk.CTkFrame(self.main_frame, height=130)
        self.console_frame.grid(row=3, column=0, padx=10, pady=5, sticky="ew")

        self.console_textbox = ctk.CTkTextbox(self.console_frame, height=100, font=ctk.CTkFont(family="Consolas", size=12))
        self.console_textbox.pack(fill="both", expand=True, padx=5, pady=5)
        self.console_textbox.configure(state="disabled")

        # -- BOTTOM BAR --
        self.bottom_bar = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.bottom_bar.grid(row=4, column=0, padx=10, pady=10, sticky="ew")

        self.btn_delete_selected = ctk.CTkButton(
            self.bottom_bar,
            text="🗑️ Delete Selected",
            fg_color="#C0392B",
            hover_color="#922B21",
            command=self.delete_selected,
        )
        self.btn_delete_selected.pack(side="left", padx=(0, 10))

        self.btn_mark_read = ctk.CTkButton(
            self.bottom_bar,
            text="✔️ Mark Selected as Read",
            fg_color="#2980B9",
            hover_color="#1F618D",
            command=self.mark_selected_read,
        )
        self.btn_mark_read.pack(side="left", padx=(0, 10))

        self.btn_delete_keyword = ctk.CTkButton(
            self.bottom_bar,
            text="🧨 Delete ALL Filtered",
            fg_color="#8E44AD",
            hover_color="#732D91",
            command=self.delete_displayed,
        )
        self.btn_delete_keyword.pack(side="left", padx=(0, 10))

        self.btn_dedup_phone = ctk.CTkButton(
            self.bottom_bar,
            text="🔍 Clean Phone Duplicates",
            fg_color="#D35400",
            hover_color="#BA4A00",
            command=self.scan_and_remove_duplicates,
        )
        self.btn_dedup_phone.pack(side="left")

        self.progress_bar = ctk.CTkProgressBar(self.bottom_bar, width=200)
        self.progress_bar.set(0)

        self.status_label = ctk.CTkLabel(self.bottom_bar, text="Ready", font=ctk.CTkFont(weight="bold"))
        self.status_label.pack(side="right")

    # --- UI Theme & Settings ---
    def toggle_backup(self) -> None:
        self.auto_backup_enabled = bool(self.backup_switch.get())
        self.cfg["auto_backup_deletes"] = self.auto_backup_enabled
        AdbManager.save_config(self.cfg)

    def apply_table_theme(self, mode: str) -> None:
        self.style.theme_use("default")
        bg_color, fg_color, selected_bg = (
            ("#2b2b2b", "white", "#1f538d") if mode == "Dark" else ("#f0f0f0", "black", "#3a7ebf")
        )
        self.style.configure(
            "Treeview",
            background=bg_color,
            foreground=fg_color,
            fieldbackground=bg_color,
            rowheight=28,
            borderwidth=0,
        )
        self.style.map("Treeview", background=[("selected", selected_bg)])
        self.style.configure(
            "Treeview.Heading",
            background=bg_color,
            foreground=fg_color,
            font=("Helvetica", 10, "bold"),
        )

    def toggle_theme(self) -> None:
        mode = "Light" if self.theme_switch.get() == 1 else "Dark"
        ctk.set_appearance_mode(mode)
        self.apply_table_theme(mode)
        self.cfg["theme"] = mode
        AdbManager.save_config(self.cfg)

    # --- ADB Connection Methods ---
    def refresh_devices(self) -> None:
        devices = AdbManager.get_devices()
        if devices:
            self.device_menu.configure(values=devices)
            last_dev = self.cfg.get("last_device")
            chosen = last_dev if (last_dev and last_dev in devices) else devices[0]
            self.device_var.set(chosen)
            self.current_device = chosen
            self.cfg["last_device"] = chosen
            AdbManager.save_config(self.cfg)
            self.log_console(f"Detected device(s): {', '.join(devices)}")
            self.status_label.configure(
                text=(
                    "Tap 'Allow USB Debugging' on phone!"
                    if "(UNAUTHORIZED)" in self.current_device
                    else f"Connected: {self.current_device}"
                )
            )
        else:
            self.device_menu.configure(values=["No Device"])
            self.device_var.set("No Device")
            self.current_device = None
            self.status_label.configure(text="No ADB devices detected.")
            self.log_console("No active ADB connection found.")

    def connect_wireless_modal(self) -> None:
        ip = simpledialog.askstring("Wireless ADB", "Enter Device IP (e.g., 192.168.1.5:5555):", parent=self)
        if ip:
            self.log_console(f"Attempting connection to {ip}...")
            _success, out = AdbManager.connect_wireless(ip)
            self.log_console(f"Wireless Connect: {out}")
            self.refresh_devices()

    def disconnect_wireless(self) -> None:
        _success, out = AdbManager.disconnect_wireless()
        self.log_console(f"Disconnected Network Devices: {out}")
        self.refresh_devices()

    def fix_permissions(self) -> None:
        if not self.current_device or "(UNAUTHORIZED)" in self.current_device:
            messagebox.showerror("Error", "Connect an authorized ADB device first.")
            return
        self.log_console("Requesting ADB shell SMS write permissions...")
        res = AdbManager.grant_sms_permissions(self.current_device)
        self.log_console(f"Permission grant log:\n{res}")

    def on_device_select(self, choice: str) -> None:
        self.current_device = choice if choice != "No Device" else None
        if self.current_device:
            self.cfg["last_device"] = self.current_device
            AdbManager.save_config(self.cfg)

    # --- Progress ---
    def start_progress(self, text: str, mode: str = "indeterminate") -> None:
        self.progress_bar.configure(mode=mode)
        if mode == "indeterminate":
            self.progress_bar.start()
        else:
            self.progress_bar.set(0)
        self.progress_bar.pack(side="right", padx=15)
        self.status_label.configure(text=text)
        self.update_idletasks()

    def stop_progress(self, text: str = "Ready") -> None:
        if self.progress_bar.cget("mode") == "indeterminate":
            self.progress_bar.stop()
        self.progress_bar.pack_forget()
        self.status_label.configure(text=text)
        self.update_idletasks()

    def _update_progress_determinate(self, current: int, total: int) -> None:
        percentage = current / total if total > 0 else 0
        self.progress_bar.set(percentage)
        self.status_label.configure(text=f"Processing {current} / {total} ({int(percentage * 100)}%)")
        self.update_idletasks()

    # --- Data Retrieval & Filters ---
    def load_messages_threaded(self) -> None:
        if not self.current_device or "(UNAUTHORIZED)" in self.current_device:
            messagebox.showerror("Error", "No valid authorized device selected.")
            return
        self.start_progress("Querying Universal DB...", mode="indeterminate")
        self.log_console(f"Loading data from {self.current_device}...")
        threading.Thread(target=self._load_messages_task, daemon=True).start()

    def _load_messages_task(self) -> None:
        self.after(0, lambda: self.log_console("Fetching contact name dictionary..."))
        contacts_map = AdbManager.fetch_contacts(self.current_device or "")
        map_size = len(contacts_map)
        self.after(0, lambda m=map_size: self.log_console(f"Mapped {m} contact numbers."))

        messages, err_msg = AdbManager.fetch_sms(
            self.current_device or "", contacts_map, progress_callback=self.update_status_threadsafe
        )
        self.messages = messages

        self.after(0, self.apply_filters)
        if messages:
            msg_count = len(self.messages)
            self.after(0, lambda c=msg_count: self.stop_progress(f"Loaded {c} messages."))
            self.after(0, lambda c=msg_count: self.log_console(f"Successfully retrieved {c} records."))
        else:
            self.after(0, lambda: self.stop_progress("0 messages fetched."))
            self.after(0, lambda e=err_msg: self.log_console(f"Fetch completed: 0 messages returned. ({e})"))

    def debounce_filter(self, event: Any = None) -> None:
        if self._search_timer:
            self.after_cancel(self._search_timer)
        self._search_timer = self.after(300, self.apply_filters)

    def apply_filters(self, event: Any = None) -> None:
        query, mobile_query = self.search_entry.get().lower(), self.mobile_entry.get().lower()
        sender_filter = self.sender_type_var.get()
        cat_filter = self.category_var.get()
        stat_filter = self.status_var.get()
        line_filter = self.lines_var.get()

        # Update saved filter preferences
        self.cfg["last_search"] = self.search_entry.get()
        self.cfg["last_mobile"] = self.mobile_entry.get()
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
        self.tree.delete(*self.tree.get_children())
        for msg in self.filtered_messages:
            self.tree.insert(
                "",
                "end",
                values=(
                    msg["id"],
                    msg["type_str"],
                    msg["category"],
                    msg["sender_type"],
                    msg["display_address"],
                    msg["date_readable"],
                    msg["body"],
                ),
            )
        self.stats_label.configure(text=f"Total: {len(self.messages)} | Displayed: {len(self.filtered_messages)}")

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

    def select_all_items(self) -> None:
        for item in self.tree.get_children():
            self.tree.selection_add(item)

    def deselect_all_items(self) -> None:
        for item in self.tree.get_children():
            self.tree.selection_remove(item)

    def reset_filters(self) -> None:
        self.search_entry.delete(0, "end")
        self.mobile_entry.delete(0, "end")
        self.sender_type_var.set("All Senders")
        self.lines_var.set("All Lengths")
        self.category_var.set("All Categories")
        self.status_var.set("All Statuses")
        self.apply_filters()
        self.log_console("Filters reset to default (All Messages).")

    def open_message_detail(self, event: Any = None) -> None:
        item = self.tree.selection()
        if not item:
            return
        vals = self.tree.item(item[0], "values")

        top = ctk.CTkToplevel(self)
        top.title(f"SMS Detail - ID #{vals[0]}")
        top.geometry("550x420")
        top.attributes("-topmost", True)

        ctk.CTkLabel(top, text=f"From/To: {vals[4]}", font=ctk.CTkFont(weight="bold")).pack(
            anchor="w", padx=15, pady=(15, 2)
        )
        ctk.CTkLabel(
            top,
            text=f"Status: {vals[1]}  |  Sender: {vals[3]}  |  Category: {vals[2]}",
            font=ctk.CTkFont(size=11, slant="italic"),
        ).pack(anchor="w", padx=15, pady=(0, 2))
        ctk.CTkLabel(top, text=f"Date: {vals[5]}", font=ctk.CTkFont(size=11)).pack(anchor="w", padx=15, pady=(0, 10))

        txt = ctk.CTkTextbox(top, width=500, height=260)
        txt.pack(padx=15, pady=5, fill="both", expand=True)
        txt.insert("1.0", vals[6])
        txt.configure(state="disabled")

    # --- Actions (Export / Mark Read / Backup / Delete) ---
    def save_backup(self, records_to_backup: list[dict[str, Any]]) -> None:
        if not self.auto_backup_enabled or not records_to_backup:
            return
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
            messagebox.showwarning(
                "Warning", "No messages loaded to export. Please load messages from your device first."
            )
            return

        file_path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            initialfile=f"sms_database_{datetime.now():%Y%m%d_%H%M%S}.csv",
            filetypes=[("CSV File (Standard)", "*.csv"), ("JSON File", "*.json")],
        )
        if not file_path:
            return
        threading.Thread(target=self._export_task, args=(file_path, messages_to_export), daemon=True).start()

    def _export_task(self, file_path: str, data_records: list[dict[str, Any]]) -> None:
        try:
            if file_path.endswith(".csv"):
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
                with open(file_path, mode="w", newline="", encoding="utf-8-sig") as f:
                    writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
                    writer.writeheader()
                    for r in data_records:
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
                with open(file_path, mode="w", encoding="utf-8") as f:
                    json.dump(data_records, f, indent=2, ensure_ascii=False)
            rec_count = len(data_records)
            self.after(
                0,
                lambda p=file_path, c=rec_count: messagebox.showinfo(
                    "Export Successful", f"Saved {c} messages to:\n{p}"
                ),
            )
            self.after(0, lambda p=file_path, c=rec_count: self.log_console(f"Exported {c} records to {p}"))
        except (OSError, csv.Error, TypeError) as exc:
            err_msg = str(exc)
            self.after(0, lambda m=err_msg: messagebox.showerror("Export Failed", m))

    # --- Bulk SMS Creator Modal ---
    def open_bulk_sms_dialog(self) -> None:
        if not self.current_device or "(UNAUTHORIZED)" in self.current_device:
            messagebox.showerror("Error", "Please connect and select an authorized ADB device first.")
            return

        dlg = ctk.CTkToplevel(self)
        dlg.title("✍️ Bulk SMS Creator - Direct to Phone")
        dlg.geometry("700x740")
        dlg.attributes("-topmost", True)
        dlg.grab_set()

        ctk.CTkLabel(
            dlg, text="Create SMS Entries (Direct phone database insertion)", font=ctk.CTkFont(size=16, weight="bold")
        ).pack(anchor="w", padx=20, pady=(15, 2))
        ctk.CTkLabel(
            dlg,
            text="Enter bulk numbers, date/time, and message. Each number gets an SMS entry created.",
            font=ctk.CTkFont(size=12, slant="italic"),
        ).pack(anchor="w", padx=20, pady=(0, 10))

        lbl_nums = ctk.CTkLabel(
            dlg, text="Mobile Numbers (comma, space, or newline separated):", font=ctk.CTkFont(weight="bold")
        )
        lbl_nums.pack(anchor="w", padx=20, pady=(5, 2))

        num_txt = ctk.CTkTextbox(dlg, height=90)
        num_txt.pack(fill="x", padx=20, pady=(0, 5))

        count_lbl = ctk.CTkLabel(dlg, text="Detected Valid Numbers: 0", font=ctk.CTkFont(size=12))
        count_lbl.pack(anchor="w", padx=20, pady=(0, 5))

        def update_number_count(event: Any = None) -> None:
            raw = num_txt.get("1.0", "end")
            tokens = [t.strip() for t in re.split(r"[\r\n,;]+", raw) if t.strip()]
            count_lbl.configure(text=f"Detected Valid Numbers: {len(tokens)}")

        num_txt.bind("<KeyRelease>", update_number_count)

        ctk.CTkLabel(dlg, text="SMS Content / Message Body:", font=ctk.CTkFont(weight="bold")).pack(
            anchor="w", padx=20, pady=(5, 2)
        )
        msg_txt = ctk.CTkTextbox(dlg, height=110)
        msg_txt.pack(fill="x", padx=20, pady=(0, 5))

        date_frame = ctk.CTkFrame(dlg, fg_color="transparent")
        date_frame.pack(fill="x", padx=20, pady=5)

        ctk.CTkLabel(date_frame, text="Date & Time (YYYY-MM-DD HH:MM:SS):", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=0, sticky="w", pady=(0, 2)
        )
        date_entry = ctk.CTkEntry(date_frame, width=220)
        current_time_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        date_entry.insert(0, current_time_str)
        date_entry.grid(row=1, column=0, sticky="w", padx=(0, 10))

        btn_now = ctk.CTkButton(
            date_frame,
            text="Current Time",
            width=100,
            command=lambda: (
                date_entry.delete(0, "end"),
                date_entry.insert(0, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            ),
        )
        btn_now.grid(row=1, column=1, padx=(0, 15))

        status_frame = ctk.CTkFrame(dlg, fg_color="transparent")
        status_frame.pack(fill="x", padx=20, pady=5)

        ctk.CTkLabel(status_frame, text="SMS Status:", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, sticky="w")
        status_var = ctk.StringVar(value="Received (Inbox)")
        status_menu = ctk.CTkOptionMenu(
            status_frame,
            variable=status_var,
            values=["Received (Inbox)", "Sent", "Draft", "Outbox", "Failed", "Queued"],
        )
        status_menu.grid(row=1, column=0, sticky="w", padx=(0, 20), pady=(2, 0))

        read_var = ctk.BooleanVar(value=True)
        read_switch = ctk.CTkSwitch(status_frame, text="Mark as Read", variable=read_var)
        read_switch.grid(row=1, column=1, sticky="w", padx=(0, 20), pady=(2, 0))

        spacing_var = ctk.BooleanVar(value=False)
        spacing_switch = ctk.CTkSwitch(
            dlg,
            text="Offset consecutive messages by 30 seconds (avoids identical timestamps)",
            variable=spacing_var,
        )
        spacing_switch.pack(anchor="w", padx=20, pady=(5, 5))

        def do_execute_create() -> None:
            raw_nums = num_txt.get("1.0", "end")
            numbers = [n.strip() for n in re.split(r"[\r\n,;]+", raw_nums) if n.strip()]
            body = msg_txt.get("1.0", "end").strip()
            date_str = date_entry.get().strip()

            if not numbers:
                messagebox.showwarning("Input Required", "Please enter at least one mobile number.", parent=dlg)
                return
            if not body:
                messagebox.showwarning("Input Required", "Please enter SMS message body text.", parent=dlg)
                return

            try:
                base_dt = datetime.strptime(date_str, "%Y-%m-%d %H:%M:%S")
                base_ts_ms = int(base_dt.timestamp() * 1000)
            except ValueError:
                messagebox.showerror(
                    "Invalid Date",
                    "Date format must be exactly YYYY-MM-DD HH:MM:SS\nExample: 2026-09-24 15:30:00",
                    parent=dlg,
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
            type_num = status_map.get(status_var.get(), 1)
            is_read = 1 if read_var.get() else 0
            use_spacing = spacing_var.get()

            dlg.destroy()
            total_numbers = len(numbers)
            self.start_progress(f"Creating {total_numbers} SMS entries on device...", mode="determinate")
            self.log_console(f"Starting bulk SMS injection: {total_numbers} numbers...")

            def _create_task() -> None:
                success_count, fail_count = 0, 0
                for idx, num in enumerate(numbers):
                    curr_ts = base_ts_ms + (idx * 30000 if use_spacing else 0)
                    out, ok = AdbManager.insert_sms(
                        self.current_device or "",
                        address=num,
                        body=body,
                        type_num=type_num,
                        date_ms=curr_ts,
                        read=is_read,
                    )
                    if ok:
                        success_count += 1
                    else:
                        fail_count += 1
                        self.after(0, lambda e=out, n=num: self.log_console(f"Failed to insert for {n}: {e}"))

                    curr_idx = idx + 1
                    self.after(0, lambda c=curr_idx, t=total_numbers: self._update_progress_determinate(c, t))

                self.after(
                    0,
                    lambda s=success_count, f=fail_count: self.log_console(
                        f"Bulk creation complete: {s} inserted, {f} failed."
                    ),
                )
                self.after(
                    0,
                    lambda s=success_count, f=fail_count: messagebox.showinfo(
                        "Completed",
                        f"Bulk SMS creation finished!\n\nSuccessfully inserted: {s}\nFailed: {f}",
                    ),
                )
                self.after(0, self.load_messages_threaded)

            threading.Thread(target=_create_task, daemon=True).start()

        btn_row = ctk.CTkFrame(dlg, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=(15, 10))

        btn_execute = ctk.CTkButton(
            btn_row,
            text="🚀 Execute & Insert to Phone",
            fg_color="#27AE60",
            hover_color="#1E8449",
            height=40,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=do_execute_create,
        )
        btn_execute.pack(side="left", fill="x", expand=True, padx=(0, 10))

        btn_cancel = ctk.CTkButton(
            btn_row, text="Cancel", fg_color="#7F8C8D", hover_color="#95A5A6", height=40, command=dlg.destroy
        )
        btn_cancel.pack(side="right", padx=(10, 0))

    # --- CSV Import Modal (Overwrite / Append with exact duplicate checking) ---
    def open_import_csv_dialog(self) -> None:
        if not self.current_device or "(UNAUTHORIZED)" in self.current_device:
            messagebox.showerror("Error", "Please connect and select an authorized ADB device first.")
            return

        file_path = filedialog.askopenfilename(
            title="Select SMS CSV File to Import",
            filetypes=[("CSV Files", "*.csv"), ("All Files", "*.*")],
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
            messagebox.showerror("CSV Read Error", f"Failed to read CSV:\n{exc!s}")
            return

        if not entries_to_import:
            messagebox.showwarning("Warning", "No valid SMS rows with address & body found in the selected CSV.")
            return

        dlg = ctk.CTkToplevel(self)
        dlg.title("📥 Import SMS CSV Options")
        dlg.geometry("560x420")
        dlg.attributes("-topmost", True)
        dlg.grab_set()

        ctk.CTkLabel(dlg, text="CSV Import Confirmation", font=ctk.CTkFont(size=16, weight="bold")).pack(
            anchor="w", padx=20, pady=(15, 5)
        )
        ctk.CTkLabel(
            dlg,
            text=f"File: {os.path.basename(file_path)}\nTotal valid SMS rows to process: {len(entries_to_import)}",
            justify="left",
        ).pack(anchor="w", padx=20, pady=(0, 10))

        mode_var = ctk.StringVar(value="append")
        rb_append = ctk.CTkRadioButton(
            dlg,
            text="Append entries from CSV (Add new, keep existing phone SMS)",
            variable=mode_var,
            value="append",
        )
        rb_append.pack(anchor="w", padx=20, pady=6)

        rb_overwrite = ctk.CTkRadioButton(
            dlg,
            text="Overwrite / Sync (Remove phone SMS that are NOT in CSV)",
            variable=mode_var,
            value="overwrite",
        )
        rb_overwrite.pack(anchor="w", padx=20, pady=6)

        skip_dupes_var = ctk.BooleanVar(value=True)
        chk_dupes = ctk.CTkCheckBox(
            dlg,
            text="Check phone for exact duplicates (skip if address + body already exists)",
            variable=skip_dupes_var,
        )
        chk_dupes.pack(anchor="w", padx=20, pady=10)

        warn_box = ctk.CTkTextbox(dlg, height=90, fg_color="#2c3e50")
        warn_box.pack(fill="x", padx=20, pady=5)
        warn_box.insert(
            "1.0",
            "Notice:\n• 'Overwrite': Will delete phone SMS not present in the CSV file.\n• 'Append': Keeps all current SMS and only inserts items from CSV.\n• Duplicate prevention avoids creating duplicate records if an SMS with the same address and body is already on the phone.",
        )
        warn_box.configure(state="disabled")

        def start_import() -> None:
            mode = mode_var.get()
            skip_duplicates = skip_dupes_var.get()
            dlg.destroy()

            if mode == "overwrite" and not messagebox.askyesno(
                "CRITICAL CONFIRMATION",
                "You selected OVERWRITE.\nAny SMS currently on the phone that is NOT present in this CSV will be permanently DELETED from the phone.\n\nAre you sure you want to proceed?",
            ):
                return

            self.start_progress("Preparing CSV import...", mode="determinate")
            self.log_console(f"Starting CSV Import (Mode: {mode.upper()}, Skip duplicates: {skip_duplicates})...")
            threading.Thread(
                target=self._process_csv_import_task,
                args=(entries_to_import, mode, skip_duplicates),
                daemon=True,
            ).start()

        btn_box = ctk.CTkFrame(dlg, fg_color="transparent")
        btn_box.pack(fill="x", padx=20, pady=(15, 10))

        btn_ok = ctk.CTkButton(
            btn_box, text="Start Import", fg_color="#27AE60", hover_color="#1E8449", height=36, command=start_import
        )
        btn_ok.pack(side="left", fill="x", expand=True, padx=(0, 10))

        btn_cancel = ctk.CTkButton(
            btn_box, text="Cancel", fg_color="#7F8C8D", hover_color="#95A5A6", height=36, command=dlg.destroy
        )
        btn_cancel.pack(side="right", padx=(10, 0))

    def _process_csv_import_task(
        self,
        csv_entries: list[dict[str, Any]],
        mode: str,
        skip_duplicates: bool,
    ) -> None:
        self.after(
            0,
            lambda: self.log_console("Scanning existing phone messages for synchronization & duplicate checks..."),
        )
        existing_sms, _ = AdbManager.fetch_sms(self.current_device or "", {})
        db_count = len(existing_sms)
        self.after(0, lambda c=db_count: self.log_console(f"Current phone database contains {c} messages."))

        existing_keys = set()
        existing_id_map: dict[str, dict[str, Any]] = {}
        for s in existing_sms:
            c_addr = re.sub(r"\D", "", s.get("address", ""))[-10:] or s.get("address", "").strip().lower()
            norm_b = s.get("body", "").strip()
            existing_keys.add((c_addr, norm_b))
            s_id = str(s.get("id", ""))
            if s_id and s_id != "ERR":
                existing_id_map[s_id] = s

        if mode == "overwrite":
            csv_ids = set()
            csv_keys = set()
            for r in csv_entries:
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
                del_count = len(to_delete_ids)
                self.after(
                    0,
                    lambda c=del_count: self.log_console(
                        f"Overwrite Mode: Deleting {c} messages from phone not found in CSV..."
                    ),
                )
                for i in range(0, len(to_delete_ids), 100):
                    batch = to_delete_ids[i:i + 100]
                    AdbManager.delete_sms_batch(self.current_device or "", batch)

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
        total = len(csv_entries)

        for idx, entry in enumerate(csv_entries):
            c_addr = re.sub(r"\D", "", entry.get("address", ""))[-10:] or entry.get("address", "").strip().lower()
            key = (c_addr, entry.get("body", "").strip())

            curr_idx = idx + 1
            if skip_duplicates and key in existing_keys:
                skipped_count += 1
                self.after(0, lambda c=curr_idx, t=total: self._update_progress_determinate(c, t))
                continue

            out, ok = AdbManager.insert_sms(
                self.current_device or "",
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
                self.after(0, lambda e=out, a=entry["address"]: self.log_console(f"Insert failed for {a}: {e}"))

            self.after(0, lambda c=curr_idx, t=total: self._update_progress_determinate(c, t))

        summary = f"CSV Import Finished!\n\nInserted: {inserted_count}\nSkipped (Duplicates): {skipped_count}\nFailed: {fail_count}"
        self.after(0, lambda: self.log_console(summary.replace("\n", " ")))
        self.after(0, lambda: messagebox.showinfo("Import Complete", summary))
        self.after(0, self.load_messages_threaded)

    # --- Phone Duplicate SMS Scanner & Cleaner ---
    def scan_and_remove_duplicates(self) -> None:
        if not self.current_device or "(UNAUTHORIZED)" in self.current_device:
            messagebox.showerror("Error", "Please connect and select an authorized ADB device first.")
            return

        if not messagebox.askyesno(
            "Check Duplicates",
            "Scan phone SMS database for exact duplicate messages (identical phone number and identical text) and safely remove redundant copies?",
        ):
            return

        self.start_progress("Scanning phone for duplicate SMS entries...", mode="indeterminate")
        self.log_console("Starting exact duplicate scan across phone database...")

        def _dedup_task() -> None:
            messages, _ = AdbManager.fetch_sms(self.current_device or "", {})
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

            if not duplicate_ids:
                self.after(0, lambda: self.stop_progress("No duplicates found."))
                self.after(0, lambda: self.log_console("Duplicate check complete: 0 duplicate entries found."))
                self.after(
                    0, lambda: messagebox.showinfo("Duplicates Clean", "No duplicate SMS records found on your phone!")
                )
                return

            dupe_count = len(duplicate_ids)
            self.after(0, lambda c=dupe_count: self.log_console(f"Found {c} exact duplicate SMS records on phone."))

            do_delete = messagebox.askyesno(
                "Duplicates Found",
                f"Found {dupe_count} duplicate SMS entries.\n\nKeep the original and delete the {dupe_count} redundant copies?",
            )
            if not do_delete:
                self.after(0, lambda: self.stop_progress("Duplicate deletion cancelled."))
                return

            self.after(0, lambda c=dupe_count: self.start_progress(f"Removing {c} duplicates...", mode="determinate"))
            total = len(duplicate_ids)
            for i in range(0, total, 100):
                batch = duplicate_ids[i:i + 100]
                AdbManager.delete_sms_batch(self.current_device or "", batch)
                curr_processed = min(i + 100, total)
                self.after(0, lambda c=curr_processed, t=total: self._update_progress_determinate(c, t))

            self.after(0, lambda c=dupe_count: self.log_console(f"Successfully purged {c} duplicate SMS records."))
            self.after(
                0,
                lambda c=dupe_count: messagebox.showinfo(
                    "Duplicates Removed", f"Cleaned {c} duplicate SMS entries from your phone."
                ),
            )
            self.after(0, self.load_messages_threaded)

        threading.Thread(target=_dedup_task, daemon=True).start()

    def mark_selected_read(self) -> None:
        selected_items = self.tree.selection()
        if not selected_items:
            messagebox.showwarning("Warning", "No messages selected.")
            return
        target_ids = [
            self.tree.item(item, "values")[0]
            for item in selected_items
            if self.tree.item(item, "values")[0] != "ERR"
        ]
        self.log_console(f"Marking {len(target_ids)} items as read...")

        def _task() -> None:
            out, success = AdbManager.mark_sms_read_batch(self.current_device or "", target_ids)
            self.after(0, lambda s=success, o=out: self.log_console(f"Mark Read Success: {s}. Response: {o}"))

        threading.Thread(target=_task, daemon=True).start()

    def _execute_sanity_check(self, pre_operation_count: int, msg_intent: int) -> None:
        self.after(0, lambda: self.log_console("Running database sanity check..."))
        time.sleep(1)
        post_operation_messages, _ = AdbManager.fetch_sms(self.current_device or "", {})
        post_count = len(post_operation_messages)

        if post_count >= pre_operation_count and msg_intent > 0:
            warn_msg = (
                "SANITY CHECK FAILED: Deletion blocked by phone OS.\n"
                "Fix: Check phone's Developer Options for 'USB Debugging (Security Settings)' and turn it ON."
            )
            self.after(0, lambda m=warn_msg: self.log_console(m))
            self.after(0, lambda m=warn_msg: messagebox.showwarning("Deletion Blocked", m))
        self.after(0, self.load_messages_threaded)

    def delete_selected(self) -> None:
        selected_items = self.tree.selection()
        if not selected_items:
            messagebox.showwarning("Warning", "No messages selected.")
            return
        if not messagebox.askyesno("Confirm Deletion", f"Permanently delete {len(selected_items)} selected messages?"):
            return

        targets_to_backup: list[dict[str, Any]] = []
        target_ids: list[str] = []
        for item in selected_items:
            vals = self.tree.item(item, "values")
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
        threading.Thread(target=self._delete_selected_task, args=(target_ids,), daemon=True).start()

    def _delete_selected_task(self, target_ids: list[str]) -> None:
        initial_db_count = len(self.messages)
        success_count, batch_size, total = 0, 100, len(target_ids)
        if total == 0:
            self.after(0, lambda: self.stop_progress("No valid IDs to delete."))
            return

        for i in range(0, total, batch_size):
            batch = target_ids[i:i + batch_size]
            current_batch_num = (i // batch_size) + 1
            total_batches = (total + batch_size - 1) // batch_size
            batch_sz = len(batch)
            self.after(
                0,
                lambda b=current_batch_num, tb=total_batches, sz=batch_sz: self.log_console(
                    f"Processing batch {b}/{tb} (Deleting {sz} messages)..."
                ),
            )

            out, success = AdbManager.delete_sms_batch(self.current_device or "", batch)
            if success:
                success_count += len(batch)
            else:
                self.after(0, lambda err=out, b=current_batch_num: self.log_console(f"Batch {b} failed: {err}"))

            curr_count = min(i + batch_size, total)
            self.after(0, lambda c=curr_count, t=total: self._update_progress_determinate(c, t))

        self.after(
            0, lambda s=success_count: self.log_console(f"Operation completed. ADB reported {s} success responses.")
        )
        self._execute_sanity_check(initial_db_count, len(target_ids))

    def delete_displayed(self) -> None:
        valid_items = [msg for msg in self.filtered_messages if msg["id"] != "ERR"]
        match_count = len(valid_items)
        if match_count == 0:
            messagebox.showwarning("Warning", "No valid messages to delete.")
            return
        if not messagebox.askyesno(
            "CRITICAL WARNING", f"Delete ALL {match_count} currently displayed valid messages?\n\nProceed?"
        ):
            return

        self.save_backup(valid_items)
        target_ids = [msg["id"] for msg in valid_items]
        self.start_progress(f"Deleting {match_count} displayed items...", mode="determinate")
        self.log_console(f"Sending shell command to purge {match_count} displayed IDs.")
        threading.Thread(target=self._delete_selected_task, args=(target_ids,), daemon=True).start()


if __name__ == "__main__":
    if "--version" in sys.argv:
        print("ADB SMS Manager Pro v2.5.0 (Standalone & Self-Healing)")
        sys.exit(0)
    request_elevation()
    app = SMSManagerApp()
    app.mainloop()
