"""Synthetic master keys and isolated database only. Never uses an installation key."""

import base64
import json
import os
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import psycopg
import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from pydantic import SecretStr
from test_model_configuration_postgres import model_database as model_database
from tools.isolated_test_database import OwnedTestDatabase, owned_mode

from agent_platform_api.model_credentials.configuration import (
    ModelConfigurationService,
    SaveConfiguration,
)
from agent_platform_api.model_credentials.domain import CredentialError, RevokeCredential
from agent_platform_api.model_credentials.encrypted_store import EncryptedCredentialStore
from agent_platform_api.model_credentials.key_file import MasterKeyFile
from agent_platform_api.model_credentials.ports import CredentialStore
from agent_platform_api.model_credentials.repository import PostgresCredentialRepository
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.model_credentials.store import MemoryCredentialStore


def synthetic_key_file(tmp_path: Path) -> Path:
    directory = (tmp_path / "synthetic-master-only").resolve()
    directory.mkdir(mode=0o700)
    path = directory / "synthetic-key.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": "model-master-key/1",
                "key_id": str(uuid4()),
                "key": base64.b64encode(AESGCM.generate_key(bit_length=256)).decode(),
            }
        )
    )
    path.chmod(0o600)
    return path


@pytest.mark.parametrize(
    "fault", ["missing", "permissions", "parent", "symlink", "malformed", "duplicate", "short"]
)
def test_master_file_fails_closed_without_creating_or_repairing(tmp_path, fault):
    path = synthetic_key_file(tmp_path)
    if fault == "missing":
        path = path.with_name("absent")
    elif fault == "permissions":
        path.chmod(0o644)
    elif fault == "parent":
        path.parent.chmod(0o755)
    elif fault == "symlink":
        link = path.with_name("link")
        link.symlink_to(path)
        path = link
    elif fault == "malformed":
        path.write_text("synthetic invalid key file")
    elif fault == "duplicate":
        path.write_text(
            '{"schema_version":"model-master-key/1","key_id":"x","key_id":"y","key":"z"}'
        )
    else:
        value = json.loads(path.read_text())
        value["key"] = "eA=="
        path.write_text(json.dumps(value))
    with pytest.raises(CredentialError, match="credential_store_configuration") as error:
        MasterKeyFile(path).read()
    assert "synthetic invalid" not in str(error.value)
    if fault == "missing":
        assert not path.exists()


@pytest.mark.parametrize("condition", ["configured", "missing_schema", "invalid_key"])
def test_explicit_startup_never_falls_back_to_memory(monkeypatch, condition):
    from agent_platform_api import local_credential_server as launcher
    from agent_platform_api import main
    from agent_platform_api.model_credentials import encrypted_store
    from agent_platform_api.persistence import connection

    original, encrypted = object(), object()
    application = SimpleNamespace(state=SimpleNamespace(
        model_credentials=SimpleNamespace(store=original)
    ))
    monkeypatch.setattr(launcher, "verify_server_tls", lambda *args: 19444)
    factory_calls = []

    def factory(**kwargs):
        factory_calls.append(kwargs)
        return application

    monkeypatch.setattr(main, "create_production_app", factory)
    monkeypatch.setenv("PLATFORM_DATABASE_URL", "synthetic-no-database-connection")

    def construct(*_args):
        if condition == "invalid_key":
            raise CredentialError("credential_store_configuration")
        return encrypted

    @contextmanager
    def schema(_dsn):
        yield SimpleNamespace(execute=lambda *_args: SimpleNamespace(
            fetchone=lambda: (None if condition == "missing_schema" else "synthetic_table",)
        ))

    monkeypatch.setattr(encrypted_store, "EncryptedCredentialStore", construct)
    monkeypatch.setattr(connection, "platform_connection", schema)
    if condition == "configured":
        server = launcher.configured_server(
            "https://localhost:19444", "synthetic-cert", "synthetic-tls-key",
            credential_master_key_file=Path("/synthetic-not-read/master.json"),
            model_credential_reveal_enabled=True,
        )
        assert not server.started and server.config.app is application
        assert application.state.model_credentials.store is encrypted
        assert factory_calls[0]["model_credential_reveal_enabled"] is True
    else:
        with pytest.raises((CredentialError, ValueError)):
            launcher.configured_server(
                "https://localhost:19444", "synthetic-cert", "synthetic-tls-key",
                credential_master_key_file=Path("/synthetic-not-read/master.json"),
                model_credential_reveal_enabled=True,
            )
        assert application.state.model_credentials.store is original


