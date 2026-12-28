#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use chrono::Local;
use eframe::egui;
use std::os::windows::process::CommandExt;
use std::process::Command;

const CREATE_NO_WINDOW: u32 = 0x0800_0000;

fn run_adb(serial: &str, args: &[&str]) -> Result<String, String> {
    let mut cmd = Command::new("adb");
    if !serial.trim().is_empty() {
        cmd.args(["-s", serial.trim()]);
    }
    cmd.args(args).creation_flags(CREATE_NO_WINDOW);
    let out = cmd.output().map_err(|e| format!("adb failed: {e}"))?;
    if out.status.success() {
        Ok(String::from_utf8_lossy(&out.stdout).trim().to_string())
    } else {
        Err(String::from_utf8_lossy(&out.stderr).trim().to_string())
    }
}

struct SmsApp {
    devices: Vec<String>,
    selected: String,
    phone: String,
    message: String,
    logs: Vec<String>,
    status: String,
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
            self.devices = out
                .lines()
                .filter(|l| !l.trim().is_empty() && !l.starts_with("List of") && !l.starts_with('*'))
                .filter_map(|l| l.split_whitespace().next().map(|s| s.to_string()))
                .collect();
            if self.selected.is_empty() {
                if let Some(d) = self.devices.first() {
                    self.selected = d.clone();
                }
            }
            self.status = format!("{} device(s)", self.devices.len());
        }
    }
}

impl eframe::App for SmsApp {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        egui::TopBottomPanel::top("top").show(ctx, |ui| {
            ui.horizontal(|ui| {
                ui.heading("SMS Manager Pro");
                ui.separator();
                if ui.button("Refresh Devices").clicked() {
                    self.refresh();
                }
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    ui.label(egui::RichText::new(&self.status).strong().color(egui::Color32::from_rgb(16, 198, 138)));
                });
            });
        });

        egui::CentralPanel::default().show(ctx, |ui| {
            ui.horizontal(|ui| {
                ui.label("Device:");
                egui::ComboBox::from_id_salt("sms_dev")
                    .selected_text(if self.selected.is_empty() { "(none)" } else { &self.selected })
                    .show_ui(ui, |ui| {
                        for d in &self.devices {
                            ui.selectable_value(&mut self.selected, d.clone(), d);
                        }
                    });
            });
            ui.horizontal(|ui| {
                ui.label("Phone:");
                ui.text_edit_singleline(&mut self.phone);
            });
            ui.label("Message:");
            ui.add(egui::TextEdit::multiline(&mut self.message).desired_width(f32::INFINITY).desired_rows(5));
            if ui.button("Open SMS Composer on Phone").clicked() {
                let p: String = self.phone.chars().filter(|c| c.is_ascii_digit() || *c == '+').collect();
                let ser = self.selected.clone();
                let uri = format!("sms:{p}");
                let body = self.message.clone();
                match run_adb(
                    &ser,
                    &[
                        "shell", "am", "start", "-a", "android.intent.action.SENDTO",
                        "-d", &uri, "--es", "sms_body", &body,
                    ],
                ) {
                    Ok(o) => {
                        self.status = format!("Composed SMS to {p}");
                        self.log(format!("{ser}: {o}"));
                    }
                    Err(e) => self.log(e),
                }
            }
            ui.separator();
            ui.strong("Logs");
            egui::ScrollArea::vertical().show(ui, |ui| {
                for l in &self.logs {
                    ui.monospace(l);
                }
            });
        });
    }
}

fn main() -> eframe::Result<()> {
    let opts = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default().with_inner_size([1020.0, 660.0]),
        ..Default::default()
    };
    eframe::run_native(
        "SMS Manager Pro (Rust)",
        opts,
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(egui::Visuals::dark());
            Ok(Box::new(SmsApp::new()))
        }),
    )
}
