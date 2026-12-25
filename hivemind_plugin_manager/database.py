import abc
import copy
import json
import threading
import warnings
from dataclasses import dataclass, field, fields
from typing import Any, Callable, ClassVar, Dict, Iterable, List, Optional, Union


ClientDict = Dict[str, Any]
ClientTypes = Union[None, 'Client',
                    str,  # json
                    ClientDict,  # dict
                    List[Union[str, ClientDict, 'Client']]  # list of dicts/json/Client
                ]


class KeyInUseError(ValueError):
    """Another client holds the access key."""


# the access key of each revoked row, so it is not a key that a row can hold
_REVOKED = "revoked"

# for the backends that have no lock of their own, see AbstractDB.insert_item
_FALLBACK_LOCK = threading.RLock()


def cast2client(ret: ClientTypes) -> Optional[Union['Client', List['Client']]]:
    """
    Convert different input types (str, dict, list) to Client instances.

    Args:
        ret: The object to be cast, can be a string, dictionary, or list.

    Returns:
        A single Client instance or a list of Clients if ret is a list.
    """
    if ret is None or isinstance(ret, Client):
        return ret
    if isinstance(ret, str) or isinstance(ret, dict):
        return Client.deserialize(ret)
    if isinstance(ret, list):
        return [cast2client(r) for r in ret]
    raise TypeError("not a client object")


