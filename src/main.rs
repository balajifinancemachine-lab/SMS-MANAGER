#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod theme;

use chrono::Local;
use eframe::egui::{self, Color32, Margin, RichText};
use std::os::windows::process::CommandExt;
use std::process::Command;
use theme::{accent_btn, apply_theme, card_frame, header_bar, stat_card, Palette};

const CREATE_NO_WINDOW: u32 = 0x0800_0000;

fn run_adb(serial: &str, args: &[&str]) -> Result<String, String> {
    let mut cmd = Command::new("adb");
    if !serial.trim().is_empty() { cmd.args(["-s", serial.trim()]); }
    cmd.args(args).creation_flags(CREATE_NO_WINDOW);
    let out = cmd.output().map_err(|e| format!("adb failed: {e}"))?;
    if out.status.success() { Ok(String::from_utf8_lossy(&out.stdout).trim().to_string()) }
    else { Err(String::from_utf8_lossy(&out.stderr).trim().to_string()) }
}

struct SmsApp {
    devices: Vec<String>,
    selected: String,
    phone: String,
    message: String,
    logs: Vec<String>,
    status: String,
    sent_count: usize,
    dark: bool,
}

impl SmsApp {
    fn new() -> Self {
        let mut a = Self {
            devices: Vec::new(),
            selected: String::new(),
            phone: String::new(),
            message: String::new(),
            logs: Vec::new(),
            status: "Ready".to_string(),
            sent_count: 0,
            dark: false,
        };
        a.log("SMS Manager Pro (Native Rust) started");
        a.refresh();
        a
    }
    fn log(&mut self, msg: impl Into<String>) {
        self.logs.push(format!("[{}] {}", Local::now().format("%H:%M:%S"), msg.into()));
    }
    fn refresh(&mut self) {
        if let Ok(out) = run_adb("", &["devices", "-l"]) {
            self.devices = out.lines()
                .filter(|l| !l.trim().is_empty() && !l.starts_with("List of") && !l.starts_with('*'))
                .filter_map(|l| l.split_whitespace().next().map(|s| s.to_string()))
                .collect();
            if self.selected.is_empty() {
                if let Some(d) = self.devices.first() { self.selected = d.clone(); }
            }
            self.status = format!("{} device(s)", self.devices.len());
        }
    }
}

impl eframe::App for SmsApp {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        let p = Palette::new(self.dark);
        egui::TopBottomPanel::top("top").frame(egui::Frame::new().fill(p.bg).inner_margin(Margin::symmetric(14, 10))).show(ctx, |ui| {
            header_bar(ui, &p, "SM", p.sky, "SMS Manager Pro", "ADB SMS composer & device dispatch assistant", &self.status, &mut self.dark);
        });

        let p = Palette::new(self.dark);
        let chars = self.message.chars().count();

        egui::CentralPanel::default().frame(egui::Frame::new().fill(p.bg).inner_margin(Margin::symmetric(14, 6))).show(ctx, |ui| {
            ui.horizontal(|ui| {
                stat_card(ui, &p, Color32::from_rgb(224, 242, 254), p.sky, "D", &format!("{}", self.devices.len()), "ADB Devices");
                stat_card(ui, &p, Color32::from_rgb(220, 252, 231), p.emerald, "S", &format!("{}", self.sent_count), "Composed");
                stat_card(ui, &p, Color32::from_rgb(254, 243, 199), p.amber, "C", &format!("{chars}"), "Message Chars");
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    if accent_btn(ui, "Refresh Devices", p.sky).clicked() { self.refresh(); }
                });
            });
            ui.add_space(10.0);

            card_frame(&p).show(ui, |ui| {
                ui.set_min_width(ui.available_width());
                ui.label(RichText::new("Compose SMS").size(15.0).strong().color(p.text));
                ui.add_space(4.0);
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Device:").strong().color(p.muted));
                    egui::ComboBox::from_id_salt("sms_dev")
                        .selected_text(if self.selected.is_empty() { "(none)" } else { &self.selected })
                        .show_ui(ui, |ui| {
                            for d in &self.devices { ui.selectable_value(&mut self.selected, d.clone(), d); }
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
                    if accent_btn(ui, "Open SMS Composer on Phone", p.emerald).clicked() {
                        let ph: String = self.phone.chars().filter(|c| c.is_ascii_digit() || *c == '+').collect();
                        let ser = self.selected.clone();
                        let uri = format!("sms:{ph}");
                        let body = self.message.clone();
                        match run_adb(&ser, &["shell", "am", "start", "-a", "android.intent.action.SENDTO", "-d", &uri, "--es", "sms_body", &body]) {
                            Ok(o) => {
                                self.sent_count += 1;
                                self.status = format!("Composed to {ph}");
                                self.log(format!("{ser}: {o}"));
                            }
                            Err(e) => self.log(e),
                        }
                    }
                    if accent_btn(ui, "Copy Message", p.indigo).clicked() {
                        if let Ok(mut cb) = arboard::Clipboard::new() {
                            let _ = cb.set_text(self.message.clone());
                            self.status = "Copied".to_string();
                        }
                    }
                });
            });
            ui.add_space(10.0);

            card_frame(&p).show(ui, |ui| {
                ui.set_min_width(ui.available_width());
                ui.set_min_height(200.0);
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Activity Log").size(14.0).strong().color(p.text));
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if ui.button("Clear").clicked() { self.logs.clear(); }
                    });
                });
                egui::ScrollArea::vertical().max_height(170.0).show(ui, |ui| {
                    for l in &self.logs { ui.monospace(l); }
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
        Ok(Box::new(SmsApp::new()))
    }))
}
