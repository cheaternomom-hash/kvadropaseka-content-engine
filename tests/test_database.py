import sqlite3

import pytest

from app.database import Database
from app.statuses import InvalidStatusTransition


def test_initialize_and_create_draft(tmp_path):
    db = Database(tmp_path / "test.sqlite3")
    db.initialize()
    package_id = db.create_package("Новогодний контент", campaign="Новый год")
    draft_id = db.create_draft(package_id, "Подарочные сертификаты", "Текст черновика", created_by="owner")
    draft = db.get_draft(draft_id)
    assert draft is not None
    assert draft["status"] == "draft"
    assert db.get_versions(draft_id)[0]["body"] == "Текст черновика"


def test_text_versions_are_preserved(tmp_path):
    db = Database(tmp_path / "test.sqlite3")
    db.initialize()
    package_id = db.create_package("Посты")
    draft_id = db.create_draft(package_id, "Пост", "Версия 1")
    assert db.add_text_version(draft_id, "Версия 2", created_by="editor") == 2
    assert [v["body"] for v in db.get_versions(draft_id)] == ["Версия 1", "Версия 2"]
    assert db.get_draft(draft_id)["current_version"] == 2


def test_foreign_keys_are_enabled(tmp_path):
    db = Database(tmp_path / "test.sqlite3")
    db.initialize()
    with pytest.raises(sqlite3.IntegrityError):
        db.create_draft(99999, "Без пакета", "Текст")


def test_database_rejects_invalid_status_transition(tmp_path):
    db = Database(tmp_path / "test.sqlite3")
    db.initialize()
    package_id = db.create_package("Посты")
    draft_id = db.create_draft(package_id, "Пост", "Черновик")

    with pytest.raises(InvalidStatusTransition):
        db.record_transition(draft_id, "draft", "approved", actor="owner")

    assert db.get_draft(draft_id)["status"] == "draft"


def test_database_records_valid_status_transition(tmp_path):
    db = Database(tmp_path / "test.sqlite3")
    db.initialize()
    package_id = db.create_package("Посты")
    draft_id = db.create_draft(package_id, "Пост", "Черновик")

    db.record_transition(draft_id, "draft", "in_review", actor="owner")

    assert db.get_draft(draft_id)["status"] == "in_review"


def test_database_rejects_stale_from_status(tmp_path):
    db = Database(tmp_path / "test.sqlite3")
    db.initialize()
    package_id = db.create_package("Посты")
    draft_id = db.create_draft(package_id, "Пост", "Черновик")

    with pytest.raises(ValueError, match="has status"):
        db.record_transition(draft_id, "approved", "published", actor="owner")
