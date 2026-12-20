"""One dump per configuration: concurrent starts must not double the work.

A double click on "Create Backup Now", two open tabs, or the scheduled action
racing a manual run used to create two ``backup.job`` rows and run two full
pg_dumps of the same database at the same time. ``create_backup`` now
serializes starts per configuration with a transaction advisory lock and
returns the job already in progress instead of starting another one.
"""

import datetime
from unittest.mock import patch

from odoo import fields
from odoo.tests.common import TransactionCase, tagged


@tagged("backup_versatile", "standard")
class TestBackupStartGuard(TransactionCase):
    """Coverage for the per-configuration backup start guard (issue #139)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Provider = cls.env["backup.provider.local"]
        cls.Config = cls.env["backup.config"]
        cls.Job = cls.env["backup.job"]

    def _config(self, **vals):
        provider = self.Provider.create(
            {
                "name": "Start guard provider",
                "active": True,
                "backup_directory": "/tmp/bv_start_guard",
                "create_subdirectories": False,
                "check_disk_space": False,
            }
        )
        values = {
            "name": "Start guard config",
            "database_name": "start_guard_db",
            "backup_format": "zip",
            "active": True,
            "local_provider_ids": [(6, 0, provider.ids)],
            "notify_success": False,
            "notify_failure": False,
        }
        values.update(vals)
        return self.Config.create(values)

    def _running_job(self, config, **vals):
        values = {
            "config_id": config.id,
            "database_name": config.database_name,
            "backup_format": "zip",
            "status": "running",
        }
        values.update(vals)
        return self.Job.create(values)

    def _advisory_lock_count(self):
        self.env.cr.execute(
            "SELECT count(*) FROM pg_locks "
            "WHERE locktype = 'advisory' AND pid = pg_backend_pid() AND granted"
        )
        return self.env.cr.fetchone()[0]

    def test_manual_start_returns_warning_and_no_second_dump(self):
        config = self._config()
        running = self._running_job(config)

        with patch.object(type(self.Job), "_process_backup") as process:
            result = config.create_backup()

        process.assert_not_called()
        self.assertEqual(result["tag"], "display_notification")
        self.assertEqual(result["params"]["type"], "warning")
        self.assertIn(f"#{running.id}", result["params"]["message"])
        self.assertEqual(self.Job.search_count([("config_id", "=", config.id)]), 1)

    def test_programmatic_start_returns_the_running_job(self):
        config = self._config()
        running = self._running_job(config)

        with patch.object(type(self.Job), "_process_backup") as process:
            job = config.with_context(manual_execution=False).create_backup()

        process.assert_not_called()
        self.assertEqual(job.id, running.id)
        self.assertEqual(job.status, "running")
        self.assertEqual(self.Job.search_count([("config_id", "=", config.id)]), 1)

    def test_start_takes_the_config_advisory_lock(self):
        config = self._config()
        self._running_job(config)

        with patch.object(type(self.Job), "_process_backup"):
            config.create_backup()

        # The lock is transaction-scoped, so the test transaction still holds
        # it; a start path that skipped the lock would leave this at zero.
        self.assertGreaterEqual(self._advisory_lock_count(), 1)

    def test_stale_running_job_is_expired_before_blocking_a_new_start(self):
        config = self._config()
        stale = self._running_job(
            config,
            start_time=fields.Datetime.now() - datetime.timedelta(hours=7),
        )

        def fake_process(job):
            return {"success": True, "backup_job": job, "message": "ok"}

        with patch.object(type(self.Job), "_process_backup", fake_process):
            job = config.with_context(manual_execution=False).create_backup()

        stale.invalidate_recordset()
        self.assertNotEqual(job, stale)
        self.assertEqual(stale.status, "error")
        self.assertIn("interrupted", stale.error_message or "")
        self.assertEqual(self.Job.search_count([("config_id", "=", config.id)]), 2)

    def test_finished_job_does_not_block_the_next_start(self):
        config = self._config()
        done = self._running_job(config, status="success")

        calls = []

        def fake_process(job):
            calls.append(job)
            return {"success": True, "backup_job": job, "message": "ok"}

        with patch.object(type(self.Job), "_process_backup", fake_process):
            job = config.with_context(manual_execution=False).create_backup()

        self.assertEqual(len(calls), 1)
        self.assertNotEqual(job, done)
        self.assertEqual(self.Job.search_count([("config_id", "=", config.id)]), 2)

    def test_scheduler_skips_config_with_a_running_job(self):
        config = self._config()
        running = self._running_job(config)

        with (
            patch.object(type(self.Config), "search", return_value=config),
            patch.object(type(self.Config), "cleanup_old_backups") as cleanup,
            patch.object(type(self.Job), "_process_backup") as process,
        ):
            self.Config.run_scheduled_backups()

        process.assert_not_called()
        cleanup.assert_not_called()
        self.assertEqual(self.Job.search_count([("config_id", "=", config.id)]), 1)
        self.assertEqual(running.status, "running")
