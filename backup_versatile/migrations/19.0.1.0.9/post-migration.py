import logging

from odoo.addons.backup_versatile.models.backup_secret import (
    encrypt_legacy_column,
    get_master_key,
)

_logger = logging.getLogger(__name__)

# (model name used in the AAD, table, columns to encrypt)
LEGACY_COLUMNS = (
    (
        'backup.provider.sftp',
        'backup_provider_sftp',
        ('password', 'private_key', 'private_key_passphrase'),
    ),
    ('backup.provider.cloud', 'backup_provider_cloud', ('secret_access_key',)),
    ('backup.config', 'backup_config', ('encrypt_key',)),
)


def migrate(cr, version):
    """Encrypt the credentials that older versions stored as plain text.

    The ``*_enc`` columns already exist here (post-migration runs after the
    schema update), so the plain-text column is copied over and then dropped:
    leaving it in place would keep the secret readable in the database and in
    every dump taken from it.
    """
    key = get_master_key()
    if key is None:
        _logger.warning(
            'backup_versatile: no master key (set ODOO_BACKUP_SECRET_KEY, or '
            'keep admin_passwd configured), so provider credentials stay in '
            'plain text until they are saved again from the UI'
        )
        return
    converted = 0
    for model_name, table, columns in LEGACY_COLUMNS:
        for column in columns:
            converted += encrypt_legacy_column(cr, model_name, column, table, key)
    _logger.info(
        'backup_versatile: encrypted %s stored credential value(s)', converted,
    )
