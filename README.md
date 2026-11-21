# ADB SMS Manager Pro

> **Autonomous, Standalone & Self-Healing Android Telephony & SMS Orchestration Suite**

Built with Python and CustomTkinter, **ADB SMS Manager Pro** is a high-performance, all-inclusive Android SMS workstation. It operates completely standalone in a single `.pyw` file with self-healing capabilities, automated dependency bootstrapping, live ADB platform-tools acquisition, and deep telephony database integration.

---

## Key Features

- **100% Standalone & Self-Healing (Single `.pyw`)**:
  - Automatically suppresses console windows when launched as a GUI application.
  - Dynamic dependency bootstrapper installs missing packages (`customtkinter`) on first launch.
  - Automatically locates or downloads official Google Platform-Tools (ADB) if missing on Windows, macOS, or Linux.
- **Universal SMS Extraction**:
  - Aggressively scans and synchronizes all Android SMS URI boxes: `Inbox`, `Sent`, `Drafts`, `Outbox`, `Failed`, and `Queued`.
- **Intelligent Contact & Header Resolution**:
  - Automatically queries the Android contacts database to resolve raw sender numbers to real contact names in real-time.
  - Categorizes senders: **Saved Contacts**, **Mobile Numbers**, **Landline / Telemarketing (140 prefix)**, **Shortcodes / Alpha**, and **Unknown**.
- **Smart SMS Classification**:
  - Automatically classifies messages into **OTP**, **Transaction**, and **General** categories.
- **Multi-Criteria Real-Time Filtering**:
  - Debounced keyword search across message body, address, and contact names.
  - Number filters, category filters, folder/status filters, and message line-length filters.
  - Multi-column sortable table with detailed message view inspection modal.
- **Bulk SMS Creator (Direct Phone Database Injection)**:
  - Batch creates SMS messages across multiple recipient numbers directly in the phone database.
  - Configurable timestamp spacing (offsets consecutive messages by 30 seconds to prevent identical timestamps).
  - Custom status assignments (`Inbox`, `Sent`, `Draft`, etc.) and read/unread flags.
- **CSV Import (Append & Overwrite Sync)**:
  - Import external CSV message archives with automatic phone-level duplicate checking.
  - Full support for Overwrite mode (cleans phone entries not in the CSV) or Append mode.
- **Phone Duplicate Scanner & Cleaner**:
  - Scans connected devices for exact duplicate messages (identical number, text, and folder) and cleans redundant copies.
- **Safety Auto-Backup & Sanity Check**:
  - Automatically creates JSON recovery snapshots before performing any deletions.
  - Sanity check verification verifies whether device OS or security settings blocked deletion commands.
- **Cross-Platform Auto-Elevation**:
  - Seamlessly requests Windows administrator rights when required, with flags for CI/CD test modes (`--no-elevation`, `--test-mode`).

---

## Directory Structure

```text
sms/
├── sms_manager.pyw           # Fully all-inclusive, standalone, self-healing application
├── test_sms_manager.py       # Automated unit & logic verification test suite
├── requirements.txt          # Python package requirements
├── run.bat                   # Windows one-click launcher
├── config.json.example       # Example user configuration
├── sample_data/
│   └── sample_sms_import.csv # Sample data for testing CSV import/export
├── .gitignore                # Privacy guard (excludes backups, platform-tools, config)
└── README.md                 # Full project documentation
```

---

## Getting Started

### Prerequisites

- Python 3.10 or higher
- Android phone with **USB Debugging** enabled (in Developer Options)
- *(Optional)* For deletion privileges, ensure **"USB Debugging (Security Settings)"** is enabled on devices with MIUI/HyperOS/ColorOS.

### Quick Start

1. **Clone or Download**:
   ```bash
   git clone https://github.com/balajifinancemachine-lab/SMS-MANAGER.git
   cd SMS-MANAGER
   ```

2. **Run Application**:
   Double-click `run.bat` or run directly in your terminal:
   ```bash
   pythonw sms_manager.pyw
   ```
   *(All dependencies and ADB binaries are automatically bootstrapped if missing).*

3. **Connect Device**:
   - Plug your phone in via USB and click **"Allow USB Debugging"** on your screen.
   - Or click **"📶 Connect Wireless"** and enter your phone's Wi-Fi ADB IP (`192.168.x.x:5555`).

---

## Running Automated Tests

Run the test suite to verify classification logic, contact parsing, and configuration lifecycles:

```bash
python -m unittest test_sms_manager.py
```

Linting and code hygiene:

```bash
ruff check .
```

---

## Privacy & Security

- **Zero Cloud Leakage**: All SMS operations and databases are handled 100% locally on your machine via direct ADB shell calls.
- **Automated Backup**: Pre-deletion backups are safely written to `sms_manager_data/backups/`, which is ignored by `.gitignore` to prevent committing personal messages to version control.