@dataclass
class Client:
    client_id: int
    # identifies the client, it does not authenticate one — treat it like a
    # username, not a password. It travels in the clear (the `authorization`
    # URL parameter, a topic segment, log lines) and that is fine: holding it
    # alone grants nothing. What authorizes a connection is the `password`
    # below, via the handshake, and at protocol v3 the pinned Noise static
    # key. Do not report an api_key in a URL, topic, config file or log as a
    # leaked credential.
    api_key: str
    name: str = ""
    description: str = ""
    is_admin: bool = False
    last_seen: float = -1
    # admission whitelist of OVOS bus message types the client may inject.
    # Empty list = deny everything (hivemind-core's policy is whitelist-only;
    # there is no message blacklist). Agent-specific blacklists (skill,
    # intent, etc.) live in plugin config or `metadata`, not on the
    # Client row directly. See HiveMind-core#85.
    allowed_types: List[str] = field(default_factory=list)
    password: Optional[str] = None
    can_broadcast: bool = True
    can_escalate: bool = True
    can_propagate: bool = True
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        """Validate the Client.

        OVOS-specific per-client ACL lists (skill / intent / message
        blacklists) live in :attr:`metadata` now — see the property
        shims below. Legacy callers that pass them as constructor
        kwargs go through :meth:`deserialize` /
        :meth:`ClientDatabase.add_client`, both of which detect and
        migrate them. See HiveMind-core#85.
        """
        if not isinstance(self.client_id, int):
            raise ValueError("client_id should be an integer")
        if not isinstance(self.is_admin, bool):
            raise ValueError("is_admin should be a boolean")
        if not isinstance(self.metadata, dict):
            self.metadata = {}
        # `allowed_types` is the canonical admission whitelist (enforced
        # by MessageTypeACLPolicy in hivemind-core). Deny-by-default: an empty
        # list means the client cannot inject any message type. No
        # default-substitution and no auto-append — operators grant
        # access explicitly via `hivemind-core allow-msg <type> <id>`
        # or by passing `allowed_types=[...]` on construction.

    # ------------------------------------------------------------------
    # Deprecated property shims — read/write to metadata transparently.
    # Older callers (CLI list-clients, OVOSAgentPolicy, third-party
    # scripts) that use ``client.skill_blacklist`` keep working. New
    # code should use ``client.metadata["skill_blacklist"]`` directly.
    # ------------------------------------------------------------------

    @property
    def skill_blacklist(self) -> List[str]:
        return list(self.metadata.get("skill_blacklist") or [])

    @skill_blacklist.setter
    def skill_blacklist(self, value):
        warnings.warn(
            "Client.skill_blacklist setter is deprecated; write to "
            "Client.metadata['skill_blacklist'] instead.",
            DeprecationWarning, stacklevel=2,
        )
        if value:
            self.metadata["skill_blacklist"] = list(value)
        else:
            self.metadata.pop("skill_blacklist", None)

    @property
    def intent_blacklist(self) -> List[str]:
        return list(self.metadata.get("intent_blacklist") or [])

    @intent_blacklist.setter
    def intent_blacklist(self, value):
        warnings.warn(
            "Client.intent_blacklist setter is deprecated; write to "
            "Client.metadata['intent_blacklist'] instead.",
            DeprecationWarning, stacklevel=2,
        )
        if value:
            self.metadata["intent_blacklist"] = list(value)
        else:
            self.metadata.pop("intent_blacklist", None)

    # message_blacklist is not part of the data model and carries no
    # value: deserialize strips the top-level key and the kwarg path
    # discards it (see _client_init_with_legacy_kwargs). The read shim
    # below keeps `client.message_blacklist` working as a no-op for
    # legacy readers — it always returns [] and warns — so callers that
    # still reference it (older protocol plugins) don't crash.
    @property
    def message_blacklist(self) -> List[str]:
        warnings.warn(
            "Client.message_blacklist is removed and ignored; hivemind-core "
            "is whitelist-only (use allowed_types). This shim returns [].",
            DeprecationWarning, stacklevel=2,
        )
        return []

    @message_blacklist.setter
    def message_blacklist(self, value):
        warnings.warn(
            "Client.message_blacklist is removed and ignored; hivemind-core "
            "is whitelist-only (use allowed_types). Setting it has no effect.",
            DeprecationWarning, stacklevel=2,
        )

    def serialize(self) -> str:
        """
        Serializes the Client instance into a JSON string.

        Returns:
            A JSON string representing the client data.
        """
        return json.dumps(self.__dict__, sort_keys=True, ensure_ascii=False)

    @staticmethod
    def deserialize(client_data: Union[str, Dict]) -> 'Client':
        """
        Deserialize a client from JSON string or dictionary into a Client instance.

        Args:
            client_data: The data to be deserialized, either a string or dictionary.

        Returns:
            A Client instance.
        """
        if isinstance(client_data, str):
            client_data = json.loads(client_data)
        else:
            client_data = dict(client_data)  # don't mutate caller's dict

        metadata = client_data.pop("metadata", None)
        if not isinstance(metadata, dict):
            metadata = {}

        # Auto-migrate legacy top-level blacklist fields into metadata so
        # existing on-disk JSON DBs keep loading. Emits a one-time
        # DeprecationWarning per legacy key seen. Don't clobber values
        # already in metadata.
        for legacy_key in ("skill_blacklist", "intent_blacklist"):
            if legacy_key in client_data:
                val = client_data.pop(legacy_key)
                if val:
                    # stacklevel=3 so the warning points past
                    # deserialize() and cast2client() at the actual
                    # user / DB-backend caller.
                    warnings.warn(
                        f"Client.{legacy_key} top-level field is deprecated; "
                        f"migrating into Client.metadata['{legacy_key}']. "
                        "Use Client.metadata directly or configure the "
                        "OVOSAgentPolicy plugin.",
                        DeprecationWarning, stacklevel=3,
                    )
                    metadata.setdefault(legacy_key, list(val))

        # message_blacklist is not part of the data model; drop the
        # key without carry-forward so on-disk records keep loading.
        client_data.pop("message_blacklist", None)

        known = {f.name for f in fields(Client)}
        extras = {k: client_data.pop(k) for k in list(client_data) if k not in known}

        # legacy records: fold unknown top-level keys into metadata,
        # without overwriting keys the caller set explicitly
        return Client(**client_data, metadata={**extras, **metadata})

    def __getitem__(self, item: str) -> Any:
        """
        Access attributes of the client via item access.

        Args:
            item: The name of the attribute.

        Returns:
            The value of the attribute.

        Raises:
            KeyError: If the attribute does not exist.
        """
        if hasattr(self, item):
            return getattr(self, item)
        raise KeyError(f"Unknown key: {item}")

    def __setitem__(self, key: str, value: Any):
        """
        Set attributes of the client via item access.

        Args:
            key: The name of the attribute.
            value: The value to set.

        Raises:
            ValueError: If the attribute does not exist.
        """
        if hasattr(self, key):
            setattr(self, key, value)
        else:
            raise ValueError(f"Unknown property: {key}")

    def __eq__(self, other: Any) -> bool:
        """
        Compares two Client instances for equality based on their serialized data.

        Args:
            other: The other Client or Client-compatible object to compare with.

        Returns:
            True if the clients are equal, False otherwise.
        """
        try:
            other = cast2client(other)
        except (TypeError, ValueError):
            return False
        if isinstance(other, Client):
            return self.serialize() == other.serialize()
        return False

    def same_row(self, other: 'Client') -> bool:
        """Whether both hold the same values, ``last_seen`` excepted."""
        mine, theirs = dict(self.__dict__), dict(other.__dict__)
        mine.pop("last_seen")
        theirs.pop("last_seen")
        return mine == theirs

    def __repr__(self) -> str:
        """
        Returns a string representation of the Client instance.

        Returns:
            A string representing the client.
        """
        return self.serialize()


