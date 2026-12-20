"""Two-connection coverage for the backup start guard (issue #139).

The TransactionCase tests simulate a winner by editing rows in the same
transaction. These tests open a second PostgreSQL connection so the config
advisory lock is genuinely contended and a live worker's run lock is held by
a separate session, the way two Odoo workers race in production.
"""

import datetime
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from odoo import api, fields
from odoo.modules.registry import Registry
from odoo.orm.environments import Transaction
from odoo.tests.common import BaseCase, get_db_name, tagged


@tagged("backup_versatile", "standard", "post_install", "-at_install")
class TestBackupStartConcurrency(BaseCase):
    """Real concurrent sessions against the start guard and liveness lock."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.registry = Registry(get_db_name())
        cls.addClassCleanup(cls._cleanup_class)
        with cls.registry.cursor() as cr:
            env = cls._env(cr)
            provider = env["backup.provider.local"].create(
                {
                    "name": "Start guard concurrency provider",
                    "active": True,
                    "backup_directory": "/tmp/bv_start_guard_concurrency",
                    "create_subdirectories": False,
                    "check_disk_space": False,
                }
            )
            config = env["backup.config"].create(
                {
                    "name": "Start guard concurrency config",
                    "database_name": get_db_name(),
                    "backup_format": "zip",
                    "active": True,
                    "local_provider_ids": [(6, 0, provider.ids)],
                    "notify_success": False,
                    "notify_failure": False,
                }
            )
            cls.provider_id = provider.id
            cls.config_id = config.id

    @classmethod
    def _env(cls, cr):
        """Environment on a cursor without going through ``Registry.__new__``.

        ``server.run()`` holds ``Registry._lock`` while the post-install suite
        runs, so a worker thread calling ``api.Environment(cr, ...)`` on a
        fresh cursor blocks on that lock. Binding the transaction to the
        registry we already hold skips the registry lookup.
        """
        if cr.transaction is None:
            cr.transaction = Transaction(cls.registry)
        return api.Environment(cr, api.SUPERUSER_ID, {})

    @classmethod
    def _cleanup_class(cls):
        with cls.registry.cursor() as cr:
            env = cls._env(cr)
            env["backup.job"].search([("config_id", "=", cls.config_id)]).unlink()
            env["backup.config"].browse(cls.config_id).unlink()
            env["backup.provider.local"].browse(cls.provider_id).unlink()

    def _job_count(self):
        with self.registry.cursor() as cr:
            env = self._env(cr)
            return env["backup.job"].search_count([("config_id", "=", self.config_id)])

    def setUp(self):
        super().setUp()
        # The class shares one configuration; each test starts without jobs.
        with self.registry.cursor() as cr:
            env = self._env(cr)
            env["backup.job"].search([("config_id", "=", self.config_id)]).unlink()

    def test_second_start_waits_for_the_winner_then_returns_its_job(self):
        winner_locked = threading.Event()
        release_winner = threading.Event()
        winner = {}

        def run_winner():
            # The winner does what create_backup does up to the commit inside
            # _process_backup: take the config lock, publish a running job,
            # then commit (which releases the lock and reveals the row).
            with self.registry.cursor() as cr:
                env = self._env(cr)
                config = env["backup.config"].browse(self.config_id)
                config._lock_backup_start()
                job = env["backup.job"].create(
                    {
                        "config_id": self.config_id,
                        "database_name": get_db_name(),
                        "backup_format": "zip",
                        "status": "running",
                        "start_time": fields.Datetime.now(),
                    }
                )
                winner["job_id"] = job.id
                winner_locked.set()
                if not release_winner.wait(timeout=10):
                    raise AssertionError("winner was never released")
                cr.commit()

        def run_loser():
            with self.registry.cursor() as cr:
                env = self._env(cr)
                return env["backup.config"].browse(self.config_id).create_backup()

        with ThreadPoolExecutor(max_workers=2) as pool:
            winner_future = pool.submit(run_winner)
            self.assertTrue(winner_locked.wait(timeout=10))
            loser_future = pool.submit(run_loser)
            try:
                time.sleep(1.0)
                # While the winner's transaction is open the second start must
                # block on the config lock instead of starting its own dump.
                self.assertFalse(
                    loser_future.done(),
                    "create_backup did not wait for the winner's transaction",
                )
                release_winner.set()
                loser_result = loser_future.result(timeout=15)
            finally:
                release_winner.set()
            winner_future.result(timeout=15)

        self.assertEqual(loser_result["params"]["type"], "warning")
        self.assertIn(f"#{winner['job_id']}", loser_result["params"]["message"])
        # The loser handed the running job back: only one job exists.
        self.assertEqual(self._job_count(), 1)

    def test_live_worker_run_lock_protects_a_slow_job_from_the_sweep(self):
        with self.registry.cursor() as cr:
            env = self._env(cr)
            job = env["backup.job"].create(
                {
                    "config_id": self.config_id,
                    "database_name": get_db_name(),
                    "backup_format": "zip",
                    "status": "running",
                    "start_time": fields.Datetime.now() - datetime.timedelta(hours=7),
                }
            )
            job_id = job.id

        holder = self.registry.cursor()
        released = False
        try:
            holder_env = self._env(holder)
            holder_job = holder_env["backup.job"].browse(job_id)
            holder_job._acquire_run_lock()
            holder.commit()

            # Another session's sweep must leave the live 7-hour-old run alone.
            with self.registry.cursor() as cr:
                env = self._env(cr)
                self.assertEqual(env["backup.job"]._cleanup_stuck_jobs(), 0)
                cr.commit()
            with self.registry.cursor() as cr:
                env = self._env(cr)
                self.assertEqual(env["backup.job"].browse(job_id).status, "running")

            holder_job._release_run_lock()
            released = True
            holder.commit()
            holder.close()
            # With the lock gone the worker is dead: the age cutoff reclaims
            # the row so a new start can proceed.
            with self.registry.cursor() as cr:
                env = self._env(cr)
                self.assertEqual(env["backup.job"]._cleanup_stuck_jobs(), 1)
                cr.commit()
            with self.registry.cursor() as cr:
                env = self._env(cr)
                stuck = env["backup.job"].browse(job_id)
                self.assertEqual(stuck.status, "error")
                self.assertIn("interrupted", stuck.error_message or "")
        finally:
            if not released:
                # Never leave a session lock on a pooled connection.
                self._env(holder)["backup.job"].browse(job_id)._release_run_lock()
                holder.close()
