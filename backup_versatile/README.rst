=================
 Backup Versatile
=================

Database backups for Odoo 19, scheduled and monitored: a configuration decides
*what* to dump, *where* to send it and *how long* to keep it, and every run
leaves a job record behind. No Enterprise, no external service required for the
basic path.

Configuration
=============

``backup.config`` holds one backup schedule. A configuration names the database,
the format, one or more storage providers, the retention policy, the
notification addresses and whether the archive is encrypted.

Formats
-------

``zip``
    A ZIP archive of the ``pg_dump`` output together with the filestore, so the
    archive is a full restorable copy of the instance.
``dump``
    A PostgreSQL custom-format ``pg_dump`` file: compact, SQL/data only, no
    attachments. Restore it with ``pg_restore``.

Filenames
---------

The stored file is named from the configuration's ``backup_name_template``,
by default ``{database}_{timestamp}.{format}``. Available variables:
``{database}``, ``{timestamp}`` (UTC, ``YYYY-MM-DD_HH-MM-SS``), ``{format}``,
``{config}``, ``{job}`` and ``{attempt}``. Whatever the template leaves out is
appended automatically — ``{timestamp}``, then the job id, then, on a retry,
``_r<N>`` — so two runs of the same configuration can never overwrite each
other's file::

    kervan_v19_2026-11-28_12-13-14_42.zip
    kervan_v19_2026-11-28_12-13-14_42_r2.zip     # retry of job 42

The stamp is UTC like every other timestamp on the record, so a filename can be
matched against the job list without applying the server's UTC offset.

If a generated name is already taken — an artifact recorded for one of the
configured providers, or a file the local directory already holds from a run
that died before recording one — ``_2``, ``_3``… is appended, so the suffix
never has to absorb the attempt counter's meaning.

Retrying is claimed atomically: the job is moved from ``error``/``warning`` to
``running`` and the attempt bumped in one conditional statement, so a second
click (or a second worker) is rejected instead of running the same dump twice
under the same name.

Starts are serialized per configuration: a transaction advisory lock makes a
double click, a second tab, the scheduled action racing a manual run or a retry
of an old failed job wait for the first decision to commit, then return (or
refuse with) the running job instead of starting a second ``pg_dump`` of the
same database. A manual click gets a warning notification naming the job; the
daily scheduled action skips the configuration for that cycle (and its retention
waits for the running job to finish).

A running job holds a session advisory lock for as long as its worker is alive.
The interrupted-job sweep (every six hours of age) skips jobs whose run lock is
still held, so a genuinely long backup is not marked failed and duplicated by a
second click; when the worker dies PostgreSQL drops the lock with its
connection and the next sweep closes the row, letting a new start proceed.
The "is a job already running?" check is also made against a fresh connection:
Odoo cursors run at REPEATABLE READ, so a request whose snapshot predates the
winner's commit would otherwise not see the row the lock was protecting. That
read applies the same liveness rule as the sweep: the dead row a request just
closed (still committed as ``running`` until the transaction ends) does not
block the start that closed it. A run lock is released even when the backup's
transaction aborted: the release rolls back and retries, so the lock is not
left on a pooled connection.

Providers
=========

Providers are records, not settings, so one configuration can write the same
backup to several destinations.

``backup.provider.local``
    A directory on the server or on a mounted network share.
``backup.provider.sftp``
    A remote server over SSH/SFTP, driven by `paramiko`_. Password or private
    key authentication, host key verification with trust-on-first-use pinning,
    remote directory creation and an upload size check. Remote paths are
    sanitized before use: traversal, ``.``/``..`` segments, trailing slashes and
    null bytes are rejected (``tests/test_path_safety.py``).
``backup.provider.cloud``
    S3-compatible storage through `rclone`_ (primary engine, detected at
    runtime); an already configured rclone remote can be reused.

.. _paramiko: https://www.paramiko.org/
.. _rclone: https://rclone.org/

Retention
=========

``count``
    Keep the last *N* backups.
``days``
    Keep everything younger than *N* days.
``custom``
    Explicit policy, evaluated by the cleanup cron.

Cleanup runs from its own scheduled action against the configured provider
locations. Use dedicated backup directories or prefixes; do not point a provider
at a directory that contains unrelated files.

Jobs and monitoring
===================

``backup.job`` records one run: start and end time, duration, size, status,
message and the provider it went to. From the job list and the configuration
form the module reports the last run, the last status, the total number of
backups and the success rate; success and failure can each notify a list of
addresses.

With ``verify_backups`` set, the module reopens the produced archive after the run
and checks it, so a truncated backup fails the job instead of silently becoming
the only copy.

