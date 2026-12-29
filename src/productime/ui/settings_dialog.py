"""Settings: appearance, sound, notifications, background behaviour, data and backup, about."""

import sqlite3

from gi.repository import Adw, GObject, Gtk

from ..db.history import bounds
from ..paths import APP_NAME
from ..services import backup_service, desktop_integration
from . import pio
from .widgets.controls import bind_escape

NOTIFICATION_ROWS = (
    ("notify_alarms", "Alarms", "When an alarm rings, with Stop and Snooze buttons."),
    ("notify_timers", "Timers", "When a timer runs out, with Stop and Restart buttons."),
    ("notify_targets", "Targets", "When a batch ends, a break is over, or a target is complete."),
)
BACKUP_EXPLANATION = (
    "Everything you save is stored automatically on this computer. A backup copies every target, "
    "alarm, timer, and report entry into one file, so you can keep it safe or move it to another "
    "computer."
)


def _row(row_type, title: str, subtitle: str = ""):
    row = row_type(title=title, use_markup=False)
    if subtitle:
        row.set_subtitle(subtitle)
    return row


class SettingsDialog(Adw.PreferencesDialog):
    def __init__(self, window):
        super().__init__()
        self.set_title("Settings")
        self.set_search_enabled(False)
        self._window = window
        self._app = window.app
        self._syncing = False
        page = Adw.PreferencesPage(title="Settings", icon_name="productime-settings-symbolic")
        for group in (
            self._appearance_group(),
            self._sound_group(),
            self._notification_group(),
            self._background_group(),
            self._data_group(),
            self._about_group(),
        ):
            page.add(group)
        self.add(page)
        self._app.theme.subscribe(self.sync)
        bind_escape(self)
        self.sync()

    def teardown(self) -> None:
        self._app.theme.unsubscribe(self.sync)

    def _appearance_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title="Appearance")
        self.theme_toggle = Adw.ToggleGroup(valign=Gtk.Align.CENTER)
        for name, label in (("system", "System"), ("light", "Light"), ("dark", "Dark")):
            self.theme_toggle.add(Adw.Toggle(name=name, label=label))
        self.theme_toggle.connect("notify::active-name", self._on_theme_chosen)
        row = _row(Adw.ActionRow, "Theme", "System follows the GNOME style setting.")
        row.add_suffix(self.theme_toggle)
        group.add(row)
        self.lightweight_row = _row(
            Adw.SwitchRow,
            "Lightweight mode",
            "Turn off animations and interaction sounds. Alarms, timers and focus music keep their settings.",
        )
        self.lightweight_row.connect("notify::active", self._on_lightweight)
        group.add(self.lightweight_row)
        self.motion_row = _row(Adw.ComboRow, "Motion", "Respects the system animation setting.")
        self.motion_row.set_model(Gtk.StringList.new(["Full", "Reduced", "Off"]))
        self.motion_row.connect("notify::selected", self._on_motion)
        group.add(self.motion_row)
        self.splash_row = _row(
            Adw.SwitchRow, "Welcome animation", "Show Pio when opening and closing Productime."
        )
        self.splash_row.connect("notify::active", self._on_motion)
        group.add(self.splash_row)
        self.preview_row = Adw.ButtonRow(
            title="Preview Animation", start_icon_name="media-playback-start-symbolic"
        )
        self.preview_row.connect("activated", self._preview_animation)
        group.add(self.preview_row)
        return group

    def _on_lightweight(self, row, _param):
        if not self._syncing:
            self._app.repo.set_pref("lightweight_mode", "1" if row.get_active() else "0")
            self._app.apply_effects()
            self.sync()

    def _preview_animation(self, row):
        self.connect("closed", lambda *_: self._window.welcome_animation(preview=True))
        self.close()

    def _on_motion(self, row, _param):
        if self._syncing:
            return
        if row is self.motion_row:
            self._app.repo.set_pref("motion", ("full", "reduced", "off")[row.get_selected()])
        else:
            self._app.repo.set_pref("splash", "1" if row.get_active() else "0")
        self._window.apply_motion()
        self.sync()

    def _sound_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title="Sound")
        self.volume_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 5)
        self.volume_scale.set_draw_value(False)
        self.volume_scale.set_size_request(200, -1)
        self.volume_scale.set_valign(Gtk.Align.CENTER)
        self.volume_scale.update_property([Gtk.AccessibleProperty.LABEL], ["Volume"])
        self.volume_scale.connect("value-changed", self._on_volume_changed)
        volume_row = _row(Adw.ActionRow, "Volume", "Alarms, timers, Target cues and previews.")
        volume_row.add_suffix(self.volume_scale)
        self.mute_row = _row(Adw.SwitchRow, "Mute all sounds")
        self.mute_row.connect("notify::active", self._on_mute_changed)
        group.add(volume_row)
        group.add(self.mute_row)
        self.interaction_row = _row(
            Adw.SwitchRow, "Interaction sounds", "Play short sounds for the welcome, buttons and saves."
        )
        self.interaction_row.connect("notify::active", self._on_interaction)
        group.add(self.interaction_row)
        sample = _row(Adw.ActionRow, "Preview sound")
        self.effect_choice = Gtk.DropDown.new_from_strings(["Tap", "Start", "Pause", "Success", "Welcome"])
        self.effect_choice.set_valign(Gtk.Align.CENTER)
        sample.add_suffix(self.effect_choice)
        self.effect_preview = Gtk.Button(
            icon_name="media-playback-start-symbolic", valign=Gtk.Align.CENTER, tooltip_text="Play sound"
        )
        self.effect_preview.connect(
            "clicked",
            lambda _b: self._app.audio.interact(
                ("tap", "start", "pause", "success", "drop")[self.effect_choice.get_selected()]
            ),
        )
        sample.add_suffix(self.effect_preview)
        self.interaction_row.bind_property("active", sample, "sensitive", GObject.BindingFlags.SYNC_CREATE)
        group.add(sample)
        return group

    def _notification_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            title="Notifications",
            description="Shown in the GNOME notification list, with quick actions on each notification.",
        )
        self.notification_rows: dict[str, Adw.SwitchRow] = {}
        for key, title, subtitle in NOTIFICATION_ROWS:
            row = _row(Adw.SwitchRow, title, subtitle)
            row.connect("notify::active", self._on_notification_changed, key)
            self.notification_rows[key] = row
            group.add(row)
        return group

    def _background_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title="Background")
        self.keep_running_row = _row(
            Adw.SwitchRow,
            "Keep running when closed",
            "Closing the window hides it while timers, targets, or alarms are pending.",
        )
        self.keep_running_row.connect("notify::active", self._on_keep_running_changed)
        self.autostart_row = _row(
            Adw.SwitchRow,
            "Start at login",
            "Starts hidden when you log in, so alarms still ring after a restart.",
        )
        self.autostart_row.connect("notify::active", self._on_autostart_changed)
        group.add(self.keep_running_row)
        group.add(self.autostart_row)
        return group

    def _data_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title="Data and Backup", description=BACKUP_EXPLANATION)
        self.save_row = Adw.ButtonRow(
            title="Save Backup", start_icon_name="document-save-symbolic", use_markup=False
        )
        self.save_row.connect("activated", lambda _r: self._window.request_save_backup())
        self.restore_row = Adw.ButtonRow(
            title="Restore Backup", start_icon_name="document-revert-symbolic", use_markup=False
        )
        self.restore_row.connect("activated", lambda _r: self._window.request_restore())
        self.folder_row = Adw.ButtonRow(
            title="Open Data Folder", start_icon_name="folder-open-symbolic", use_markup=False
        )
        self.folder_row.connect("activated", lambda _r: self._window.open_data_folder())
        self.history_row = Adw.ButtonRow(title="Clear History", start_icon_name="user-trash-symbolic")
        self.history_row.connect("activated", self._clear_history)
        self.export_row = self._report_export_row()
        for row in (self.save_row, self.restore_row, self.export_row, self.folder_row, self.history_row):
            group.add(row)
        return group

    def _report_export_row(self):
        period, anchor = self._window.selected_report_period()
        start, end, _ = bounds(period, anchor)
        dates = f"{start:%d %b %Y}" if start == end else f"{start:%d %b %Y} to {end:%d %b %Y}"
        span = str(start) if start == end else f"{start}_to_{end}"
        export = _row(Adw.ExpanderRow, "Export report", f"{dates} · Set dates in Report")
        export.add_prefix(Gtk.Image.new_from_icon_name("productime-report-symbolic"))
        self.csv_row = _row(Adw.ActionRow, "Export CSV", "Open activity in a spreadsheet.")
        self.json_row = _row(Adw.ActionRow, "Export JSON", "For analysis only. Use Save Backup for recovery.")
        for row, kind in ((self.csv_row, "csv"), (self.json_row, "json")):
            row.set_activatable(True)
            row.add_suffix(Gtk.Image.new_from_icon_name("document-save-symbolic"))
            row.connect("activated", self._export_report, kind, span, period, anchor)
            export.add_row(row)
        return export

    def _export_report(self, _row, kind, span, period, anchor):
        def save(path):
            writer = backup_service.write_report_csv if kind == "csv" else backup_service.write_report_json
            try:
                writer(self._app.repo.report(period, anchor), path)
            except (backup_service.BackupError, sqlite3.Error) as error:
                self._window.show_error("Report could not be exported", str(error))
                return
            self.add_toast(Adw.Toast(use_markup=False, title=f"Report exported to {path.name}"))

        self._app.file_chooser.save_file(
            self._window, f"Export report as {kind.upper()}", f"productime-report-{span}.{kind}", save
        )

    def _clear_history(self, _row):
        from .history_dialog import HistoryDialog

        self.history_dialog = HistoryDialog(self._window)
        self.history_dialog.present(self._window)

    def _about_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title="About")
        version = _row(Adw.ActionRow, APP_NAME, f"{pio.TAGLINE}\nVersion {self._app.version}. MIT License.")
        version.add_prefix(self._window._brand_image(48))
        self.welcome_row = Adw.ButtonRow(
            title="Show Welcome Again", start_icon_name="productime-today-symbolic", use_markup=False
        )
        self.welcome_row.connect("activated", lambda _r: self._show_welcome())
        group.add(version)
        group.add(self.welcome_row)
        return group

    def sync(self) -> None:
        repo = self._app.repo
        self._syncing = True
        light = self._app.lightweight
        self.lightweight_row.set_active(light)
        self.motion_row.set_sensitive(not light)
        self.motion_row.set_selected(("full", "reduced", "off").index(self._window.motion))
        enabled = self._window.motion != "off"
        self.splash_row.set_active(not light and self._window.splash_enabled)
        self.splash_row.set_sensitive(not light)
        self.preview_row.set_sensitive(enabled)
        self.interaction_row.set_sensitive(not light)
        self.theme_toggle.set_active_name(self._app.theme.scheme)
        self.volume_scale.set_value(self._app.audio.volume)
        self.mute_row.set_active(self._app.audio.muted)
        self.interaction_row.set_active(self._app.audio.interaction_sounds)
        for key, row in self.notification_rows.items():
            row.set_active(repo.get_pref(key, "1") == "1")
        self.keep_running_row.set_active(self._window.keep_running_when_closed())
        self.autostart_row.set_active(desktop_integration.autostart_enabled(self._app.config_dir))
        self._syncing = False

    def _on_theme_chosen(self, toggle, _param) -> None:
        if not self._syncing and toggle.get_active_name():
            self._app.theme.set_scheme(toggle.get_active_name())

    def _on_volume_changed(self, scale: Gtk.Scale) -> None:
        value = int(scale.get_value())
        if self._syncing or value == self._app.audio.volume:
            return
        self._app.audio.set_volume(value)
        self._app.repo.set_pref("volume", str(value))

    def _on_interaction(self, row, _param):
        if not self._syncing:
            self._app.audio.interaction_sounds = row.get_active()
            self._app.repo.set_pref("interaction_sounds", "1" if row.get_active() else "0")

    def _on_mute_changed(self, row, _param) -> None:
        if self._syncing:
            return
        self._app.audio.set_muted(row.get_active())
        self._app.repo.set_pref("muted", "1" if row.get_active() else "0")

    def _on_notification_changed(self, row, _param, key: str) -> None:
        if not self._syncing:
            self._app.repo.set_pref(key, "1" if row.get_active() else "0")

    def _on_keep_running_changed(self, row, _param) -> None:
        if not self._syncing:
            self._window.set_keep_running(row.get_active())

    def _on_autostart_changed(self, row, _param) -> None:
        if self._syncing:
            return
        try:
            desktop_integration.set_autostart(self._app.config_dir, row.get_active())
        except OSError as error:
            self._window.show_error("Start at login could not be changed", str(error))
            self.sync()

    def _show_welcome(self) -> None:
        self.connect("closed", lambda *_: self._window.open_welcome())
        self.close()
