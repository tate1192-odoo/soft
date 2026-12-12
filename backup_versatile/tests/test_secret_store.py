"""The provider credentials must not be readable in the database.

These tests pin the storage contract: the public fields decrypt in memory,
the ``*_enc`` columns hold AES-GCM ciphertext, a ciphertext is bound to the
field it was written for, and the legacy migration converts and drops the
plain-text column.
"""

import base64
import os
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged

from odoo.addons.backup_versatile.models import backup_secret

SFTP_PASSWORD = 'p@ssw0rd-with spaces'


@tagged('backup_versatile', 'standard')
class TestSecretStore(TransactionCase):
    """Encryption at rest for provider credentials and the archive key."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Sftp = cls.env['backup.provider.sftp']
        cls.Cloud = cls.env['backup.provider.cloud']
        cls.Config = cls.env['backup.config']

    def setUp(self):
        super().setUp()
        backup_secret.reset_cache()
        self.addCleanup(backup_secret.reset_cache)

    def _sftp(self, **vals):
        vals.setdefault('name', 'secret store sftp')
        vals.setdefault('hostname', 'sftp.example.com')
        vals.setdefault('username', 'backup')
        return self.Sftp.create(vals)

    def _cloud(self, **vals):
        vals.setdefault('name', 'secret store cloud')
        vals.setdefault('bucket', 'backup-bucket')
        return self.Cloud.create(vals)

    # ------------------------------------------------------------- round trips
    def test_sftp_password_roundtrip_and_ciphertext_at_rest(self):
        provider = self._sftp(password=SFTP_PASSWORD)
        self.assertEqual(provider.password, SFTP_PASSWORD)

        self.env.flush_all()
        self.env.cr.execute(
            'SELECT password_enc FROM backup_provider_sftp WHERE id = %s',
            (provider.id,),
        )
        stored = self.env.cr.fetchone()[0]
        self.assertTrue(stored.startswith(backup_secret.TOKEN_PREFIX), stored)
        self.assertNotIn(SFTP_PASSWORD, stored)
        self.assertEqual(stored, provider.password_enc)

    def test_ssh_key_and_passphrase_are_encrypted(self):
        key = (
            '-----BEGIN OPENSSH PRIVATE KEY-----\n'
            'abc\n'
            '-----END OPENSSH PRIVATE KEY-----'
        )
        provider = self._sftp(
            auth_type='key',
            private_key=key,
            private_key_passphrase='unlock-me',
        )
        self.assertEqual(provider.private_key, key)
        self.assertEqual(provider.private_key_passphrase, 'unlock-me')
        self.assertNotIn(key.splitlines()[1], provider.private_key_enc or '')
        self.assertTrue(
            provider.private_key_enc.startswith(backup_secret.TOKEN_PREFIX)
        )

    def test_cloud_secret_and_archive_key_are_encrypted(self):
        cloud = self._cloud(secret_access_key='aws-secret')
        self.assertEqual(cloud.secret_access_key, 'aws-secret')

        raw_key = base64.b64encode(os.urandom(32)).decode()
        config = self.Config.create({
            'name': 'secret store config',
            'database_name': 'test_db',
            'backup_format': 'zip',
            'active': False,
            'encrypt_key': raw_key,
        })
        self.assertEqual(config.encrypt_key, raw_key)
        self.assertTrue(
            config.encrypt_key_enc.startswith(backup_secret.TOKEN_PREFIX)
        )

    def test_write_and_clear_a_secret(self):
        provider = self._sftp(name='clear me')
        provider.password = 'first'
        self.assertEqual(provider.password, 'first')
        provider.password = 'second'
        self.assertEqual(provider.password, 'second')
        provider.password = False
        self.assertFalse(provider.password)
        self.assertFalse(provider.password_enc)

    # --------------------------------------------------------------- integrity
    def test_ciphertext_copied_to_another_field_is_rejected(self):
        provider = self._sftp(password='only-for-password')
        # Simulate a value moved by hand between two secret columns: the AAD
        # binds the ciphertext to (model, field), so it must not decrypt.
        provider.private_key_enc = provider.password_enc
        self.assertFalse(provider.private_key)
        self.assertEqual(provider.password, 'only-for-password')

    def test_other_master_key_cannot_read_the_secret(self):
        provider = self._sftp(name='rotated key', password='shh')
        other_key = base64.b64encode(os.urandom(32)).decode()
        with patch.dict(os.environ, {backup_secret.ENV_VAR: other_key}):
            backup_secret.reset_cache()
            provider.invalidate_recordset(['password'])
            self.assertFalse(provider.password)
        backup_secret.reset_cache()
        provider.invalidate_recordset(['password'])
        self.assertEqual(provider.password, 'shh')

    def test_missing_master_key_refuses_to_store_a_secret(self):
        with patch.object(backup_secret, 'get_master_key', return_value=None):
            with self.assertRaises(UserError):
                self._sftp(name='no key', password='x')

    # --------------------------------------------------------------- migration
    def test_legacy_column_is_encrypted_and_dropped(self):
        cr = self.env.cr
        cr.execute(
            'CREATE TABLE bv_legacy_probe '
            '(id serial primary key, password varchar, password_enc text)'
        )
        cr.execute(
            "INSERT INTO bv_legacy_probe (password) VALUES ('legacy-plain')"
        )
        converted = backup_secret.encrypt_legacy_column(
            cr, 'backup.provider.sftp', 'password', 'bv_legacy_probe',
            backup_secret.get_master_key(),
        )
        self.assertEqual(converted, 1)
        cr.execute('SELECT password_enc FROM bv_legacy_probe')
        token = cr.fetchone()[0]
        self.assertTrue(token.startswith(backup_secret.TOKEN_PREFIX))
        self.assertEqual(
            backup_secret.decrypt_value(
                token, backup_secret.aad('backup.provider.sftp', 'password'),
            ),
            'legacy-plain',
        )
        self.assertFalse(
            backup_secret.column_exists(cr, 'bv_legacy_probe', 'password')
        )

    def test_legacy_migration_is_idempotent(self):
        cr = self.env.cr
        cr.execute(
            'CREATE TABLE bv_legacy_twice '
            '(id serial primary key, password varchar, password_enc text)'
        )
        cr.execute("INSERT INTO bv_legacy_twice (password) VALUES ('once')")
        key = backup_secret.get_master_key()
        self.assertEqual(
            backup_secret.encrypt_legacy_column(
                cr, 'backup.provider.sftp', 'password', 'bv_legacy_twice', key,
            ),
            1,
        )
        # Column is gone: a second run has nothing to do.
        self.assertEqual(
            backup_secret.encrypt_legacy_column(
                cr, 'backup.provider.sftp', 'password', 'bv_legacy_twice', key,
            ),
            0,
        )