Restore
=======

``backup.restore.wizard`` restores one of a provider's archives. It is guarded on
both ends: the SQL it builds is checked so a ``DROP DATABASE`` cannot run without
its matching ``CREATE`` (``tests/test_restore_guard.py``), the archive name is
sanitized the same way the SFTP paths are, and only the *Administrator* group has
access to the wizard at all.

Security
========

Two groups. *User* reads schedules, providers and jobs (read-only ACL on every
model, no wizard). *Administrator* configures schedules and providers. Restore and
cross-database backup operations additionally require ``base.group_system``
because they use server-wide PostgreSQL privileges.

Credentials (SFTP password, SSH key and passphrase, S3 secret, and the archive
encryption key) are encrypted at rest with AES-256-GCM before they reach the
database, so neither the database nor a dump of it -- nor an archive this module
produced -- carries them in plain text. The master key never lives in the
database:

``ODOO_BACKUP_SECRET_KEY``
    Environment variable of the Odoo service: base64 of 32 random bytes
    (``python -c "import base64,os;print(base64.b64encode(os.urandom(32)).decode())"``).
    **Required in production.** Rotating it means saving every credential
    again; it must travel with the database when the instance moves to another
    server, otherwise the stored secrets become unreadable.
``admin_passwd`` fallback
    Only for a stock installation or a transition. With the variable unset the
    key is derived (scrypt) from ``admin_passwd``, which is itself stored in
    plain text in ``odoo.conf`` -- so the key is only as protected as that
    file. The value is not stable: changing ``admin_passwd`` invalidates every
    stored credential, and so does setting the *same* password again (Odoo
    keeps a salted hash there and re-hashes it when the scheme is upgraded).
    The fields then read empty and a warning is logged; set
    ``ODOO_BACKUP_SECRET_KEY`` and save the credentials again before touching
    ``admin_passwd``. The backup configuration form shows a warning while this
    fallback is the active source.

    An ``ODOO_BACKUP_SECRET_KEY`` that is defined but unusable (not base64, or
    not 32 bytes) is **not** a fallback trigger: the variable states the
    intent, so an invalid value fails loudly (credentials cannot be written,
    the form shows the error state) instead of quietly switching to the
    derived key and putting two different keys in one database.

The form fields are masked and only readable by the *Administrator* group. On
upgrade, the plain-text columns of earlier versions are encrypted and dropped
(``migrations/19.0.1.0.9``). If no master key can be built the upgrade **stops**
with an explicit error: continuing would leave the plain-text columns in place
-- the hole this release closes -- while the new fields read the encrypted
columns and show every credential as empty.

Installation
============

::

    pip install "paramiko>=5.0,<6.0" "cryptography>=50.0,<51.0" "pyOpenSSL>=26.4,<27"
    # optional: rclone for the cloud provider; boto3 for the S3 fallback
    odoo-bin -d <database> -i backup_versatile --stop-after-init

The SFTP and encryption providers declare ``paramiko`` and ``cryptography`` as
external dependencies, so the module refuses to install without them. The backup
scheduler ships active, but no backup runs until a ``backup.config`` record is
active and has at least one active provider.

Tests
=====

``tests/`` holds 261 test methods in twenty-three files: file filtering, encryption,
credential encryption at rest, key management, path safety, provider preflight,
database preflight, the rclone
command line, RPC security, the restore guard, restore safety, atomic uploads,
backup integrity, backup start serialization (including two-connection
concurrency on the start and run locks, stale-row replacement and aborted
transaction lock release), retention policy,
retention/artifact ownership, the paramiko SFTP session, ZIP verification,
notifications, UI configuration and authorization scope. They run without a
network or a remote server: the SFTP session and rclone are stubbed.

The credential migration has its own end-to-end drill, because the unit tests
can only exercise the migration helper against a synthetic table:
``tools/upgrade_drill.py`` installs a **pre-encryption release** into a
throwaway database (19.0.1.0.8 or earlier; newer code already encrypts and the
drill refuses to run), writes credentials as plain text, upgrades the same
database with the working tree and then asserts that the plain-text columns are
gone, that the columns hold ``bvs1:`` tokens and that the ORM returns the same
values. CI runs it on every pull request, pinned to 1.0.8::

    python3 backup_versatile/tools/upgrade_drill.py \
        --odoo-bin /path/odoo-bin --conf /path/odoo.conf \
        --old-dir <checkout of 19.0.1.0.8> --new-dir <this checkout>

License
=======

``LGPL-3``, like the rest of this repository — see the ``license`` key in the
manifest and ``README.md`` at the repository root.