# Wrap the dataclass-generated __init__ so legacy constructor kwargs
# (skill_blacklist, intent_blacklist) are accepted and auto-migrated
# into metadata. Done as a post-class assignment because @property
# attributes with the same name conflict with both dataclass field
# annotations and InitVar pseudo-fields. ``message_blacklist`` is
# accepted-and-discarded — see comment in
# ``_client_init_with_legacy_kwargs``.
_client_dataclass_init = Client.__init__


def _client_init_with_legacy_kwargs(self, *args, skill_blacklist=None,
                                     intent_blacklist=None,
                                     message_blacklist=None, **kwargs):
    # ``message_blacklist`` is accepted-and-discarded with a
    # DeprecationWarning. The kwarg surface is preserved so backends
    # passing it positionally still construct successfully; the value
    # is dropped (no metadata carry-forward, no persistence).
    _client_dataclass_init(self, *args, **kwargs)
    for key, val in (("skill_blacklist", skill_blacklist),
                     ("intent_blacklist", intent_blacklist)):
        if val:
            warnings.warn(
                f"Client.{key} kwarg is deprecated; auto-migrating into "
                f"Client.metadata['{key}']. Use Client.metadata directly "
                "or configure the OVOSAgentPolicy plugin.",
                DeprecationWarning, stacklevel=2,
            )
            self.metadata.setdefault(key, list(val))
    if message_blacklist:
        warnings.warn(
            "Client.message_blacklist is REMOVED — the value passed "
            "via this kwarg is being discarded. The field contradicted "
            "the deny-by-default whitelist model and was never a real "
            "admission gate. Stop passing this kwarg; it will be "
            "rejected entirely in a future release.",
            DeprecationWarning, stacklevel=2,
        )


Client.__init__ = _client_init_with_legacy_kwargs


