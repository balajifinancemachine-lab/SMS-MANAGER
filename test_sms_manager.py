"""Comprehensive automated test suite for ADB SMS Manager Pro."""

from __future__ import annotations

import csv
import os
import shutil
import tempfile
import unittest

# Import AdbManager directly
from sms_manager import AdbManager, SMSManagerApp


class TestAdbManagerLogic(unittest.TestCase):
    def setUp(self) -> None:
        self.test_dir = tempfile.mkdtemp()
        self.orig_data_dir = AdbManager.DATA_DIR
        self.orig_backup_dir = AdbManager.BACKUP_DIR
        self.orig_platform_dir = AdbManager.PLATFORM_TOOLS_DIR
        self.orig_config_file = AdbManager.CONFIG_FILE

        AdbManager.DATA_DIR = os.path.join(self.test_dir, "data")
        AdbManager.BACKUP_DIR = os.path.join(AdbManager.DATA_DIR, "backups")
        AdbManager.PLATFORM_TOOLS_DIR = os.path.join(
            AdbManager.DATA_DIR, "platform-tools"
        )
        AdbManager.CONFIG_FILE = os.path.join(AdbManager.DATA_DIR, "config.json")

    def tearDown(self) -> None:
        AdbManager.DATA_DIR = self.orig_data_dir
        AdbManager.BACKUP_DIR = self.orig_backup_dir
        AdbManager.PLATFORM_TOOLS_DIR = self.orig_platform_dir
        AdbManager.CONFIG_FILE = self.orig_config_file
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_determine_sender_type(self) -> None:
        # Saved contact
        self.assertEqual(
            AdbManager.determine_sender_type("9876543210", is_saved=True),
            "Saved Contacts",
        )

        # Unknown / Empty
        self.assertEqual(
            AdbManager.determine_sender_type("", is_saved=False), "Unknown"
        )
        self.assertEqual(
            AdbManager.determine_sender_type("null", is_saved=False), "Unknown"
        )
        self.assertEqual(
            AdbManager.determine_sender_type("Unknown", is_saved=False), "Unknown"
        )

        # Shortcodes / Alphanumeric headers
        self.assertEqual(
            AdbManager.determine_sender_type("AX-HDFCBK", is_saved=False),
            "Shortcodes / Alpha",
        )
        self.assertEqual(
            AdbManager.determine_sender_type("VM-GOVTIN", is_saved=False),
            "Shortcodes / Alpha",
        )

        # 140 Telemarketing numbers
        self.assertEqual(
            AdbManager.determine_sender_type("1409283741", is_saved=False),
            "Landline / Telemarketing",
        )

        # Mobile Numbers (Indian 10-digit formats)
        self.assertEqual(
            AdbManager.determine_sender_type("+919876543210", is_saved=False),
            "Mobile Numbers",
        )
        self.assertEqual(
            AdbManager.determine_sender_type("09876543210", is_saved=False),
            "Mobile Numbers",
        )
        self.assertEqual(
            AdbManager.determine_sender_type("9876543210", is_saved=False),
            "Mobile Numbers",
        )
        self.assertEqual(
            AdbManager.determine_sender_type("8123456789", is_saved=False),
            "Mobile Numbers",
        )
        self.assertEqual(
            AdbManager.determine_sender_type("7000000000", is_saved=False),
            "Mobile Numbers",
        )
        self.assertEqual(
            AdbManager.determine_sender_type("6999999999", is_saved=False),
            "Mobile Numbers",
        )

        # Non-mobile standard landline
        self.assertEqual(
            AdbManager.determine_sender_type("02228374921", is_saved=False),
            "Landline / Telemarketing",
        )

    def test_normalize_phone(self) -> None:
        self.assertEqual(
            AdbManager.normalize_phone("+91 (987) 654-3210"), "+919876543210"
        )
        self.assertEqual(AdbManager.normalize_phone("987-654-3210"), "9876543210")
        self.assertEqual(
            AdbManager.normalize_phone("   +1 800 555 0199  "), "+18005550199"
        )

    def test_categorize_body(self) -> None:
        # OTP category
        self.assertEqual(
            AdbManager.categorize_body(
                "Your verification OTP is 492019. Valid for 5 minutes."
            ),
            "OTP",
        )
        self.assertEqual(
            AdbManager.categorize_body("Use code 883921 to verify your account login."),
            "OTP",
        )

        # Transaction category
        self.assertEqual(
            AdbManager.categorize_body(
                "A/C 1234 debited by Rs. 1500.00 on 24-Sep-26. Avail Bal: Rs 25000."
            ),
            "Transaction",
        )
        self.assertEqual(
            AdbManager.categorize_body(
                "Your EMI payment of INR 4,999 is received successfully."
            ),
            "Transaction",
        )
        self.assertEqual(
            AdbManager.categorize_body(
                "Rs. 500 credited to your wallet via UPI transaction."
            ),
            "Transaction",
        )

        # General category
        self.assertEqual(
            AdbManager.categorize_body("Hey, are we still meeting today for coffee?"),
            "General",
        )

    def test_config_lifecycle(self) -> None:
        AdbManager.ensure_dirs()
        self.assertTrue(os.path.isdir(AdbManager.DATA_DIR))
        self.assertTrue(os.path.isdir(AdbManager.BACKUP_DIR))
        self.assertTrue(os.path.isdir(AdbManager.PLATFORM_TOOLS_DIR))

        # Default config when no file exists
        cfg = AdbManager.load_config()
        self.assertEqual(cfg["theme"], "Dark")
        self.assertTrue(cfg["auto_backup_deletes"])

        # Save updated config
        cfg["theme"] = "Light"
        cfg["last_device"] = "DEVICE_TEST_123"
        AdbManager.save_config(cfg)

        loaded_cfg = AdbManager.load_config()
        self.assertEqual(loaded_cfg["theme"], "Light")
        self.assertEqual(loaded_cfg["last_device"], "DEVICE_TEST_123")

    def test_csv_import_export_compatibility(self) -> None:
        csv_path = os.path.join(self.test_dir, "export_test.csv")
        sample_messages = [
            {
                "id": "101",
                "address": "+919876543210",
                "display_address": "Test Contact (+919876543210)",
                "sender_type": "Mobile Numbers",
                "date_readable": "2026-09-24 10:00:00",
                "date_raw": "1790234400000",
                "type_str": "Inbox",
                "type_num": "1",
                "read": "1",
                "category": "OTP",
                "body": "Your OTP is 123456",
            },
            {
                "id": "102",
                "address": "HDFCBK",
                "display_address": "HDFCBK",
                "sender_type": "Shortcodes / Alpha",
                "date_readable": "2026-09-24 11:00:00",
                "date_raw": "1790238000000",
                "type_str": "Sent",
                "type_num": "2",
                "read": "1",
                "category": "Transaction",
                "body": "Rs 500 debited",
            },
        ]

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
        with open(csv_path, mode="w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            for r in sample_messages:
                writer.writerow(r)

        self.assertTrue(os.path.isfile(csv_path))

        with open(csv_path, mode="r", encoding="utf-8-sig") as f:
            reader = list(csv.DictReader(f))
            self.assertEqual(len(reader), 2)
            self.assertEqual(reader[0]["address"], "+919876543210")
            self.assertEqual(reader[0]["body"], "Your OTP is 123456")
            self.assertEqual(reader[1]["category"], "Transaction")


class TestSMSManagerPyQt6GUI(unittest.TestCase):
    def test_window_instantiation_and_filtering(self) -> None:
        from unittest.mock import patch
        from PyQt6.QtWidgets import QApplication

        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        os.environ["SKIP_ELEVATION"] = "1"
        app = QApplication.instance() or QApplication([])

        test_dir = tempfile.mkdtemp()
        orig_data_dir = AdbManager.DATA_DIR
        orig_backup_dir = AdbManager.BACKUP_DIR
        orig_platform_dir = AdbManager.PLATFORM_TOOLS_DIR
        orig_config_file = AdbManager.CONFIG_FILE
        try:
            AdbManager.DATA_DIR = os.path.join(test_dir, "data")
            AdbManager.BACKUP_DIR = os.path.join(AdbManager.DATA_DIR, "backups")
            AdbManager.PLATFORM_TOOLS_DIR = os.path.join(AdbManager.DATA_DIR, "platform-tools")
            AdbManager.CONFIG_FILE = os.path.join(AdbManager.DATA_DIR, "config.json")

            with (
                patch.object(AdbManager, "ensure_adb", return_value=(True, "Mock ADB Ready")),
                patch.object(AdbManager, "get_devices", return_value=[]),
            ):
                win = SMSManagerApp()
                app.processEvents()
                for t in list(win._active_threads):
                    t.wait(3000)
                app.processEvents()

                self.assertEqual(win.tree.columnCount(), 7)
                win.messages = [
                    {
                        "id": "1",
                        "address": "+919876543210",
                        "display_address": "Alice (+919876543210)",
                        "sender_type": "Saved Contacts",
                        "date_readable": "2026-09-24 10:00:00",
                        "date_raw": "1790234400000",
                        "type_str": "Inbox",
                        "type_num": "1",
                        "read": "1",
                        "category": "OTP",
                        "body": "Your OTP is 123456",
                        "line_count": 1,
                    },
                    {
                        "id": "2",
                        "address": "HDFCBK",
                        "display_address": "HDFCBK",
                        "sender_type": "Shortcodes / Alpha",
                        "date_readable": "2026-09-24 11:00:00",
                        "date_raw": "1790238000000",
                        "type_str": "Sent",
                        "type_num": "2",
                        "read": "1",
                        "category": "Transaction",
                        "body": "Rs 500 debited\nThank you",
                        "line_count": 2,
                    },
                ]
                win.apply_filters()
                self.assertEqual(win.tree.rowCount(), 2)

                win.category_menu.setCurrentText("OTP")
                self.assertEqual(win.tree.rowCount(), 1)

                win.reset_filters()
                self.assertEqual(win.tree.rowCount(), 2)

                win.close()
        finally:
            AdbManager.DATA_DIR = orig_data_dir
            AdbManager.BACKUP_DIR = orig_backup_dir
            AdbManager.PLATFORM_TOOLS_DIR = orig_platform_dir
            AdbManager.CONFIG_FILE = orig_config_file
            shutil.rmtree(test_dir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