def verify_restart_restore_and_failure(
    credentials, metadata, row, actor, dsn, tmp_path, key_file,
    owned_database: OwnedTestDatabase | None = None,
):
    state = credentials.state(row.id, actor, uuid4())
    assert state.storage == "encrypted_postgres" and state.expires_at is None
    assert "synthetic-key-only" not in state.model_dump_json()
    binding = credentials.repository.credential(row.id)
    later = EncryptedCredentialStore(
        dsn, key_file, clock=lambda: binding.created_at + timedelta(days=2)
    )
    later.activate(binding)
    expiry_store: CredentialStore = later
    assert later.available(binding) and expiry_store.expiry(later.clock()) is None
    # Ciphertext, nonce and authenticated metadata all reject modification before use.
    import agent_platform_api.model_credentials.encrypted_store as encrypted_module

    with psycopg.connect(dsn) as connection:
        material = connection.execute(
            "SELECT key_id,nonce,ciphertext,metadata "
            "FROM platform_model_credentials.encrypted_material WHERE generation=%s",
            (binding.generation,),
        ).fetchone()
    assert material is not None
    for position in (1, 2, 3):
        changed = list(material)
        if position == 3:
            changed[position] = changed[position] | {"owner_id": str(uuid4())}
        else:
            changed[position] = bytes([changed[position][0] ^ 1]) + bytes(changed[position][1:])

        class AlteredRead:
            def __init__(self, value):
                self.value = value

            def execute(self, *_args):
                return self

            def fetchone(self):
                return self.value

        @contextmanager
        def altered_connection(_dsn, value=tuple(changed)):
            yield AlteredRead(value)

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(encrypted_module, "platform_connection", altered_connection)
            assert not later.available(binding)
            with pytest.raises(CredentialError):
                later.resolve(binding)
    assert not later.available(replace(binding, owner_id=uuid4()))
    # Once persistent history exists, rollback is explicitly non-destructive.
    with psycopg.connect(dsn) as connection:
        with pytest.raises(psycopg.Error):
            connection.execute(
                (Path(__file__).resolve().parents[3] / "migrations/platform/"
                 "0072_encrypted_model_credentials.down.sql").read_text()
            )
        connection.rollback()
    # Separate interpreter has no process-memory entry and receives only a synthetic key-file path.
    child = """import os
from pathlib import Path
from uuid import UUID
from agent_platform_api.model_credentials.encrypted_store import EncryptedCredentialStore
from agent_platform_api.model_credentials.ports import CredentialStore
from agent_platform_api.model_credentials.repository import PostgresCredentialRepository
dsn=os.environ['MODEL_FORM_TEST_DSN']; repo=PostgresCredentialRepository(dsn)
binding=repo.credential(UUID(os.environ['SYNTHETIC_MODEL_ID']))
assert repo.committed_binding(binding.generation)==binding
store=EncryptedCredentialStore(dsn,Path(os.environ['SYNTHETIC_MASTER_PATH']))
store.activate(binding)
assert store.available(binding) and binding.expires_at is None
assert store.resolve(binding).get_secret_value()=='synthetic-key-only'
print('separate-process same synthetic Key PASS')
"""
    env = dict(os.environ) | {
        "PYTHONPATH": str(Path(__file__).resolve().parents[1]),
        "MODEL_FORM_TEST_DSN": dsn,
        "SYNTHETIC_MODEL_ID": str(row.id),
        "SYNTHETIC_MASTER_PATH": str(key_file),
    }
    result = subprocess.run([sys.executable, "-c", child], env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "synthetic-key-only" not in result.stdout + result.stderr
    credentials.store = EncryptedCredentialStore(dsn, key_file)
    assert credentials.state(row.id, actor, uuid4()).status == "available"
    assert (
        credentials.resolve_for_use(
            row.id, row.revision, binding.generation, actor, uuid4()
        ).get_secret_value()
        == "synthetic-key-only"
    )
    # Missing/wrong/tampered material is unavailable; restoring exact material recovers it.
    escrow = key_file.with_name("synthetic-separated-escrow")
    key_file.rename(escrow)
    assert credentials.state(row.id, actor, uuid4()).status == "unavailable"
    original = json.loads(escrow.read_text())
    wrong = original | {"key": base64.b64encode(AESGCM.generate_key(bit_length=256)).decode()}
    key_file.write_text(json.dumps(wrong))
    key_file.chmod(0o600)
    assert credentials.state(row.id, actor, uuid4()).status == "unavailable"
    key_file.write_text(escrow.read_text())
    assert credentials.state(row.id, actor, uuid4()).status == "available"
    with psycopg.connect(dsn) as c:
        ciphertext_row = c.execute(
            "SELECT ciphertext FROM platform_model_credentials.encrypted_material "
            "WHERE generation=%s",
            (binding.generation,),
        ).fetchone()
        assert ciphertext_row is not None
        assert b"synthetic-key-only" not in bytes(ciphertext_row[0])
    # Encryption failure rolls back metadata and leaves the previous material untouched.
    import agent_platform_api.model_credentials.encrypted_store as module

    class BrokenEncryption:
        def __init__(self, key):
            self.delegate = AESGCM(key)

        def decrypt(self, *args):
            return self.delegate.decrypt(*args)

        def encrypt(self, *args):
            raise RuntimeError("synthetic-key-only must stay private")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(module, "AESGCM", BrokenEncryption)
        with pytest.raises(CredentialError) as error:
            ModelConfigurationService(metadata, credentials).save(
                row.id,
                SaveConfiguration(
                    configuration=row.configuration,
                    expected_revision=row.revision,
                    secret=SecretStr("synthetic-failed-replacement"),
                ),
                actor,
                uuid4(),
            )
        assert "synthetic-key-only" not in str(error.value)
    assert metadata.get("registry", row.id, actor, uuid4()).revision == row.revision
    assert (
        credentials.resolve_for_use(
            row.id, row.revision, binding.generation, actor, uuid4()
        ).get_secret_value()
        == "synthetic-key-only"
    )
    # Restore ciphertext/metadata into a new owned DB. The master is never included in the dump.
    target = conninfo_to_dict(dsn)
    source = target["dbname"]
    assert isinstance(source, str) and source.startswith("model_form_v2_test_")
    restore = "model_persistent_restore_" + uuid4().hex[:12]
    admin = make_conninfo(dsn, dbname="postgres")
    with psycopg.connect(admin, autocommit=True) as c:
        c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(restore)))
    if owned_database is not None:
        owned_database.validate(dsn)
        prefix = owned_database.docker_exec(interactive=True)
        database_user = target["user"]
    else:
        docker = "/Applications/Docker.app/Contents/Resources/bin/docker"
        prefix = [docker, "exec", "-i", "local_acceptance_manual-platform-db-1"]
        database_user = "local_platform"
    assert isinstance(database_user, str)
    dump = subprocess.run(
        prefix
        + [
            "pg_dump",
            "-U",
            database_user,
            "-d",
            source,
            "--format=custom",
            "--no-owner",
            "--no-acl",
        ],
        capture_output=True,
        check=True,
    ).stdout
    backup = tmp_path / "synthetic-encrypted-backup.dump"
    backup.write_bytes(dump)
    backup.chmod(0o600)
    assert b"synthetic-key-only" not in dump and original["key"].encode() not in dump
    if owned_database is not None:
        prefix = owned_database.docker_exec(interactive=True)
    subprocess.run(
        prefix
        + [
            "pg_restore",
            "-U",
            database_user,
            "-d",
            restore,
            "--exit-on-error",
            "--single-transaction",
            "--no-owner",
            "--no-acl",
        ],
        input=dump,
        capture_output=True,
        check=True,
    )
    restored_dsn = make_conninfo(dsn, dbname=restore)
    restored = EncryptedCredentialStore(restored_dsn, key_file)
    recovered = PostgresCredentialRepository(restored_dsn).committed_binding(binding.generation)
    assert recovered is not None
    restored.activate(recovered)
    assert restored.resolve(recovered).get_secret_value() == "synthetic-key-only"
    (tmp_path / "restore-target.json").write_text(
        json.dumps({"database": restore, "retained": True})
    )