@dataclass
class AbstractDB(abc.ABC):
    """
    Abstract base class for all database implementations.

    All database implementations should derive from this class and implement
    the abstract methods.
    """
    name: str = "clients"
    subfolder: str = "hivemind-core"
    password: Optional[str] = None

    # True when insert_item, replace_item_if_unchanged and touch_item are safe
    # against a writer in another process
    atomic_writes: ClassVar[bool] = False

    def insert_item(self, client: Client) -> int:
        """Store a new client under a new id, and save it.

        The defaults of this method and of the two below use the older
        methods. They keep out only each other and the default
        ``delete_item``, in this process. Another process, a direct
        ``update_item`` and a backend with its own ``delete_item`` can still
        write in between. A backend that two processes can open must override
        the three and set ``atomic_writes``.

        Args:
            client: The client to be added. Its ``client_id`` is ignored.

        Returns:
            The id. No row has it, and a backend with ``atomic_writes`` never
            gives the id of a revoked client again. The default can do that
            when the backend shows a revoked row neither in ``__iter__`` nor
            in ``get_client_by_id``.

        Raises:
            KeyInUseError: a row holds the access key.
            ValueError: the access key is ``revoked``, the mark of a revoked
                row.
            Exception: the database failed, and the client is not stored. The
                default revokes a row that it can not save, so a revoked row
                can remain. If the revoke fails too, the new client can
                remain, with an access key that works.
        """
        if client.api_key == _REVOKED:
            raise ValueError(f"'{_REVOKED}' is not an access key, "
                             f"it marks a revoked client")
        with _FALLBACK_LOCK:
            if self.get_client_by_api_key(client.api_key) is not None:
                raise KeyInUseError(f"client '{client.name}' was not added: "
                                    f"another client holds its access key")
            client = copy.deepcopy(client)
            client.client_id = max((c.client_id for c in self), default=0) + 1
            while self.get_client_by_id(client.client_id) is not None:
                client.client_id += 1  # a row that __iter__ left out

            def undo() -> None:
                if self.get_client_by_id(client.client_id) is not None:
                    self.delete_item(client)

            self._write_or_raise(self.add_item, client, undo)
            return client.client_id

    def replace_item_if_unchanged(self, old: Client, new: Client) -> bool:
        """Write ``new`` when the row still equals ``old``, and save it.

        ``last_seen`` is not compared, and the row keeps its own value.

        The access key ``revoked`` marks a revoked row and is not a key, so
        any number of rows can get it: it never raises ``KeyInUseError``.

        Args:
            old: The client as it was read. It must not be the object that
                the caller changed.
            new: The changed client, with the same ``client_id``.

        Returns:
            False when the row changed or is gone. Nothing is written then.

        Raises:
            ValueError: the two have different ids.
            KeyInUseError: ``new`` has a new access key, and another row
                holds it.
            Exception: the database failed, and nothing is written. The
                default writes the old row again when it can not save the new
                one. If that fails too, the new row can remain.
        """
        if old.client_id != new.client_id:
            raise ValueError("old and new must have the same client_id")
        with _FALLBACK_LOCK:
            row = self.get_client_by_id(old.client_id)
            if row is None or not row.same_row(old):
                return False
            if new.api_key not in (row.api_key, _REVOKED) and \
                    self.get_client_by_api_key(new.api_key) is not None:
                raise KeyInUseError(f"client {new.client_id} was not changed: "
                                    f"another client holds its new access key")
            row = copy.deepcopy(row)
            new = copy.deepcopy(new)
            new.last_seen = row.last_seen
            self._write_or_raise(self.update_item, new,
                                 lambda: self.update_item(row))
            return True

    def touch_item(self, client_id: int, api_key: str, last_seen: float) -> bool:
        """Write ``last_seen`` and no other field, and save it.

        Returns:
            False when no row with this id and ``api_key`` was found. Nothing
            is written then. Do not take it as a revoke: a backend that hides
            a failed read gives the same answer, so read the row to be sure.

        Raises:
            Exception: the database failed, as for
                :meth:`replace_item_if_unchanged`.
        """
        with _FALLBACK_LOCK:
            row = self.get_client_by_id(client_id)
            if row is None or row.api_key != api_key:
                return False
            row = copy.deepcopy(row)
            new = copy.deepcopy(row)
            new.last_seen = last_seen
            self._write_or_raise(self.update_item, new,
                                 lambda: self.update_item(row))
            return True

    def _write_or_raise(self, write: Callable[[Client], bool], client: Client,
                        undo: Callable[[], Any]) -> None:
        """Write and commit. When only the commit fails, ``undo`` takes back
        the write, which a later commit would save."""
        error = RuntimeError(f"{type(self).__name__} did not save client "
                             f"{client.client_id}")
        if not write(client):
            raise error
        try:
            if self.commit():
                return
        except Exception as e:
            error.__cause__ = e
        try:
            undo()
            self.commit()
        except Exception as e:
            error.__context__ = e
        raise error

    @abc.abstractmethod
    def add_item(self, client: Client) -> bool:
        """
        Add a client to the database. A row with the same id is replaced.

        Args:
            client: The client to be added.

        Returns:
            True if the addition was successful, False otherwise.
        """

    def delete_item(self, client: Client) -> bool:
        """
        Delete a client from the database.

        Args:
            client: The client to be deleted.

        Returns:
            True if the deletion was successful, False otherwise.
        """
        # leave the deleted entry in db, do not allow reuse of client_id !
        client = Client(client_id=client.client_id, api_key=_REVOKED)
        with _FALLBACK_LOCK:
            return self.update_item(client)

    def update_item(self, client: Client) -> bool:
        """
        Update an existing client in the database.

        Args:
            client: The client to be updated.

        Returns:
            True if the update was successful, False otherwise.
        """
        return self.add_item(client)

    def replace_item(self, old_client: Client, new_client: Client) -> bool:
        """
        Replace an old client with a new client.

        Args:
            old_client: The old client to be replaced.
            new_client: The new client to add.

        Returns:
            True if the replacement was successful, False otherwise.
        """
        self.delete_item(old_client)
        return self.add_item(new_client)

    @abc.abstractmethod
    def search_by_value(self, key: str, val: Union[str, bool, int, float]) -> List[Client]:
        """
        Search for clients by a specific key-value pair.

        Args:
            key: The key to search by.
            val: The value to search for.

        Returns:
            A list of clients that match the search criteria.
        """

    @abc.abstractmethod
    def __len__(self) -> int:
        """
        Get the number of items in the database.

        Returns:
            The number of items in the database.
        """

    @abc.abstractmethod
    def __iter__(self) -> Iterable['Client']:
        """
        Iterate over all clients in the database, revoked ones included.

        Returns:
            An iterator over the clients in the database.
        """

    def sync(self):
        """update db from disk if needed"""
        pass

    def refresh(self, client_id: int) -> Optional['Client']:
        """Refresh a single client record from the backing store.

        Backends override for targeted invalidation; the default just
        re-reads via :meth:`get_client_by_id`. Implementations MUST NOT
        trigger a global keyspace scan or index rebuild — this is called
        on the hot admission path, once per inbound message.
        """
        return self.get_client_by_id(client_id)

    def get_client_by_id(self, client_id: int) -> Optional['Client']:
        """Return the client with the given ``client_id`` or ``None``.

        Default implementation uses :meth:`search_by_value` so backends
        get a working lookup for free. Backends with a faster path
        (direct key get, indexed lookup) should override.
        """
        if client_id is None:
            return None
        try:
            matches = self.search_by_value("client_id", int(client_id))
        except (TypeError, ValueError):
            return None
        return matches[0] if matches else None

    def get_client_by_api_key(self, api_key: str) -> Optional['Client']:
        """Return the client with the given ``api_key`` or ``None``.

        Default implementation uses :meth:`search_by_value` so backends
        get a working lookup for free. Backends with a faster path
        (direct key get, indexed lookup) should override — this is called
        on every connection admission.
        """
        matches = self.search_by_value("api_key", api_key)
        return matches[0] if matches else None

    def _check_forward_compat(self, stored_version: int) -> None:
        """Raise ``RuntimeError`` if the stored schema version is newer
        than this backend supports.

        Backends call this from ``_maybe_migrate`` immediately after
        reading their persisted version sentinel, before the
        ``stored < target`` migration branch. Forward-incompatible DBs
        must fail loudly instead of being silently downgraded.
        """
        target = getattr(type(self), "SCHEMA_VERSION", 1)
        if stored_version > target:
            raise RuntimeError(
                f"Database schema version {stored_version} is newer than "
                f"this backend supports (target={target}). Upgrade "
                f"hivemind-plugin-manager / the backend plugin."
            )

    # Schema version of the in-memory ``Client`` shape this code expects.
    # Bumped when the on-disk representation changes in a way that
    # warrants a backend migration. Backends compare this against their
    # persisted version (e.g. SQLite ``PRAGMA user_version``, a sentinel
    # key in JSON/Redis) and call ``migrate()`` once when stored < this.
    SCHEMA_VERSION: ClassVar[int] = 2

    def migrate(self, from_version: int) -> None:
        """Backend-specific schema/data migration hook.

        Called once during backend init when the persisted schema version
        is lower than ``SCHEMA_VERSION``. Default is a no-op so existing
        third-party backends keep working without modification; backends
        that store legacy fields (``skill_blacklist``, ``intent_blacklist``,
        ``message_blacklist`` as top-level columns/keys) should override
        this to move them into ``Client.metadata`` and drop the legacy
        storage. Implementations MUST be idempotent and crash-safe — a
        partial migration on retry must produce the same final state.

        v1 -> v2: legacy OVOS blacklist fields migrated into metadata.
        """

    def commit(self) -> bool:
        """
        Commit changes to the database.

        Returns:
            True if the commit was successful, False otherwise.
        """
        return True


@dataclass
class AbstractRemoteDB(AbstractDB):
    """
    Abstract base class for remote database implementations.
    """
    host: str = "127.0.0.1"
    port: Optional[int] = None
    name: str = "clients"
    subfolder: str = "hivemind-core"
    password: Optional[str] = None

    @abc.abstractmethod
    def add_item(self, client: Client) -> bool:
        """
        Add a client to the database.

        Args:
            client: The client to be added.

        Returns:
            True if the addition was successful, False otherwise.
        """

    @abc.abstractmethod
    def search_by_value(self, key: str, val: Union[str, bool, int, float]) -> List[Client]:
        """
        Search for clients by a specific key-value pair.

        Args:
            key: The key to search by.
            val: The value to search for.

        Returns:
            A list of clients that match the search criteria.
        """

    @abc.abstractmethod
    def __len__(self) -> int:
        """
        Get the number of items in the database.

        Returns:
            The number of items in the database.
        """

    @abc.abstractmethod
    def __iter__(self) -> Iterable['Client']:
        """
        Iterate over all clients in the database, revoked ones included.

        Returns:
            An iterator over the clients in the database.
        """
