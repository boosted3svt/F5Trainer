"""SQLite repository for one training world. Paths are supplied by the host."""
import os
import random
import sqlite3
import time
from contextvars import ContextVar
from itertools import count
from collections.abc import Iterable, Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

from .dependencies import Dependencies, DependencySchema, finalize
from .state import (ObjectKey, Property, RuntimeState, StateError, StorageBusy, pack_properties,
                    unpack_properties)

SCHEMA_VERSION = 2
APPLICATION_ID = 0x46355452

_SCHEMA = (
    "CREATE TABLE world (id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL,"
    " runtime TEXT NOT NULL)",
    "CREATE TABLE objects (appliance TEXT NOT NULL, key TEXT NOT NULL, properties TEXT NOT NULL,"
    " PRIMARY KEY(appliance, key)) WITHOUT ROWID",
    "CREATE TABLE saves (appliance TEXT NOT NULL, revision INTEGER NOT NULL,"
    " PRIMARY KEY(appliance, revision)) WITHOUT ROWID",
    "CREATE TABLE saved_objects (appliance TEXT NOT NULL, revision INTEGER NOT NULL, key TEXT NOT NULL,"
    " properties TEXT NOT NULL, PRIMARY KEY(appliance, revision, key),"
    " FOREIGN KEY(appliance, revision) REFERENCES saves(appliance, revision)) WITHOUT ROWID",
)


_GRAPH_SCHEMA = (
    "CREATE TABLE dependency_profile (id INTEGER PRIMARY KEY CHECK(id=1), name TEXT NOT NULL, signature TEXT NOT NULL)",
    "CREATE TABLE edges (appliance TEXT NOT NULL, source TEXT NOT NULL, role TEXT NOT NULL,"
    " target TEXT NOT NULL, PRIMARY KEY(appliance, source, role, target)) WITHOUT ROWID",
    "CREATE INDEX edges_incoming ON edges(appliance, target, source, role)",
)


class View:
    """All reads in this view observe one SQLite transaction."""
    def __init__(self, db: sqlite3.Connection, appliance: str, schema: DependencySchema):
        self._db = db
        self.appliance = appliance
        self.dependencies = Dependencies(db, appliance, schema)

    @property
    def revision(self) -> int:
        return self._db.execute("SELECT revision FROM world WHERE id=1").fetchone()[0]

    def runtime(self) -> RuntimeState:
        row = self._db.execute("SELECT runtime FROM world WHERE id=1").fetchone()
        return RuntimeState.unpack(row[0])

    def get(self, key: ObjectKey) -> dict[str, Property]:
        row = self._db.execute("SELECT properties FROM objects WHERE appliance=? AND key=?",
                               (self.appliance, key.pack())).fetchone()
        if row is None:
            raise StateError("object does not exist")
        return unpack_properties(row[0])

    def keys(self) -> Iterator[ObjectKey]:
        rows = self._db.execute("SELECT key FROM objects WHERE appliance=? ORDER BY key",
                                (self.appliance,))
        return (ObjectKey.unpack(key) for key, in rows)

    def records(self) -> dict[ObjectKey, dict[str, Property]]:
        rows = self._db.execute("SELECT key, properties FROM objects WHERE appliance=? ORDER BY key",
                                (self.appliance,))
        return {ObjectKey.unpack(key): unpack_properties(props) for key, props in rows}


class Edit(View):
    def __init__(self, db: sqlite3.Connection, appliance: str, schema: DependencySchema):
        super().__init__(db, appliance, schema)
        self._changed: set[ObjectKey] = set()
        self._deleted: set[ObjectKey] = set()
        self._invalidated: set[ObjectKey] = set()
        self.affected: tuple[ObjectKey, ...] = ()

    def create(self, key: ObjectKey, properties: dict[str, Property]) -> None:
        try:
            self._db.execute("INSERT INTO objects VALUES (?, ?, ?)",
                             (self.appliance, key.pack(), pack_properties(properties)))
        except sqlite3.IntegrityError as exc:
            raise StateError("object already exists") from exc
        self._changed.add(key)

    def replace(self, key: ObjectKey, properties: dict[str, Property]) -> None:
        result = self._db.execute("UPDATE objects SET properties=? WHERE appliance=? AND key=?",
                                  (pack_properties(properties), self.appliance, key.pack()))
        if result.rowcount == 0:
            raise StateError("object does not exist")

        self._changed.add(key)

    def delete(self, key: ObjectKey) -> None:
        result = self._db.execute("DELETE FROM objects WHERE appliance=? AND key=?",
                                  (self.appliance, key.pack()))
        if result.rowcount == 0:
            raise StateError("object does not exist")

        self._changed.add(key)
        self._deleted.add(key)

    def set_runtime(self, state: RuntimeState, *, changed: Iterable[ObjectKey] | None = None) -> None:
        """Scope invalidation to named inputs, or refresh this appliance in full."""
        self._invalidated.update(self.keys() if changed is None else changed)
        self._db.execute("UPDATE world SET runtime=? WHERE id=1", (state.pack(),))


