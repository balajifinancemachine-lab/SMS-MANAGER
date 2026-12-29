#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod theme;

use chrono::Local;
use eframe::egui::{self, Color32, Margin, RichText};
use std::collections::VecDeque;
#[cfg(windows)]
use std::os::windows::process::CommandExt;
use std::process::Command;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{self, Receiver, Sender};
use std::sync::Arc;
use std::thread;
use theme::{accent_btn, apply_theme, card_frame, header_bar, stat_card, Palette};

struct BusyGuard(Arc<AtomicBool>);
impl Drop for BusyGuard {
    fn drop(&mut self) {
        self.0.store(false, Ordering::SeqCst);
    }
}

#[derive(Default, serde::Deserialize)]
struct SmsConfig {
    #[serde(default)]
    theme: String,
    #[serde(default)]
    last_device: String,
}

fn load_sms_config() -> SmsConfig {
    if let Ok(exe) = std::env::current_exe() {
        let mut cur = exe.parent();
        for _ in 0..4 {
            let Some(d) = cur else { break };
            let cfg_p = d.join("sms_manager_data").join("config.json");
            if cfg_p.is_file() {
                if let Ok(raw) = std::fs::read_to_string(cfg_p) {
                    if let Ok(c) = serde_json::from_str::<SmsConfig>(&raw) {
                        return c;
                    }
                }
            }
            cur = d.parent();
        }
    }
    SmsConfig::default()
}

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

enum BgMsg {
    Devices(Result<Vec<String>, String>),
    Action { label: String, result: Result<String, String>, composed_to: Option<String> },
}

fn sh_quote(s: &str) -> String {
    format!("'{}'", s.replace('\'', "'\"'\"'"))
}

fn validate_phone(raw: &str) -> Option<String> {
    let mut out = String::new();
    for (i, c) in raw.trim().chars().enumerate() {
        if c == '+' && i == 0 && out.is_empty() {
            out.push(c);
        } else if c.is_ascii_digit() {
            out.push(c);
        }
    }
    let digits = out.chars().filter(|c| c.is_ascii_digit()).count();
    if digits >= 7 && digits <= 15 {
        Some(out)
    } else {
        None
    }
}

fn parse_adb_devices(raw: &str) -> Vec<String> {
    raw.lines()
        .filter(|l| !l.trim().is_empty() && !l.starts_with("List of") && !l.starts_with('*'))
        .filter_map(|l| {
            let mut it = l.split_whitespace();
            let serial = it.next()?;
            let state = it.next()?;
            if state == "device" {
                Some(serial.to_string())
            } else {
                None
            }
        })
        .collect()
}

fn sms_segments(text: &str) -> usize {
    if text.is_empty() {
        return 0;
    }
    const GSM_BASIC: &str = "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà";
    const GSM_EXT: &str = "^{}\\[~]|€";
    let mut is_ucs2 = false;
    let mut septets = 0usize;
    let mut utf16_units = 0usize;
    for ch in text.chars() {
        utf16_units += ch.len_utf16();
        if GSM_BASIC.contains(ch) {
            septets += 1;
        } else if GSM_EXT.contains(ch) {
            septets += 2;
        } else {
            is_ucs2 = true;
        }
    }
    if is_ucs2 {
        if utf16_units <= 70 { 1 } else { (utf16_units + 66) / 67 }
    } else if septets <= 160 {
        1
    } else {
        (septets + 152) / 153
    }
}

fn find_adb_bin() -> String {
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            for rel in ["adb.exe", r"platform-tools\adb.exe", r"tools\scrcpy\adb.exe"] {
                let cand = dir.join(rel);
                if cand.is_file() {
                    return cand.to_string_lossy().into_owned();
                }
            }
        }
    }
    which::which("adb")
        .map(|p| p.to_string_lossy().into_owned())
        .unwrap_or_else(|_| "adb".to_string())
}

fn run_adb(serial: &str, args: &[&str]) -> Result<String, String> {
    let mut cmd = Command::new(find_adb_bin());
    if !serial.trim().is_empty() {
        cmd.args(["-s", serial.trim()]);
    }
    cmd.args(args);
    #[cfg(windows)]
    cmd.creation_flags(CREATE_NO_WINDOW);
    let out = cmd.output().map_err(|e| format!("adb failed: {e}"))?;
    let stdout = String::from_utf8_lossy(&out.stdout).trim().to_string();
    let stderr = String::from_utf8_lossy(&out.stderr).trim().to_string();
    if out.status.success() {
        Ok(stdout)
    } else {
        Err(if !stderr.is_empty() { stderr } else if !stdout.is_empty() { stdout } else { format!("adb exited with {}", out.status) })
    }
}