def verify_replace_revoke_and_legacy(credentials, metadata, forms, runtime, row, actor, dsn):
    old = credentials.repository.credential(row.id)
    command = SaveConfiguration(
        configuration=row.configuration,
        expected_revision=row.revision,
        secret=SecretStr("synthetic-replacement"),
    )
    row = forms.save(row.id, command, actor, uuid4())
    credentials.store = EncryptedCredentialStore(dsn, credentials.store.key_file.path)
    assert forms.save(row.id, command, actor, uuid4()) == row
    with pytest.raises(CredentialError):
        forms.save(
            row.id, command.model_copy(update={"secret": SecretStr("synthetic-changed")}),
            actor, uuid4(),
        )
    current = credentials.repository.credential(row.id)
    assert current.generation != old.generation and not credentials.store.available(old)
    assert not runtime.qualification(row.id, actor, uuid4()).runtime_eligible
    assert (
        credentials.resolve_for_use(
            row.id, row.revision, current.generation, actor, uuid4()
        ).get_secret_value()
        == "synthetic-replacement"
    )
    revoked = credentials.revoke(
        row.id,
        RevokeCredential(
            expected_revision=row.revision,
            generation=current.generation,
            reason="Synthetic removal",
            idempotency_key=uuid4(),
        ),
        actor,
        uuid4(),
    )
    assert revoked.status == "revoked" and not credentials.store.available(current)
    with psycopg.connect(dsn) as c:
        assert c.execute(
            "SELECT count(*) FROM platform_model_credentials.encrypted_material "
            "WHERE registry_id=%s",
            (row.id,),
        ).fetchone() == (0,)
    legacy = ModelCredentialService(
        credentials.repository, credentials.authority, MemoryCredentialStore()
    )
    legacy_row = ModelConfigurationService(metadata, legacy).save(
        None,
        SaveConfiguration(
            configuration=row.configuration.model_copy(
                update={"name": "Legacy synthetic", "credential_reference": None}
            ),
            secret=SecretStr("synthetic-legacy-memory"),
        ),
        actor,
        uuid4(),
    )
    assert legacy.state(legacy_row.id, actor, uuid4()).status == "available"
    incompatible = credentials.state(legacy_row.id, actor, uuid4())
    assert incompatible.storage == "process_memory" and incompatible.status == "unavailable"
    return metadata.get("registry", row.id, actor, uuid4())


@pytest.mark.skipif(
    not os.environ.get("MODEL_FORM_TEST_DSN") and not owned_mode(),
    reason="fresh isolated database required",
)
def test_encrypted_form_restart_replace_revoke_backup_restore_and_current_gates(
    tmp_path, capsys, model_database: OwnedTestDatabase | None,
):
    import test_model_configuration_postgres as base

    base.test_form_optional_key_retention_exact_test_qualification_and_existing_llm_chain(
        tmp_path, model_database, encrypted=True
    )
    captured = capsys.readouterr()
    assert "synthetic-key-only" not in captured.out + captured.err
