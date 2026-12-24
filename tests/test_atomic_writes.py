"""The writes that compare first, built from the older methods of a backend."""
import copy
import threading

import pytest

from hivemind_plugin_manager import KeyInUseError
from hivemind_plugin_manager.database import AbstractDB, Client


class OldBackend(AbstractDB):
    """Has only the older methods, as a third-party plugin does."""

    def __init__(self):
        self.rows, self.saves, self.fails = {}, 0, False

    def add_item(self, client):
        if self.fails:
            return False
        self.rows[client.client_id] = client.serialize()
        return True

    def search_by_value(self, key, val):
        return [c for c in self if getattr(c, key) == val]

    def __len__(self):
        return len(self.rows)

    def __iter__(self):
        return iter([Client.deserialize(row) for row in self.rows.values()])

    def commit(self):
        self.saves += 1
        return True


@pytest.fixture
def db():
    db = OldBackend()
    for i in (1, 2, 7):
        db.add_item(Client(i, f"key-{i}", name=f"n{i}", last_seen=5.0))
    return db


def test_an_old_backend_is_not_atomic(db):
    assert db.atomic_writes is False


def test_the_new_id_is_above_each_id_and_not_the_count(db):
    client = Client(1, "new", name="new")
    assert db.insert_item(client) == 8
    assert db.get_client_by_id(8).api_key == "new"
    assert db.get_client_by_id(1).api_key == "key-1"
    assert client.client_id == 1
    assert db.saves == 1


def test_the_id_of_a_revoked_client_is_not_used_again(db):
    db.delete_item(db.get_client_by_id(7))
    assert db.insert_item(Client(0, "new")) == 8


def test_the_first_id_is_one():
    assert OldBackend().insert_item(Client(0, "new")) == 1


def test_an_insert_with_a_key_that_is_in_use_writes_nothing(db):
    rows = dict(db.rows)
    with pytest.raises(KeyInUseError):
        db.insert_item(Client(0, "key-2"))
    assert db.rows == rows


def test_inserts_of_many_threads_get_their_own_ids(db):
    threads = [threading.Thread(target=db.insert_item, args=(Client(0, f"t{i}"),))
               for i in range(20)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(db.rows) == [1, 2] + list(range(7, 28))


def _change(db, client_id=2, **fields):
    old = db.get_client_by_id(client_id)
    new = copy.deepcopy(old)
    for name, value in fields.items():
        setattr(new, name, value)
    return old, new


def test_an_unchanged_row_is_replaced(db):
    assert db.replace_item_if_unchanged(*_change(db, name="new")) is True
    assert db.get_client_by_id(2).name == "new"
    assert db.saves == 1


@pytest.mark.parametrize("between", [
    lambda db: db.delete_item(db.get_client_by_id(2)),
    lambda db: db.add_item(Client(2, "key-2", name="n2", allowed_types=["speak"])),
    lambda db: db.rows.pop(2),
])
def test_a_row_that_changed_since_the_read_is_not_replaced(db, between):
    old, new = _change(db, name="new")
    between(db)
    rows = dict(db.rows)
    assert db.replace_item_if_unchanged(old, new) is False
    assert db.rows == rows


def test_a_replace_ignores_last_seen_and_keeps_it(db):
    old, new = _change(db, name="new", last_seen=1.0)
    assert db.touch_item(2, "key-2", 9.0)
    assert db.replace_item_if_unchanged(old, new) is True
    row = db.get_client_by_id(2)
    assert (row.name, row.last_seen) == ("new", 9.0)


def test_a_replace_can_not_write_the_row_of_another_client(db):
    with pytest.raises(ValueError):
        db.replace_item_if_unchanged(db.get_client_by_id(1), db.get_client_by_id(2))


def test_touch_writes_last_seen_only(db):
    before = db.get_client_by_id(2)
    assert db.touch_item(2, "key-2", 9.0) is True
    after = db.get_client_by_id(2)
    assert after.last_seen == 9.0
    assert after.same_row(before)


@pytest.mark.parametrize("client_id, key", [(2, "key-1"), (3, "key-2")])
def test_touch_of_a_revoked_or_missing_row_writes_nothing(db, client_id, key):
    rows = dict(db.rows)
    assert db.touch_item(client_id, key, 9.0) is False
    assert db.rows == rows


def test_a_failed_write_raises(db):
    old, new = _change(db, name="new")
    db.fails = True
    for write in (lambda: db.insert_item(Client(0, "new")),
                  lambda: db.replace_item_if_unchanged(old, new),
                  lambda: db.touch_item(2, "key-2", 9.0)):
        with pytest.raises(RuntimeError, match="did not save"):
            write()


@pytest.mark.parametrize("field, value", [
    ("metadata", {"a": 1}), ("allowed_types", ["speak"]), ("api_key", "x"),
    ("password", "x"), ("is_admin", True), ("can_escalate", False)])
def test_same_row_sees_each_field_but_last_seen(field, value):
    row, other = Client(1, "key"), Client(1, "key", last_seen=3.0)
    assert row.same_row(other)
    other[field] = value
    assert not row.same_row(other)
