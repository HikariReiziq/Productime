import stat
import unittest
from datetime import date, datetime

import _bootstrap  # noqa: F401

from productime.domain.models import Sound, TargetConfig
from productime.domain.report_insights import ReportInsights
from productime.domain.validation import ValidationError
from support import EXAMPLE_1, EXAMPLE_2, TempData, alarm_draft, timer_draft


class DatabaseTestCase(unittest.TestCase):
    def setUp(self):
        self.data = TempData()
        self.addCleanup(self.data.close)
        self.repo = self.data.repo

    def count(self, table):
        allowed = {"targets", "target_batches", "alarms", "timers", "focus_logs", "sounds"}
        self.assertIn(table, allowed)
        return self.repo.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]  # noqa: S608

    def log(self, when, seconds, completed=True, title="Subtask", target_id=None, source="target_batch"):
        return self.repo.add_focus_log(
            source_type=source,
            title=title,
            tag_label="Study",
            started_at=when,
            ended_at=when,
            duration_seconds=seconds,
            subtask_completed=completed,
            target_id=target_id,
        )


class StorageSetupTests(DatabaseTestCase):
    def test_data_directory_and_database_are_private_to_the_user(self):
        db_path = self.data.data_dir / "productime.db"

        self.assertEqual(stat.S_IMODE(self.data.data_dir.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(db_path.stat().st_mode), 0o600)

    def test_database_runs_in_wal_mode_with_foreign_keys(self):
        self.assertEqual(self.repo.conn.execute("PRAGMA journal_mode").fetchone()[0], "wal")
        self.assertEqual(self.repo.conn.execute("PRAGMA foreign_keys").fetchone()[0], 1)

    def test_eight_bundled_sounds_are_seeded_exactly_once(self):
        expected = {
            "bundled-interface": "mixkit-software-interface-remove-2576.wav",
            "bundled-urgent": "mixkit-urgent-simple-tone-loop-2976.wav",
            "bundled-8footdino": "8footdino_on_scratch-alarm.mp3",
            "bundled-biohazard": "biohazard-alarm.mp3",
            "bundled-community": "community-alarm.mp3",
            "bundled-digital": "digital-alarm-clock.mp3",
            "bundled-funny": "funny-alarm.mp3",
            "bundled-lofi": "lo-fi-alarm-clock.mp3",
        }

        repo = self.data.reopen()

        sounds = {s.id: s.file_path for s in repo.list_sounds()}
        self.assertEqual(sounds, expected)

    def test_first_run_has_no_user_data(self):
        for table in ("targets", "alarms", "timers", "focus_logs"):
            self.assertEqual(self.count(table), 0, table)


class TargetRepositoryTests(DatabaseTestCase):
    def test_listing_many_targets_fetches_batches_once_in_order(self):
        expected = [self.repo.create_target(EXAMPLE_1) for _ in range(10)]
        queries = []
        self.repo.conn.set_trace_callback(queries.append)
        actual = self.repo.list_targets()
        self.repo.conn.set_trace_callback(None)
        self.assertEqual(actual, expected[::-1])
        self.assertEqual(len(queries), 2)

    def test_target_round_trips_with_every_batch_and_subtask(self):
        created = self.repo.create_target(EXAMPLE_1)

        loaded = self.repo.get_target(created.id)

        self.assertEqual(loaded.name, "Website Profile Company")
        self.assertEqual(loaded.config, EXAMPLE_1.config)
        self.assertEqual((loaded.snooze_limit, loaded.sound_id), (3, "bundled-digital"))
        self.assertEqual(loaded.status, "planned")
        self.assertEqual([b.subtask_title for b in loaded.batches], list(EXAMPLE_1.subtask_titles))
        self.assertEqual([b.break_type for b in loaded.batches], ["short", "short", "long"] * 2)
        self.assertEqual(loaded.total_timeline_minutes, 400)

    def test_custom_category_is_stored_with_a_neutral_colour(self):
        from dataclasses import replace

        created = self.repo.create_target(replace(EXAMPLE_1, tag_label="Skripsi"))

        loaded = self.repo.get_target(created.id)
        self.assertEqual((loaded.tag_label, loaded.tag_color), ("Skripsi", "gray"))
        self.repo.update_target(created.id, replace(EXAMPLE_1, tag_label="Coding"))
        self.assertEqual(self.repo.get_target(created.id).tag_color, "blue")

    def test_unlimited_snooze_is_stored_as_null(self):
        created = self.repo.create_target(EXAMPLE_2)

        self.assertIsNone(self.repo.get_target(created.id).snooze_limit)
        self.assertEqual(self.repo.get_target(created.id).total_timeline_minutes, 290)

    def test_update_replaces_the_batch_plan(self):
        created = self.repo.create_target(EXAMPLE_1)

        self.repo.update_target(created.id, EXAMPLE_2)

        loaded = self.repo.get_target(created.id)
        self.assertEqual(len(loaded.batches), 8)
        self.assertEqual(self.count("target_batches"), 8)
        self.assertEqual(loaded.name, "Belajar Pemrograman Mobile")

    def test_delete_cascades_to_batches(self):
        created = self.repo.create_target(EXAMPLE_1)

        self.repo.delete_target(created.id)

        self.assertEqual((self.count("targets"), self.count("target_batches")), (0, 0))

    def test_invalid_target_is_rejected_and_nothing_is_written(self):
        from dataclasses import replace

        bad = replace(EXAMPLE_1, config=TargetConfig(0, 50, 10))

        with self.assertRaises(ValidationError):
            self.repo.create_target(bad)
        with self.assertRaises(ValidationError):
            self.repo.create_target(replace(EXAMPLE_1, sound_id="bundled-missing"))

        self.assertEqual((self.count("targets"), self.count("target_batches")), (0, 0))

    def test_hostile_text_is_stored_literally(self):
        from dataclasses import replace

        name = "Robert'); DROP TABLE targets;--"

        created = self.repo.create_target(replace(EXAMPLE_1, name=name))

        self.assertEqual(self.repo.get_target(created.id).name, name)
        self.assertEqual(self.count("targets"), 1)

    def test_batch_progress_and_status_are_saved(self):
        target = self.repo.create_target(EXAMPLE_1)
        batch = target.batches[0]
        batch.status, batch.actual_work_seconds, batch.snooze_count = "active", 1200, 2

        self.repo.save_batch_progress(batch)
        self.repo.set_target_status(target.id, "in_progress")

        loaded = self.repo.get_target(target.id)
        self.assertEqual(loaded.status, "in_progress")
        self.assertEqual(
            (loaded.batches[0].status, loaded.batches[0].actual_work_seconds, loaded.batches[0].snooze_count),
            ("active", 1200, 2),
        )

    def test_reset_clears_progress_for_a_rerun(self):
        target = self.repo.create_target(EXAMPLE_1)
        batch = target.batches[0]
        batch.status, batch.actual_work_seconds = "completed", 3000
        self.repo.save_batch_progress(batch)
        self.repo.set_target_status(target.id, "completed")

        self.repo.reset_target_progress(target.id)

        loaded = self.repo.get_target(target.id)
        self.assertEqual(loaded.status, "planned")
        self.assertEqual({b.status for b in loaded.batches}, {"pending"})
        self.assertEqual(loaded.batches[0].actual_work_seconds, 0)


class AlarmAndTimerRepositoryTests(DatabaseTestCase):
    def test_alarm_round_trips_with_repeat_days_and_mission(self):
        draft = alarm_draft(
            repeat_days=(1, 3, 5), mission_mode="math", mission_count=3, mission_difficulty="hard"
        )

        created = self.repo.create_alarm(draft)

        loaded = self.repo.get_alarm(created.id)
        self.assertEqual(loaded.repeat_days, (1, 3, 5))
        self.assertEqual(
            (loaded.mission_mode, loaded.mission_count, loaded.mission_difficulty), ("math", 3, "hard")
        )
        self.assertEqual((loaded.hour_24, loaded.minute, loaded.enabled), (8, 5, True))

    def test_alarm_can_be_toggled_edited_and_deleted(self):
        created = self.repo.create_alarm(alarm_draft())

        self.repo.set_alarm_enabled(created.id, False)
        self.assertFalse(self.repo.get_alarm(created.id).enabled)
        self.repo.update_alarm(created.id, alarm_draft(name="Gym", hour_24=17))
        self.assertEqual(
            (self.repo.get_alarm(created.id).name, self.repo.get_alarm(created.id).hour_24), ("Gym", 17)
        )
        self.repo.delete_alarm(created.id)

        self.assertEqual(self.repo.list_alarms(), [])

    def test_timer_round_trips_and_can_be_edited_and_deleted(self):
        created = self.repo.create_timer(timer_draft())

        self.repo.update_timer(created.id, timer_draft(name="Laundry", duration_seconds=3600))
        loaded = self.repo.get_timer(created.id)
        self.assertEqual((loaded.name, loaded.duration_seconds), ("Laundry", 3600))
        self.assertEqual(loaded.sound_id, "bundled-funny")
        self.repo.delete_timer(created.id)

        self.assertEqual(self.repo.list_timers(), [])

    def test_deleting_a_custom_sound_moves_its_users_to_the_default_sound(self):
        self.repo.add_sound(Sound("custom-abc", "My song", "custom", "abc.mp3", 3.0))
        alarm = self.repo.create_alarm(alarm_draft(sound_id="custom-abc"))
        timer = self.repo.create_timer(timer_draft(sound_id="custom-abc"))

        self.repo.delete_sound("custom-abc")

        self.assertIsNone(self.repo.get_sound("custom-abc"))
        self.assertEqual(self.repo.get_alarm(alarm.id).sound_id, "bundled-digital")
        self.assertEqual(self.repo.get_timer(timer.id).sound_id, "bundled-digital")

    def test_bundled_sounds_cannot_be_deleted(self):
        self.repo.delete_sound("bundled-digital")

        self.assertIsNotNone(self.repo.get_sound("bundled-digital"))


class SchemaUpgradeTests(DatabaseTestCase):
    """Alarms saved by version 1.1 must survive the upgrade that adds the click mission."""

    OLD_ALARMS = (
        "CREATE TABLE alarms (id TEXT PRIMARY KEY, name TEXT NOT NULL,"
        " hour_24 INTEGER NOT NULL CHECK (hour_24 BETWEEN 0 AND 23),"
        " minute INTEGER NOT NULL CHECK (minute BETWEEN 0 AND 59),"
        " repeat_days_json TEXT NOT NULL DEFAULT '[]', sound_id TEXT NOT NULL REFERENCES sounds(id),"
        " snooze_interval_minutes INTEGER NOT NULL DEFAULT 5"
        " CHECK (snooze_interval_minutes IN (1,5,10,15,20,25,30)), snooze_limit INTEGER NULL,"
        " mission_mode TEXT NOT NULL DEFAULT 'off' CHECK (mission_mode IN ('off', 'typing', 'math')),"
        " mission_count INTEGER NOT NULL DEFAULT 1 CHECK (mission_count BETWEEN 1 AND 3),"
        " mission_difficulty TEXT NOT NULL DEFAULT 'easy'"
        " CHECK (mission_difficulty IN ('easy', 'medium', 'hard')),"
        " enabled INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL DEFAULT (datetime('now')))"
    )

    def make_version_1(self):
        conn = self.repo.conn
        conn.execute("DROP TABLE alarms")
        conn.execute(self.OLD_ALARMS)
        conn.execute("PRAGMA user_version = 0")
        with conn:
            conn.execute(
                "INSERT INTO alarms (id, name, hour_24, minute, repeat_days_json, sound_id,"
                " snooze_interval_minutes, snooze_limit, mission_mode, mission_count,"
                " mission_difficulty, enabled, created_at) VALUES"
                " ('a1', 'Kuliah pagi', 6, 30, '[1,2,3,4,5]', 'bundled-lofi', 10, 2, 'math', 3, 'hard', 1,"
                " '2026-11-01 06:00:00')"
            )

    def test_old_alarms_keep_every_field_after_the_upgrade(self):
        self.make_version_1()

        repo = self.data.reopen()

        alarm = repo.get_alarm("a1")
        self.assertEqual(
            (alarm.name, alarm.hour_24, alarm.minute, alarm.repeat_days),
            ("Kuliah pagi", 6, 30, (1, 2, 3, 4, 5)),
        )
        self.assertEqual(
            (alarm.sound_id, alarm.snooze_interval_minutes, alarm.snooze_limit), ("bundled-lofi", 10, 2)
        )
        self.assertEqual(
            (alarm.mission_mode, alarm.mission_count, alarm.mission_difficulty), ("math", 3, "hard")
        )
        self.assertEqual(
            (alarm.enabled, alarm.created_at, alarm.mission_clicks), (True, "2026-11-01 06:00:00", 30)
        )
        self.assertEqual(repo.conn.execute("PRAGMA user_version").fetchone()[0], 3)

    def test_upgraded_database_stores_click_missions(self):
        self.make_version_1()
        repo = self.data.reopen()

        alarm = repo.create_alarm(alarm_draft(mission_mode="click", mission_clicks=50))

        self.assertEqual((alarm.mission_mode, alarm.mission_clicks), ("click", 50))
        repo = self.data.reopen()
        self.assertEqual(repo.get_alarm(alarm.id).mission_clicks, 50)

    def test_opening_an_upgraded_database_again_changes_nothing(self):
        alarm = self.repo.create_alarm(alarm_draft(mission_mode="click", mission_clicks=20))

        repo = self.data.reopen()
        repo = self.data.reopen()

        self.assertEqual(repo.get_alarm(alarm.id).mission_clicks, 20)
        self.assertEqual(len(repo.list_alarms()), 1)


class PersistenceTests(DatabaseTestCase):
    def test_saved_data_survives_closing_and_reopening_the_database(self):
        target = self.repo.create_target(EXAMPLE_1)
        alarm = self.repo.create_alarm(alarm_draft())
        timer = self.repo.create_timer(timer_draft())
        self.log(datetime(2026, 11, 16, 9, 0), 3000, title="Membuat PRD", target_id=target.id)
        self.repo.set_pref("theme", "dark")

        repo = self.data.reopen()

        self.assertEqual(repo.get_target(target.id).batches[5].subtask_title, "Finish selesai semua")
        self.assertEqual(repo.get_alarm(alarm.id).name, "Morning class")
        self.assertEqual(repo.get_timer(timer.id).duration_seconds, 90)
        self.assertEqual(repo.report("day", date(2026, 11, 16)).task_completed, 1)
        self.assertEqual(repo.get_pref("theme", "light"), "dark")

    def test_preferences_fall_back_to_the_default(self):
        self.assertEqual(self.repo.get_pref("volume", "100"), "100")
        self.repo.set_pref("volume", "40")
        self.repo.set_pref("volume", "55")

        self.assertEqual(self.repo.get_pref("volume", "100"), "55")


class ReportAggregationTests(DatabaseTestCase):
    def test_completed_estimate_uses_the_whole_batch_not_just_the_last_day(self):
        target = self.repo.create_target(EXAMPLE_2)
        run = self.repo.start_run(target, datetime(2026, 5, 31, 23, 40))
        self.repo.save_activity(
            run,
            1,
            {
                ("2026-05-31", 23): (1200000, 0, 0, 0),
                ("2026-06-01", 0): (300000, 300000, 1, 1),
            },
        )
        self.repo.save_activity(run, 2, {("2026-07-01", 0): (60000, 0, 0, 1)})
        for period in ("day", "week", "month"):
            with self.subTest(period=period):
                before = self.repo.report(period, date(2026, 5, 31))
                self.assertEqual(before.focus_seconds, 1200)
                self.assertEqual(ReportInsights(before).count, 0)
                report = self.repo.report(period, date(2026, 6, 1))
                info = ReportInsights(report)
                self.assertEqual((report.focus_seconds, report.subtasks_done), (600, 1))
                self.assertEqual((info.planned, info.actual, info.difference), (1500, 1800, 300))
                self.assertEqual((info.on_time, info.count, info.over), (0, 1, 1))
                self.assertEqual(sum(report.planned_buckets), 0)

    def test_previous_request_is_remembered_without_attributing_it_to_today(self):
        target = self.repo.create_target(EXAMPLE_2)
        run = self.repo.start_run(target, datetime(2026, 11, 15, 23))
        self.repo.save_activity(
            run,
            1,
            {
                ("2026-11-15", 23): (1500000, 0, 1, 0),
                ("2026-11-16", 0): (0, 6000, 0, 1),
            },
        )
        self.repo.save_activity(run, 2, {("2026-11-16", 1): (1500000, 2000, 1, 1)})
        report = self.repo.report("day", date(2026, 11, 16))
        self.assertEqual((report.extensions, report.extra_seconds, report.on_time_percent), (1, 8, 0))
        self.assertIsNone(report.average_extension_seconds)
        self.assertEqual(self.repo.report("month", date(2026, 11, 16)).average_extension_seconds, 4)

    def test_many_runs_share_three_report_queries(self):
        target = self.repo.create_target(EXAMPLE_2)
        for _ in range(100):
            run = self.repo.start_run(target, datetime(2026, 11, 16, 8))
            self.repo.save_activity(run, 1, {("2026-11-16", 8): (60000, 0, 0, 1)})
        statements = []
        self.repo.conn.set_trace_callback(statements.append)
        try:
            info = ReportInsights(self.repo.report("month", date(2026, 11, 16)))
        finally:
            self.repo.conn.set_trace_callback(None)
        self.assertEqual((info.count, info.on_time, info.open_count), (100, 100, 700))
        self.assertEqual(len(statements), 3)

    def test_day_report_counts_completed_subtasks_and_sums_time_per_hour(self):
        target = self.repo.create_target(EXAMPLE_1)
        self.log(datetime(2026, 11, 16, 9, 10), 3000, title="Membuat PRD", target_id=target.id)
        self.log(datetime(2026, 11, 16, 9, 50), 600, completed=False, title="Membuat desain")
        self.log(datetime(2026, 11, 16, 14, 0), 1500, title="Coding backend")
        self.log(datetime(2026, 11, 17, 9, 0), 999, title="Other day")

        report = self.repo.report("day", date(2026, 11, 16))

        self.assertEqual((report.task_completed, report.total_seconds), (2, 5100))
        self.assertEqual(len(report.bucket_seconds), 24)
        self.assertEqual((report.bucket_seconds[9], report.bucket_seconds[14]), (3600, 1500))
        self.assertEqual(sum(report.bucket_seconds), 5100)
        titles = [log.title for log in report.logs]
        self.assertEqual(titles, ["Coding backend", "Membuat desain", "Membuat PRD"])
        self.assertEqual(report.logs[2].target_name, "Website Profile Company")

    def test_week_report_groups_monday_to_sunday(self):
        self.log(datetime(2026, 11, 16, 9, 0), 1800)
        self.log(datetime(2026, 11, 18, 9, 0), 1200)
        self.log(datetime(2026, 11, 22, 23, 30), 600, completed=False)
        self.log(datetime(2026, 11, 23, 0, 30), 5000)
        self.log(datetime(2026, 11, 15, 12, 0), 7000)

        report = self.repo.report("week", date(2026, 11, 19))

        self.assertEqual(report.bucket_labels, ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"))
        self.assertEqual(report.bucket_seconds, (1800, 0, 1200, 0, 0, 0, 600))
        self.assertEqual((report.start_date, report.end_date), ("2026-11-16", "2026-11-22"))
        self.assertEqual((report.task_completed, report.total_seconds), (2, 3600))

    def test_month_includes_february_29_but_excludes_march(self):
        self.log(datetime(2028, 2, 29, 23, 30), 600)
        self.log(datetime(2028, 3, 1, 0, 30), 800)
        report = self.repo.report("month", date(2028, 2, 2))
        self.assertEqual((report.start_date, report.end_date), ("2028-02-01", "2028-02-29"))
        self.assertEqual(len(report.bucket_labels), 29)
        self.assertEqual((report.focus_seconds, report.bucket_seconds[-1]), (600, 600))

    def test_empty_period_reports_zero_without_inventing_rows(self):
        report = self.repo.report("day", date(2026, 11, 16))

        self.assertEqual((report.task_completed, report.total_seconds, report.logs), (0, 0, ()))
        self.assertEqual(sum(report.bucket_seconds), 0)

    def test_timer_logs_add_time_but_not_completed_tasks(self):
        self.log(datetime(2026, 11, 16, 10, 0), 180, completed=False, title="Tea", source="timer")

        report = self.repo.report("day", date(2026, 11, 16))

        self.assertEqual((report.task_completed, report.total_seconds), (0, 180))


if __name__ == "__main__":
    unittest.main()