struct SmsApp {
    devices: Vec<String>,
    selected: String,
    phone: String,
    message: String,
    logs: VecDeque<String>,
    status: String,
    sent_count: usize,
    busy: Arc<AtomicBool>,
    dark: bool,
    tx: Sender<BgMsg>,
    rx: Receiver<BgMsg>,
}

impl SmsApp {
    fn new(ctx: &egui::Context) -> Self {
        let cfg = load_sms_config();
        let dark = cfg.theme.eq_ignore_ascii_case("dark");
        apply_theme(ctx, dark);
        let (tx, rx) = mpsc::channel();
        let mut a = Self {
            devices: Vec::new(),
            selected: cfg.last_device,
            phone: String::new(),
            message: String::new(),
            logs: VecDeque::new(),
            status: "Scanning devices...".to_string(),
            sent_count: 0,
            busy: Arc::new(AtomicBool::new(false)),
            dark,
            tx,
            rx,
        };
        a.log("SMS Manager Pro (Native Rust) started");
        a.refresh(ctx);
        a
    }
    fn log(&mut self, msg: impl Into<String>) {
        self.logs.push_back(format!("[{}] {}", Local::now().format("%H:%M:%S"), msg.into()));
        while self.logs.len() > 300 {
            self.logs.pop_front();
        }
    }
    fn refresh(&mut self, ctx: &egui::Context) {
        if self.busy.swap(true, Ordering::SeqCst) {
            return;
        }
        self.status = "Scanning...".to_string();
        let tx = self.tx.clone();
        let ctx_c = ctx.clone();
        let busy_flag = Arc::clone(&self.busy);
        thread::spawn(move || {
            let _guard = BusyGuard(busy_flag);
            let res = run_adb("", &["devices", "-l"]).map(|o| parse_adb_devices(&o));
            let _ = tx.send(BgMsg::Devices(res));
            ctx_c.request_repaint();
        });
    }
    fn poll(&mut self) {
        while let Ok(msg) = self.rx.try_recv() {
            self.busy.store(false, Ordering::SeqCst);
            match msg {
                BgMsg::Devices(Ok(devs)) => {
                    self.devices = devs;
                    if !self.devices.contains(&self.selected) {
                        self.selected = self.devices.first().cloned().unwrap_or_default();
                    }
                    self.status = format!("{} online", self.devices.len());
                    self.log(format!("Online ADB device(s): {:?}", self.devices));
                }
                BgMsg::Devices(Err(e)) => {
                    self.status = "ADB error".to_string();
                    self.log(e);
                }
                BgMsg::Action { label, result, composed_to } => match result {
                    Ok(o) => {
                        if o.contains("Error:") || o.contains("Exception") {
                            self.status = format!("{label} failed");
                            self.log(format!("{label} error: {o}"));
                        } else {
                            if let Some(ph) = composed_to {
                                self.sent_count += 1;
                                self.status = format!("Composed to {ph}");
                            } else {
                                self.status = format!("{label} OK");
                            }
                            self.log(format!("{label}: {o}"));
                        }
                    }
                    Err(e) => {
                        self.status = format!("{label} error");
                        self.log(e);
                    }
                },
            }
        }
    }
}

impl eframe::App for SmsApp {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.poll();
        let p = Palette::new(self.dark);
        egui::TopBottomPanel::top("top").frame(egui::Frame::new().fill(p.bg).inner_margin(Margin::symmetric(14, 10))).show(ctx, |ui| {
            header_bar(ui, &p, "SM", p.sky, "SMS Manager Pro", "ADB SMS composer & device dispatch assistant", &self.status, &mut self.dark);
        });

        let chars = self.message.chars().count();
        let segs = sms_segments(&self.message);

        let is_busy = self.busy.load(Ordering::SeqCst);
        egui::CentralPanel::default().frame(egui::Frame::new().fill(p.bg).inner_margin(Margin::symmetric(14, 6))).show(ctx, |ui| {
            ui.horizontal(|ui| {
                stat_card(ui, &p, Color32::from_rgb(224, 242, 254), p.sky, "D", &format!("{}", self.devices.len()), "Online Devices");
                stat_card(ui, &p, Color32::from_rgb(220, 252, 231), p.emerald, "S", &format!("{}", self.sent_count), "Composed");
                stat_card(ui, &p, Color32::from_rgb(254, 243, 199), p.amber, "C", &format!("{chars} ({segs} SMS)"), "Length / Segments");
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    if ui.add_enabled(!is_busy, egui::Button::new(RichText::new("Refresh Devices").strong().color(Color32::WHITE)).fill(p.sky)).clicked() {
                        self.refresh(ctx);
                    }
                });
            });
            ui.add_space(10.0);

