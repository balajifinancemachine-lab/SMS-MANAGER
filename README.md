# ADB SMS Manager Pro

Native **Rust (`eframe`/`egui`)** Android SMS composer and device console via ADB.

## Build & Run
```powershell
cargo test --release
cargo build --release
.\target\release\sms_manager.exe
```

## Features
- Async ADB device discovery and shell-safe quoted SMS compose intents
- Phone number validation and live GSM/UCS-2 SMS segment counter
- Timestamped activity log and light/dark theme toggle
