import sqlite3
import unittest
from datetime import date, datetime

import _bootstrap  # noqa: F401

from productime.db.history import deletion_range
from productime.services import backup_service
from productime.services.audio_service import SoundLibrary
from productime.services.clock import FakeClock
from productime.services.scheduler_service import Scheduler
from support import ASSETS, FakeAudio, RecordingNotifier, TempData, short_target, timer_draft

DAY = date(2028, 2, 29)


class ClearHistoryTests(unittest.TestCase):
    def setUp(self):
        self.data = TempData()
        self.addCleanup(self.data.close)
        self.repo = self.data.repo
        self.clock = FakeClock(datetime(2028, 2, 29, 23, 59, 30))
        self.scheduler = Scheduler(self.repo, self.clock, FakeAudio(), RecordingNotifier())
        self.target = self.repo.create_target(short_target())
        self.scheduler.start_target(self.target.id)

    def advance(self, seconds):
        self.clock.advance(seconds)
        self.scheduler.poll()

    def test_period_boundaries(self):
        self.assertEqual(deletion_range("Last Month", date(2028, 3, 1)), (DAY.replace(day=1), DAY))
        self.assertEqual(deletion_range("Last Year", DAY), (date(2027, 1, 1), date(2027, 12, 31)))
        self.assertEqual(deletion_range("This Month", DAY), (date(2028, 2, 1), DAY))
        self.assertEqual(deletion_range("Yesterday", date(2028, 1, 1)), (date(2027, 12, 31),) * 2)
        for dates in [(DAY, date(2027, 1, 1)), (DAY, date(2029, 1, 1))]:
            with self.assertRaises(ValueError):
                deletion_range("Custom Range", DAY, *dates)

    def test_active_session_protected_and_timer_preset_retained(self):
        timer = self.repo.create_timer(timer_draft(duration_seconds=5))
        self.scheduler.start_timer(timer.id)
        self.advance(10)
        self.scheduler.pause_session()
        session = self.scheduler.session
        preview = self.repo.preview_history_deletion(DAY, DAY, session.run_id)
        self.assertEqual((preview.protected, preview.timers, preview.runs), (1, 1, 0))
        self.assertTrue(self.repo.delete_history(preview, session.run_id))
        self.assertIsNotNone(self.repo.get_timer(timer.id))
        self.assertEqual(self.repo.report("day", DAY).focus_seconds, 10)
        self.assertIsNotNone(self.repo.get_target(self.target.id))
        self.assertFalse(self.repo.preview_history_deletion(DAY, DAY, session.run_id).has_data)

    def test_partial_batch_keeps_only_next_day_and_round_trips(self):
        self.advance(50)
        self.scheduler.complete_subtask()
        self.scheduler.quit_session()
        preview = self.repo.preview_history_deletion(DAY, DAY)
        self.assertEqual(preview.seconds, 30)
        self.assertTrue(self.repo.delete_history(preview))
        self.assertEqual(self.repo.report("day", DAY).runs, ())
        repo = self.repo
        lib = SoundLibrary(repo, ASSETS, self.data.data_dir / "sounds")
        backup_service.restore_backup(repo, lib, backup_service.build_backup(repo))
        report = repo.report("day", date(2028, 3, 1))
        self.assertEqual((report.focus_seconds, report.subtasks_done), (20, 1))
        self.assertEqual(report.logs[0].duration_seconds, 20)
        self.assertIsNone(report.on_time_percent)
        self.assertTrue(repo.delete_history(repo.preview_history_deletion(date.min, date.max)))
        self.assertEqual(repo.export_rows()["target_runs"], [])
        self.assertEqual(len(repo.list_targets()), 1)

    def test_old_records_and_later_activity_are_kept_separate(self):
        self.advance(15)
        self.scheduler.quit_session()
        now = self.clock.now()
        for when in (now, datetime(2028, 3, 2, 12)):
            self.repo.add_focus_log(
                source_type="target_batch",
                title="Read",
                tag_label="Study",
                started_at=when,
                ended_at=when,
                duration_seconds=42,
                subtask_completed=True,
            )
        self.assertEqual(self.repo.focus_on(DAY), 57)
        selected = self.repo.preview_history_deletion(DAY, DAY)
        self.assertEqual((selected.seconds, selected.subtasks), (57, 1))
        self.assertTrue(self.repo.delete_history(selected))
        self.assertEqual(self.repo.focus_on(DAY), 0)
        self.assertEqual(self.repo.focus_on(date(2028, 3, 2)), 42)
        self.assertEqual(self.repo.report("month", date(2028, 3, 2)).task_completed, 1)
        self.assertEqual(self.repo.export_rows()["target_runs"], [])

    def test_stale_confirmation_and_failure_do_not_erase_history(self):
        self.advance(15)
        self.scheduler.quit_session()
        preview = self.repo.preview_history_deletion(DAY, DAY)
        now = self.clock.now()
        self.repo.add_focus_log(
            source_type="timer",
            title="Tea",
            tag_label="Timer",
            started_at=now,
            ended_at=now,
            duration_seconds=1,
            subtask_completed=False,
        )
        self.assertFalse(self.repo.delete_history(preview))
        preview = self.repo.preview_history_deletion(DAY, DAY)
        before = self.repo.export_rows()
        self.repo.conn.execute(
            "CREATE TRIGGER fail BEFORE DELETE ON run_hours BEGIN SELECT RAISE(ABORT,'failed'); END"
        )
        with self.assertRaises(sqlite3.Error):
            self.repo.delete_history(preview)
        self.assertEqual(before, self.repo.export_rows())
