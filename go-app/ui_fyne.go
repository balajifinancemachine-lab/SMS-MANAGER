package main

import (
	"bytes"
	"encoding/json"
	"io"
	"net/http"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"time"

	"fyne.io/fyne/v2"
	"fyne.io/fyne/v2/app"
	"fyne.io/fyne/v2/container"
	"fyne.io/fyne/v2/theme"
	"fyne.io/fyne/v2/widget"
)

func smsGet(u string) string {
	c := http.Client{Timeout: 8 * time.Second}
	r, err := c.Get(u)
	if err != nil {
		return "Error: " + err.Error()
	}
	defer r.Body.Close()
	b, _ := io.ReadAll(r.Body)
	var buf bytes.Buffer
	if json.Indent(&buf, b, "", "  ") == nil {
		return buf.String()
	}
	return string(b)
}

func runAppFyneGUI(apiURL string) {
	a := app.NewWithID("com.jmd.smsmanager")
	isDark := true
	a.Settings().SetTheme(theme.DarkTheme())
	w := a.NewWindow(appTitle + " — Native Go (Fyne)")
	w.Resize(fyne.NewSize(1080, 720))

	status := widget.NewLabel("Ready")
	themeBtn := widget.NewButton("Light Theme", nil)
	themeBtn.OnTapped = func() {
		isDark = !isDark
		if isDark {
			a.Settings().SetTheme(theme.DarkTheme())
			themeBtn.SetText("Light Theme")
		} else {
			a.Settings().SetTheme(theme.LightTheme())
			themeBtn.SetText("Dark Theme")
		}
	}
	header := container.NewBorder(nil, nil,
		widget.NewLabelWithStyle(appTitle, fyne.TextAlignLeading, fyne.TextStyle{Bold: true}),
		container.NewHBox(status, themeBtn),
	)

	devOut := widget.NewMultiLineEntry()
	devOut.Disable()
	loadDevs := func() { devOut.SetText(smsGet(apiURL + "/api/devices")); status.SetText("Devices refreshed") }
	loadDevs()
	devTab := container.NewBorder(container.NewHBox(widget.NewButton("Refresh ADB Devices", loadDevs)), nil, nil, nil, devOut)

	phone := widget.NewEntry()
	phone.SetPlaceHolder("919876543210")
	msg := widget.NewMultiLineEntry()
	msg.SetPlaceHolder("SMS message body...")
	out := widget.NewLabel("")
	sendBtn := widget.NewButton("Send SMS", func() {
		body, _ := json.Marshal(map[string]string{"phone": strings.TrimSpace(phone.Text), "message": msg.Text})
		resp, err := http.Post(apiURL+"/api/sms", "application/json", bytes.NewReader(body))
		if err != nil {
			out.SetText("Error: " + err.Error())
			return
		}
		defer resp.Body.Close()
		b, _ := io.ReadAll(resp.Body)
		out.SetText(string(b))
		status.SetText("SMS request sent")
	})
	sendBtn.Importance = widget.HighImportance
	sendTab := container.NewVBox(widget.NewForm(widget.NewFormItem("Phone", phone), widget.NewFormItem("Message", msg)), sendBtn, out)

	infoView := widget.NewMultiLineEntry()
	infoView.Disable()
	infoView.SetText(smsGet(apiURL + "/api/info"))
	srcTab := container.NewBorder(
		container.NewHBox(
			widget.NewButton("Open Folder", func() { cmd := exec.Command("explorer.exe", appDir); cmd.SysProcAttr = &syscall.SysProcAttr{CreationFlags: 0x08000000}; _ = cmd.Start() }),
			widget.NewButton("Extract Source", func() {
				if err := extractSource(filepath.Join(appDir, "extracted_source")); err != nil {
					status.SetText("Error: " + err.Error())
				} else {
					status.SetText("Source extracted")
				}
			}),
		),
		nil, nil, nil, infoView,
	)

	tabs := container.NewAppTabs(
		container.NewTabItem("Devices", devTab),
		container.NewTabItem("Send SMS", sendTab),
		container.NewTabItem("Info & Source", srcTab),
	)
	tabs.SetTabLocation(container.TabLocationLeading)
	w.SetContent(container.NewBorder(header, nil, nil, nil, tabs))
	w.ShowAndRun()
}