class Repository:
    def __init__(self, path: Path, *, seed: int = 0,
                 dependencies: DependencySchema | None = None,
                 upgrade_from: tuple[str, ...] = ()):
        self._command_db = ContextVar("f5-command-db", default=None)
        self._savepoints = count()
        self._upgrade_from = upgrade_from
        self.path = Path(path).resolve()
        self.schema = dependencies or DependencySchema("core-v1", ())
        self.lock_timeout = 5.0
        if not self._ready():
            self._initialize(seed, upgrade_from)
        self._enable_wal()

    def _ready(self):
        # Ordinary web polls must not acquire a writer reservation just to open
        # an already initialized database. Migrations recheck under a write lock.
        with self._transaction(write=False) as db:
            if (db.execute("PRAGMA application_id").fetchone()[0],
                db.execute("PRAGMA user_version").fetchone()[0]) != (APPLICATION_ID, SCHEMA_VERSION):
                return False
            return db.execute("SELECT name, signature FROM dependency_profile WHERE id=1").fetchone() == (
                self.schema.profile, self.schema.signature())

    def _enable_wal(self):
        try:
            with closing(sqlite3.connect(self.path, timeout=self.lock_timeout, isolation_level=None)) as db:
                if db.execute("PRAGMA journal_mode").fetchone()[0].lower() != "wal":
                    mode = db.execute("PRAGMA journal_mode=WAL").fetchone()[0]
                    if mode.lower() != "wal":
                        raise StateError("storage requires SQLite WAL mode")
        except sqlite3.DatabaseError as error:
            self._storage_error(error)

    def _initialize(self, seed, upgrade_from):
        with self._transaction(write=True) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            app = db.execute("PRAGMA application_id").fetchone()[0]
            if (app, version) == (APPLICATION_ID, SCHEMA_VERSION):
                profile, signature = db.execute(
                    "SELECT name, signature FROM dependency_profile WHERE id=1"
                ).fetchone()
                if (profile, signature) != (self.schema.profile, self.schema.signature()):
                    if not ((profile == "core-v1" and signature == "[]") or profile in upgrade_from):
                        raise StateError(f"world requires dependency profile {profile!r}")
                    db.execute("DELETE FROM edges")
                    for (appliance,) in db.execute("SELECT DISTINCT appliance FROM objects"):
                        edit = Edit(db, appliance, self.schema)
                        edit._changed.update(edit.keys())
                        finalize(edit, self.schema, allow_implicit=False)
                    db.execute("UPDATE dependency_profile SET name=?, signature=? WHERE id=1",
                               (self.schema.profile, self.schema.signature()))
                return
            if (app, version) == (APPLICATION_ID, 1):
                self._install_graph(db)
                return
            occupied = db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
            if app or version or occupied:
                raise StateError(f"unrecognized database or unsupported schema version {version}")
            for statement in _SCHEMA:
                db.execute(statement)
            runtime = RuntimeState(seed, random.Random(seed))
            db.execute("INSERT INTO world VALUES (1, 0, ?)", (runtime.pack(),))
            db.execute(f"PRAGMA application_id={APPLICATION_ID}")
            self._install_graph(db)

    def _install_graph(self, db: sqlite3.Connection) -> None:
        for statement in _GRAPH_SCHEMA:
            db.execute(statement)
        db.execute("INSERT INTO dependency_profile VALUES (1, ?, ?)",
                   (self.schema.profile, self.schema.signature()))
        for (appliance,) in db.execute("SELECT DISTINCT appliance FROM objects"):
            edit = Edit(db, appliance, self.schema)
            edit._changed.update(edit.keys())
            finalize(edit, self.schema, allow_implicit=False)
        db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")

    @contextmanager
    def _transaction(self, *, write: bool) -> Iterator[sqlite3.Connection]:
        try:
            active = self._command_db.get()
            if active is not None:
                name = "command_" + str(next(self._savepoints))
                active.execute(f"SAVEPOINT {name}")
                try:
                    yield active
                except BaseException:
                    active.execute(f"ROLLBACK TO {name}")
                    active.execute(f"RELEASE {name}")
                    raise
                else:
                    active.execute(f"RELEASE {name}")
                return
            with closing(sqlite3.connect(self.path, timeout=self.lock_timeout, isolation_level=None)) as db, db:
                db.execute("PRAGMA foreign_keys=ON")
                self._begin(db, write)
                yield db
        except sqlite3.DatabaseError as exc:
            self._storage_error(exc)

    @staticmethod
    def _busy(error):
        code = getattr(error, "sqlite_errorcode", 0)
        return (code & 255) in (5, 6) or any(message in str(error).lower() for message in (
            "database is locked", "database table is locked", "database schema is locked", "database is busy"))

    def _begin(self, db, write):
        if not write:
            db.execute("BEGIN")
            return
        # SQLite's progressively longer busy sleeps can repeatedly miss the
        # short gaps between ticks. Retry only the admission step at short,
        # bounded intervals; never replay a command that has begun executing.
        deadline = time.monotonic() + self.lock_timeout
        db.execute("PRAGMA busy_timeout=0")
        while True:
            try:
                db.execute("BEGIN IMMEDIATE")
                break
            except sqlite3.OperationalError as error:
                remaining = deadline - time.monotonic()
                if not self._busy(error) or remaining <= 0:
                    raise
                time.sleep(min(.002, remaining))
        db.execute(f"PRAGMA busy_timeout={max(0, int(self.lock_timeout * 1000))}")

    @staticmethod
    def _storage_error(error):
        if Repository._busy(error):
            raise StorageBusy("storage is busy with another simulator operation; retry shortly") from error
        raise StateError(f"storage error: {error}") from error

    @contextmanager
    def command(self):
        """Commit command state and its training audit together."""
        with self._transaction(write=True) as db:
            token = self._command_db.set(db)
            try:
                yield
            finally:
                self._command_db.reset(token)

    def _check_profile(self, db: sqlite3.Connection) -> None:
        actual = db.execute("SELECT name, signature FROM dependency_profile WHERE id=1").fetchone()
        if actual != (self.schema.profile, self.schema.signature()):
            raise StateError("dependency profile changed; reopen the repository")

    @contextmanager
    def read(self, appliance: str) -> Iterator[View]:
        self._check_appliance(appliance)
        with self._transaction(write=False) as db:
            self._check_profile(db)
            yield View(db, appliance, self.schema)

    @staticmethod
    def _check_appliance(appliance: str) -> None:
        if not isinstance(appliance, str) or not appliance:
            raise StateError("expected a nonempty appliance identity")

    @contextmanager
    def edit(self, appliance: str) -> Iterator[Edit]:
        """Commit on normal exit. Let command failures escape this block for rollback."""
        with self._edit(appliance, allow_implicit=True) as edit:
            yield edit

    @contextmanager
    def _edit(self, appliance: str, *, allow_implicit: bool) -> Iterator[Edit]:
        self._check_appliance(appliance)
        with self._transaction(write=True) as db:
            self._check_profile(db)
            edit = Edit(db, appliance, self.schema)
            yield edit
            order = finalize(edit, self.schema, allow_implicit=allow_implicit)
            db.execute("UPDATE world SET revision=revision+1 WHERE id=1")
        edit.affected = order

    def save(self, appliance: str) -> int:
        """Capture the appliance's config at its current world revision."""
        self._check_appliance(appliance)
        with self._transaction(write=True) as db:
            self._check_profile(db)
            view = View(db, appliance, self.schema)
            revision = view.revision
            inserted = db.execute(
                "INSERT INTO saves VALUES (?, ?) ON CONFLICT(appliance, revision) DO NOTHING",
                (appliance, revision),
            )
            if inserted.rowcount:
                db.execute(
                    "INSERT INTO saved_objects SELECT appliance, ?, key, properties FROM objects"
                    " WHERE appliance=?",
                    (revision, appliance),
                )
            return revision

    def load(self, appliance: str, revision: int | None = None) -> None:
        """Restore the selected saved config, preserving world runtime and peers."""
        with self._edit(appliance, allow_implicit=False) as edit:
            db = edit._db
            query = "SELECT revision FROM saves WHERE appliance=?"
            args: tuple = (appliance,)
            if revision is not None:
                query += " AND revision=?"
                args += (revision,)
            row = db.execute(query + " ORDER BY revision DESC LIMIT 1", args).fetchone()
            if row is None:
                raise StateError("saved configuration does not exist")
            records = db.execute(
                "SELECT key, properties FROM saved_objects WHERE appliance=? AND revision=? ORDER BY key",
                (appliance, row[0]),
            )
            edit._changed.update(edit.keys())
            db.execute("DELETE FROM objects WHERE appliance=?", (appliance,))
            try:
                for key, props in records:
                    edit.create(ObjectKey.unpack(key), unpack_properties(props))
            except (ValueError, TypeError, RecursionError) as exc:
                raise StateError("invalid saved configuration") from exc

    def replace_configuration(self, appliance: str, records: dict[ObjectKey, dict[str, Property]]) -> None:
        """Replace one appliance config atomically, without runtime or implicit repair."""
        with self._edit(appliance, allow_implicit=False) as edit:
            for key in tuple(edit.keys()):
                edit.delete(key)
            for key, properties in records.items():
                edit.create(key, properties)

    def restore_checkpoint(self, source: Path) -> None:
        try:
            self._restore_checkpoint(source)
        except StateError:
            raise
        except (sqlite3.DatabaseError, ValueError, TypeError, IndexError) as error:
            raise StateError(f"invalid checkpoint: {error}") from error

    def _restore_checkpoint(self, source: Path) -> None:
        """Instructor reset of the entire world in a single write transaction."""
        source = Path(source).resolve()
        if source == self.path:
            raise StateError("reset source must be a separate checkpoint")
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as snapshot:
            snapshot.execute("BEGIN")
            if (snapshot.execute("PRAGMA application_id").fetchone()[0],
                snapshot.execute("PRAGMA user_version").fetchone()[0]) != (APPLICATION_ID, SCHEMA_VERSION):
                raise StateError("unsupported checkpoint format")
            source_profile, source_signature = snapshot.execute(
                "SELECT name, signature FROM dependency_profile WHERE id=1").fetchone()
            if (source_profile, source_signature) != (self.schema.profile, self.schema.signature()):
                if not ((source_profile == "core-v1" and source_signature == "[]")
                        or source_profile in self._upgrade_from):
                    raise StateError("checkpoint dependency profile is incompatible")
            snapshot_revision, packed_runtime = snapshot.execute(
                "SELECT revision, runtime FROM world WHERE id=1").fetchone()
            runtime = RuntimeState.unpack(packed_runtime)
            tables = {}
            for table in ("objects", "saves", "saved_objects"):
                tables[table] = snapshot.execute(f"SELECT * FROM {table}").fetchall()
            for appliance, key, props in tables["objects"]:
                self._check_appliance(appliance)
                ObjectKey.unpack(key)
                unpack_properties(props)
            for appliance, revision, key, props in tables["saved_objects"]:
                ObjectKey.unpack(key)
                unpack_properties(props)
            with self._transaction(write=True) as db:
                self._check_profile(db)
                for table in ("edges", "objects", "saved_objects", "saves"):
                    db.execute(f"DELETE FROM {table}")
                for table, rows in tables.items():
                    placeholders = ",".join("?" for _ in range(2 if table == "saves" else 3 if table == "objects" else 4))
                    db.executemany(f"INSERT INTO {table} VALUES ({placeholders})", rows)
                for (appliance,) in db.execute("SELECT DISTINCT appliance FROM objects"):
                    edit = Edit(db, appliance, self.schema)
                    edit._changed.update(edit.keys())
                    finalize(edit, self.schema, allow_implicit=False)
                latest_saved = max((revision for _, revision in tables["saves"]), default=0)
                # A new save must sort after every imported save, including
                # snapshots produced by older releases with a stale revision.
                db.execute("UPDATE world SET runtime=?, revision=max(revision, ?, ?)+1 WHERE id=1",
                           (runtime.pack(), snapshot_revision, latest_saved))

    def checkpoint(self, destination: Path) -> None:
        """Publish an independent, consistent database image at a new path."""
        destination = Path(destination)
        with NamedTemporaryFile(dir=destination.parent, prefix=".f5trainer-") as temp:
            with closing(sqlite3.connect(self.path)) as source:
                with closing(sqlite3.connect(temp.name)) as target:
                    source.backup(target)
            # Publish only a complete image and never overwrite an existing world.
            os.link(temp.name, destination)