            card_frame(&p).show(ui, |ui| {
                ui.label(RichText::new("Compose SMS").size(15.0).strong().color(p.text));
                ui.add_space(4.0);
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Device:").strong().color(p.muted));
                    egui::ComboBox::from_id_salt("sms_dev")
                        .selected_text(if self.selected.is_empty() { "(none)" } else { &self.selected })
                        .show_ui(ui, |ui| {
                            for d in &self.devices {
                                ui.selectable_value(&mut self.selected, d.clone(), d);
                            }
                        });
                    ui.add_space(16.0);
                    ui.label(RichText::new("Phone:").strong().color(p.muted));
                    ui.add(egui::TextEdit::singleline(&mut self.phone).desired_width(240.0).hint_text("+91 9876543210"));
                });
                ui.add_space(6.0);
                ui.label(RichText::new("Message Body:").strong().color(p.muted));
                ui.add(egui::TextEdit::multiline(&mut self.message).desired_width(f32::INFINITY).desired_rows(5).hint_text("Type your SMS message here..."));
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    if ui.add_enabled(!is_busy, egui::Button::new(RichText::new("Open SMS Composer on Phone").strong().color(Color32::WHITE)).fill(p.emerald)).clicked() {
                        if self.selected.is_empty() {
                            self.status = "No device selected".to_string();
                            self.log("Cannot compose: select an online ADB device first.");
                        } else if let Some(ph) = validate_phone(&self.phone) {
                            let body = self.message.trim().to_string();
                            if body.is_empty() {
                                self.status = "Empty message".to_string();
                                self.log("Cannot compose: message body is empty.");
                            } else if !self.busy.swap(true, Ordering::SeqCst) {
                                let ser = self.selected.clone();
                                let cmd_str = format!(
                                    "am start -a android.intent.action.SENDTO -d {} --es sms_body {}",
                                    sh_quote(&format!("sms:{ph}")),
                                    sh_quote(&body)
                                );
                                self.status = format!("Sending intent to {ser}...");
                                let tx = self.tx.clone();
                                let ctx_c = ctx.clone();
                                let busy_flag = Arc::clone(&self.busy);
                                thread::spawn(move || {
                                    let _guard = BusyGuard(busy_flag);
                                    let res = run_adb(&ser, &["shell", &cmd_str]);
                                    let _ = tx.send(BgMsg::Action {
                                        label: ser,
                                        result: res,
                                        composed_to: Some(ph),
                                    });
                                    ctx_c.request_repaint();
                                });
                            }
                        } else {
                            self.status = "Invalid phone".to_string();
                            self.log("Enter a valid phone number (7-15 digits, optional leading +).");
                        }
                    }
                    if accent_btn(ui, "Copy Message", p.indigo).clicked() {
                        match arboard::Clipboard::new().and_then(|mut cb| cb.set_text(self.message.clone())) {
                            Ok(()) => self.status = "Copied".to_string(),
                            Err(e) => {
                                self.status = "Copy failed".to_string();
                                self.log(format!("Clipboard error: {e}"));
                            }
                        }
                    }
                });
            });
            ui.add_space(10.0);

            card_frame(&p).show(ui, |ui| {
                ui.set_min_height(200.0);
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Activity Log").size(14.0).strong().color(p.text));
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if ui.button("Clear").clicked() {
                            self.logs.clear();
                        }
                    });
                });
                egui::ScrollArea::vertical().stick_to_bottom(true).max_height(170.0).show(ui, |ui| {
                    for l in &self.logs {
                        ui.monospace(l);
                    }
                });
            });
        });
    }
}

fn main() -> eframe::Result<()> {
    let opts = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default().with_inner_size([1080.0, 700.0]),
        ..Default::default()
    };
    eframe::run_native("SMS Manager Pro", opts, Box::new(|cc| {
        apply_theme(&cc.egui_ctx, false);
        Ok(Box::new(SmsApp::new(&cc.egui_ctx)))
    }))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn sh_quote_escapes_injection_chars() {
        assert_eq!(sh_quote("hi; rm -rf /"), "'hi; rm -rf /'");
        assert_eq!(sh_quote("it's $(id)"), "'it'\"'\"'s $(id)'");
    }
    #[test]
    fn validate_phone_rules() {
        assert_eq!(validate_phone("+91 98765-43210").as_deref(), Some("+919876543210"));
        assert_eq!(validate_phone("++91+9876543210").as_deref(), Some("+919876543210"));
        assert!(validate_phone("123").is_none());
    }
    #[test]
    fn parse_adb_devices_filters_online_only() {
        let sample = "List of devices attached\nABC123\tdevice model:Foo\nDEF456\tunauthorized\nGHI789\toffline\n";
        assert_eq!(parse_adb_devices(sample), vec!["ABC123"]);
    }
    #[test]
    fn sms_segments_gsm_and_ucs2() {
        assert_eq!(sms_segments(""), 0);
        assert_eq!(sms_segments(&"a".repeat(160)), 1);
        assert_eq!(sms_segments(&"a".repeat(161)), 2);
        assert_eq!(sms_segments(&"न".repeat(71)), 2);
    }
}
