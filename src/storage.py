"""SQLite persistence for activity definitions and operational records."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path


class PersistenceError(RuntimeError):
    """A database operation could not be completed."""


class ActivityNotFound(Exception):
    """The requested activity does not exist."""


class AlreadyRegistered(Exception):
    """The student is already registered for the activity."""


class NotRegistered(Exception):
    """The student is not registered for the activity."""


class ActivityStore:
    def __init__(self, database_path: Path, definitions_path: Path):
        self.database_path = Path(database_path)
        self.definitions_path = Path(definitions_path)

    def _load_definitions(self):
        try:
            with self.definitions_path.open(encoding="utf-8") as definitions_file:
                definitions = json.load(definitions_file)
        except OSError as exc:
            raise RuntimeError(
                f"Unable to read activity definitions at "
                f"'{self.definitions_path}': {exc}"
            ) from exc
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"Invalid JSON in activity definitions at "
                f"'{self.definitions_path}': {exc}"
            ) from exc

        if not isinstance(definitions, dict) or not definitions:
            raise RuntimeError(
                f"Activity definitions at '{self.definitions_path}' "
                "must be a non-empty JSON object"
            )

        for name, activity in definitions.items():
            if (
                not isinstance(name, str)
                or not name.strip()
                or not isinstance(activity, dict)
            ):
                raise RuntimeError(
                    f"Invalid activity entry in '{self.definitions_path}'"
                )
            if (
                not isinstance(activity.get("description"), str)
                or not isinstance(activity.get("schedule"), str)
                or not isinstance(activity.get("max_participants"), int)
                or isinstance(activity.get("max_participants"), bool)
                or activity["max_participants"] < 1
                or not isinstance(activity.get("participants"), list)
                or any(
                    not isinstance(email, str) or not email.strip()
                    for email in activity["participants"]
                )
            ):
                raise RuntimeError(
                    f"Invalid definition for activity '{name}' in "
                    f"'{self.definitions_path}'"
                )
        return definitions

    def _connect(self):
        try:
            self.database_path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(self.database_path, timeout=5)
            connection.execute("PRAGMA foreign_keys = ON")
            return connection
        except (OSError, sqlite3.Error) as exc:
            raise PersistenceError(
                f"Unable to open activity database "
                f"'{self.database_path}': {exc}"
            ) from exc

    def _raise_database_error(self, operation, exc):
        raise PersistenceError(
            f"Unable to {operation} in activity database "
            f"'{self.database_path}': {exc}"
        ) from exc

    def initialize(self):
        definitions = self._load_definitions()
        try:
            with closing(self._connect()) as connection:
                with connection:
                    connection.execute(
                        """
                        CREATE TABLE IF NOT EXISTS activities (
                            name TEXT PRIMARY KEY,
                            description TEXT NOT NULL,
                            schedule TEXT NOT NULL,
                            max_participants INTEGER NOT NULL
                                CHECK (max_participants > 0)
                        )
                        """
                    )
                    connection.execute(
                        """
                        CREATE TABLE IF NOT EXISTS accounts (
                            email TEXT PRIMARY KEY,
                            role TEXT NOT NULL
                        )
                        """
                    )
                    connection.execute(
                        """
                        CREATE TABLE IF NOT EXISTS registrations (
                            activity_name TEXT NOT NULL
                                REFERENCES activities(name),
                            email TEXT NOT NULL REFERENCES accounts(email),
                            PRIMARY KEY (activity_name, email)
                        )
                        """
                    )
                    connection.execute(
                        """
                        CREATE TABLE IF NOT EXISTS proposals (
                            id INTEGER PRIMARY KEY,
                            activity_name TEXT NOT NULL,
                            description TEXT NOT NULL,
                            schedule TEXT NOT NULL,
                            max_participants INTEGER NOT NULL
                                CHECK (max_participants > 0),
                            proposed_by TEXT NOT NULL
                                REFERENCES accounts(email),
                            status TEXT NOT NULL DEFAULT 'pending'
                        )
                        """
                    )

                    for name, activity in definitions.items():
                        inserted = connection.execute(
                            """
                            INSERT OR IGNORE INTO activities
                                (name, description, schedule, max_participants)
                            VALUES (?, ?, ?, ?)
                            """,
                            (
                                name,
                                activity["description"],
                                activity["schedule"],
                                activity["max_participants"],
                            ),
                        ).rowcount
                        if inserted:
                            for email in activity["participants"]:
                                connection.execute(
                                    """
                                    INSERT OR IGNORE INTO accounts (email, role)
                                    VALUES (?, 'student')
                                    """,
                                    (email,),
                                )
                                connection.execute(
                                    """
                                    INSERT OR IGNORE INTO registrations
                                        (activity_name, email)
                                    VALUES (?, ?)
                                    """,
                                    (name, email),
                                )
                        else:
                            connection.execute(
                                """
                                UPDATE activities
                                SET description = ?, schedule = ?,
                                    max_participants = ?
                                WHERE name = ?
                                """,
                                (
                                    activity["description"],
                                    activity["schedule"],
                                    activity["max_participants"],
                                    name,
                                ),
                            )
        except PersistenceError:
            raise
        except sqlite3.Error as exc:
            self._raise_database_error("initialize", exc)

    def get_activities(self):
        try:
            with closing(self._connect()) as connection:
                activities = connection.execute(
                    """
                    SELECT name, description, schedule, max_participants
                    FROM activities ORDER BY rowid
                    """
                ).fetchall()
                registrations = connection.execute(
                    """
                    SELECT activity_name, email FROM registrations
                    ORDER BY rowid
                    """
                ).fetchall()
            participants_by_activity = {}
            for activity_name, email in registrations:
                participants_by_activity.setdefault(activity_name, []).append(email)
            return {
                name: {
                    "description": description,
                    "schedule": schedule,
                    "max_participants": max_participants,
                    "participants": participants_by_activity.get(name, []),
                }
                for name, description, schedule, max_participants in activities
            }
        except sqlite3.Error as exc:
            self._raise_database_error("read activities", exc)

    def register(self, activity_name, email):
        try:
            with closing(self._connect()) as connection:
                with connection:
                    activity_exists = connection.execute(
                        "SELECT 1 FROM activities WHERE name = ?",
                        (activity_name,),
                    ).fetchone()
                    if not activity_exists:
                        raise ActivityNotFound
                    connection.execute(
                        "INSERT OR IGNORE INTO accounts (email, role) "
                        "VALUES (?, 'student')",
                        (email,),
                    )
                    inserted = connection.execute(
                        """
                        INSERT OR IGNORE INTO registrations
                            (activity_name, email)
                        VALUES (?, ?)
                        """,
                        (activity_name, email),
                    ).rowcount
                    if not inserted:
                        raise AlreadyRegistered
        except (ActivityNotFound, AlreadyRegistered):
            raise
        except sqlite3.Error as exc:
            self._raise_database_error("save registration", exc)

    def unregister(self, activity_name, email):
        try:
            with closing(self._connect()) as connection:
                with connection:
                    if not connection.execute(
                        "SELECT 1 FROM activities WHERE name = ?",
                        (activity_name,),
                    ).fetchone():
                        raise ActivityNotFound
                    deleted = connection.execute(
                        """
                        DELETE FROM registrations
                        WHERE activity_name = ? AND email = ?
                        """,
                        (activity_name, email),
                    ).rowcount
                    if not deleted:
                        raise NotRegistered
        except (ActivityNotFound, NotRegistered):
            raise
        except sqlite3.Error as exc:
            self._raise_database_error("save unregistration", exc)

    def set_account_role(self, email, role):
        try:
            with closing(self._connect()) as connection:
                with connection:
                    connection.execute(
                        """
                        INSERT INTO accounts (email, role) VALUES (?, ?)
                        ON CONFLICT(email) DO UPDATE SET role = excluded.role
                        """,
                        (email, role),
                    )
        except sqlite3.Error as exc:
            self._raise_database_error("save account", exc)

    def get_account(self, email):
        try:
            with closing(self._connect()) as connection:
                account = connection.execute(
                    "SELECT email, role FROM accounts WHERE email = ?",
                    (email,),
                ).fetchone()
            return {"email": account[0], "role": account[1]} if account else None
        except sqlite3.Error as exc:
            self._raise_database_error("read account", exc)

    def create_proposal(
        self, activity_name, description, schedule, max_participants, proposed_by
    ):
        try:
            with closing(self._connect()) as connection:
                with connection:
                    cursor = connection.execute(
                        """
                        INSERT INTO proposals
                            (activity_name, description, schedule,
                             max_participants, proposed_by)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            activity_name,
                            description,
                            schedule,
                            max_participants,
                            proposed_by,
                        ),
                    )
                    return cursor.lastrowid
        except sqlite3.Error as exc:
            self._raise_database_error("save proposal", exc)

    def get_proposals(self):
        try:
            with closing(self._connect()) as connection:
                proposals = connection.execute(
                    """
                    SELECT id, activity_name, description, schedule,
                           max_participants, proposed_by, status
                    FROM proposals ORDER BY id
                    """
                ).fetchall()
            fields = (
                "id",
                "activity_name",
                "description",
                "schedule",
                "max_participants",
                "proposed_by",
                "status",
            )
            return [dict(zip(fields, proposal)) for proposal in proposals]
        except sqlite3.Error as exc:
            self._raise_database_error("read proposals", exc)
