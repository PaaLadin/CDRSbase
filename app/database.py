# -*- coding: utf-8 -*-
"""SQLite storage layer for the CDRS video catalogue."""

from __future__ import annotations

import fnmatch
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
DEFAULT_RESOLUTIONS = [
    "VHS",
    "S-VHS",
    "Video8",
    "Hi8",
    "Digital8",
    "MiniDV",
    "DVD (720x576)",
    "480p",
    "576p",
    "720p HD",
    "1080p Full HD",
    "2K",
    "4K UHD",
]

SORT_COLUMNS = {
    "date": "v.shooting_date",
    "address": "v.address COLLATE APP_NOCASE",
    "title": "v.title COLLATE APP_NOCASE",
    "event": "v.event COLLATE APP_NOCASE",
    "participants": "participants COLLATE APP_NOCASE",
    "duration": "v.duration_seconds",
    "resolution": "v.resolution COLLATE APP_NOCASE",
    "quality": "v.quality COLLATE APP_NOCASE",
    "description": "v.description COLLATE APP_NOCASE",
    "storage": "v.storage_location COLLATE APP_NOCASE",
}


def _sort_key(value: Any) -> str:
    """Stable case-insensitive sort with Russian 'ё' placed after 'е'."""
    return str(value or "").casefold().replace("ё", "е\u0001")


def _wildcard_match(value: Any, pattern: Any) -> int:
    """Unicode-aware wildcard match. '*' and '?' are supported."""
    value_text = str(value or "").casefold()
    pattern_text = str(pattern or "").casefold().strip()
    if not pattern_text:
        return 1
    if "*" not in pattern_text and "?" not in pattern_text:
        pattern_text = f"*{pattern_text}*"
    return int(fnmatch.fnmatchcase(value_text, pattern_text))


def display_date(iso_date: str | None) -> str:
    if not iso_date:
        return ""
    try:
        return datetime.strptime(iso_date, "%Y-%m-%d").strftime("%d.%m.%Y")
    except ValueError:
        return iso_date


def display_duration(seconds: int | None) -> str:
    if seconds is None:
        return ""
    total = max(0, int(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


class Database:
    """All catalogue data is kept in one portable SQLite file."""

    def __init__(self, base_dir: Path):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.base_dir / "catalog.db"
        self.conn = self._connect(self.path)
        self._initialize()

    @staticmethod
    def _connect(path: Path) -> sqlite3.Connection:
        connection = sqlite3.connect(str(path), timeout=15)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 15000")
        connection.execute("PRAGMA journal_mode = DELETE")
        connection.execute("PRAGMA synchronous = FULL")
        connection.create_collation(
            "APP_NOCASE",
            lambda left, right: (_sort_key(left) > _sort_key(right)) - (_sort_key(left) < _sort_key(right)),
        )
        connection.create_function("WILDCARD_MATCH", 2, _wildcard_match)
        connection.create_function("DATE_DISPLAY", 1, display_date)
        return connection

    def _initialize(self) -> None:
        with self.conn:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS app_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS videos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    shooting_date TEXT NOT NULL DEFAULT '',
                    title TEXT NOT NULL DEFAULT '',
                    address TEXT NOT NULL DEFAULT '',
                    event TEXT NOT NULL DEFAULT '',
                    duration_seconds INTEGER,
                    resolution TEXT NOT NULL DEFAULT '',
                    quality TEXT NOT NULL DEFAULT '',
                    storage_location TEXT NOT NULL DEFAULT '',
                    description TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS people (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL COLLATE APP_NOCASE UNIQUE,
                    about TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS video_people (
                    video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
                    person_id INTEGER NOT NULL REFERENCES people(id) ON DELETE CASCADE,
                    PRIMARY KEY (video_id, person_id)
                );

                CREATE TABLE IF NOT EXISTS resolutions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    value TEXT NOT NULL COLLATE APP_NOCASE UNIQUE,
                    is_default INTEGER NOT NULL DEFAULT 0
                );

                CREATE INDEX IF NOT EXISTS idx_videos_date ON videos(shooting_date);
                CREATE INDEX IF NOT EXISTS idx_videos_address ON videos(address);
                CREATE INDEX IF NOT EXISTS idx_videos_title ON videos(title);
                CREATE INDEX IF NOT EXISTS idx_video_people_person ON video_people(person_id);
                """
            )
            for resolution in DEFAULT_RESOLUTIONS:
                self.conn.execute(
                    "INSERT OR IGNORE INTO resolutions(value, is_default) VALUES (?, 1)",
                    (resolution,),
                )
            self.conn.execute(
                "INSERT OR REPLACE INTO app_meta(key, value) VALUES ('schema_version', ?)",
                (str(SCHEMA_VERSION),),
            )
            self.conn.execute(
                "INSERT OR IGNORE INTO app_meta(key, value) VALUES ('created_at', ?)",
                (datetime.now().isoformat(timespec="seconds"),),
            )
            self.conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def close(self) -> None:
        self.conn.close()

    def list_videos(
        self,
        filters: dict[str, str] | None = None,
        sort_key: str = "date",
        descending: bool = True,
    ) -> list[sqlite3.Row]:
        filters = filters or {}
        where: list[str] = []
        params: list[Any] = []

        if filters.get("date", "").strip():
            where.append("(WILDCARD_MATCH(DATE_DISPLAY(v.shooting_date), ?) OR WILDCARD_MATCH(v.shooting_date, ?))")
            params.extend((filters["date"].strip(), filters["date"].strip()))
        if filters.get("address", "").strip():
            where.append("(WILDCARD_MATCH(v.address, ?) OR WILDCARD_MATCH(v.storage_location, ?))")
            params.extend((filters["address"].strip(), filters["address"].strip()))
        if filters.get("title", "").strip():
            where.append("(WILDCARD_MATCH(v.title, ?) OR WILDCARD_MATCH(v.event, ?) OR WILDCARD_MATCH(v.description, ?))")
            params.extend((filters["title"].strip(), filters["title"].strip(), filters["title"].strip()))
        if filters.get("person", "").strip():
            where.append(
                "EXISTS (SELECT 1 FROM video_people vp2 "
                "JOIN people p2 ON p2.id = vp2.person_id "
                "WHERE vp2.video_id = v.id AND WILDCARD_MATCH(p2.name, ?))"
            )
            params.append(filters["person"].strip())

        clause = " WHERE " + " AND ".join(where) if where else ""
        order_expr = SORT_COLUMNS.get(sort_key, SORT_COLUMNS["date"])
        direction = "DESC" if descending else "ASC"
        if sort_key == "date":
            order_by = f"(v.shooting_date = '') ASC, {order_expr} {direction}, v.id DESC"
        elif sort_key == "duration":
            order_by = f"(v.duration_seconds IS NULL) ASC, {order_expr} {direction}, v.id DESC"
        else:
            order_by = f"{order_expr} {direction}, v.id DESC"

        sql = f"""
            SELECT v.*,
                   COALESCE(GROUP_CONCAT(p.name, ', '), '') AS participants
            FROM videos v
            LEFT JOIN video_people vp ON vp.video_id = v.id
            LEFT JOIN people p ON p.id = vp.person_id
            {clause}
            GROUP BY v.id
            ORDER BY {order_by}
        """
        return list(self.conn.execute(sql, params).fetchall())

    def get_video(self, video_id: int) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM videos WHERE id = ?", (video_id,)).fetchone()

    def get_video_people(self, video_id: int) -> set[int]:
        return {
            int(row[0])
            for row in self.conn.execute(
                "SELECT person_id FROM video_people WHERE video_id = ?", (video_id,)
            ).fetchall()
        }

    def save_video(self, data: dict[str, Any], person_ids: list[int], video_id: int | None = None) -> int:
        now = datetime.now().isoformat(timespec="seconds")
        fields = (
            data.get("shooting_date", ""),
            data.get("title", "").strip(),
            data.get("address", "").strip(),
            data.get("event", "").strip(),
            data.get("duration_seconds"),
            data.get("resolution", "").strip(),
            data.get("quality", "").strip(),
            data.get("storage_location", "").strip(),
            data.get("description", "").strip(),
        )
        with self.conn:
            if video_id is None:
                cursor = self.conn.execute(
                    """INSERT INTO videos(
                        shooting_date, title, address, event, duration_seconds,
                        resolution, quality, storage_location, description, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (*fields, now, now),
                )
                saved_id = int(cursor.lastrowid)
            else:
                self.conn.execute(
                    """UPDATE videos SET
                        shooting_date=?, title=?, address=?, event=?, duration_seconds=?,
                        resolution=?, quality=?, storage_location=?, description=?, updated_at=?
                        WHERE id=?""",
                    (*fields, now, video_id),
                )
                saved_id = int(video_id)
                self.conn.execute("DELETE FROM video_people WHERE video_id = ?", (saved_id,))
            for person_id in sorted(set(person_ids)):
                self.conn.execute(
                    "INSERT OR IGNORE INTO video_people(video_id, person_id) VALUES (?, ?)",
                    (saved_id, int(person_id)),
                )
        return saved_id

    def delete_video(self, video_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM videos WHERE id = ?", (video_id,))

    def list_people(self) -> list[sqlite3.Row]:
        return list(self.conn.execute("SELECT * FROM people ORDER BY name COLLATE APP_NOCASE"))

    def save_person(self, name: str, about: str, person_id: int | None = None) -> int:
        name = name.strip()
        if not name:
            raise ValueError("Укажите имя или обозначение персоны.")
        now = datetime.now().isoformat(timespec="seconds")
        with self.conn:
            if person_id is None:
                cursor = self.conn.execute(
                    "INSERT INTO people(name, about, created_at, updated_at) VALUES (?, ?, ?, ?)",
                    (name, about.strip(), now, now),
                )
                return int(cursor.lastrowid)
            self.conn.execute(
                "UPDATE people SET name=?, about=?, updated_at=? WHERE id=?",
                (name, about.strip(), now, int(person_id)),
            )
        return int(person_id)

    def delete_person(self, person_id: int) -> int:
        count = self.conn.execute(
            "SELECT COUNT(*) FROM video_people WHERE person_id = ?", (person_id,)
        ).fetchone()[0]
        with self.conn:
            self.conn.execute("DELETE FROM people WHERE id = ?", (person_id,))
        return int(count)

    def list_resolutions(self) -> list[sqlite3.Row]:
        return list(
            self.conn.execute(
                "SELECT * FROM resolutions ORDER BY value COLLATE APP_NOCASE"
            ).fetchall()
        )

    def add_resolution(self, value: str, is_default: bool = False) -> None:
        value = value.strip()
        if not value:
            return
        with self.conn:
            self.conn.execute(
                "INSERT OR IGNORE INTO resolutions(value, is_default) VALUES (?, ?)",
                (value, int(is_default)),
            )

    def ensure_resolution(self, value: str) -> None:
        if value.strip():
            self.add_resolution(value, False)

    def delete_resolution(self, resolution_id: int) -> tuple[bool, int]:
        row = self.conn.execute(
            "SELECT value, is_default FROM resolutions WHERE id = ?", (resolution_id,)
        ).fetchone()
        if not row:
            return False, 0
        if row["is_default"]:
            return False, 0
        used = int(
            self.conn.execute(
                "SELECT COUNT(*) FROM videos WHERE resolution = ?", (row["value"],)
            ).fetchone()[0]
        )
        if used:
            return False, used
        with self.conn:
            self.conn.execute("DELETE FROM resolutions WHERE id = ?", (resolution_id,))
        return True, 0

    def create_backup(self, backup_root: Path, label: str = "manual") -> Path:
        backup_root = Path(backup_root)
        backup_root.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        folder = backup_root / f"{stamp}_{label}"
        suffix = 1
        while folder.exists():
            folder = backup_root / f"{stamp}_{label}_{suffix}"
            suffix += 1
        folder.mkdir(parents=True)
        backup_path = folder / "catalog.db"
        target = sqlite3.connect(str(backup_path))
        try:
            self.conn.backup(target)
            target.create_collation(
                "APP_NOCASE",
                lambda left, right: (_sort_key(left) > _sort_key(right)) - (_sort_key(left) < _sort_key(right)),
            )
            result = target.execute("PRAGMA integrity_check").fetchone()[0]
            if result != "ok":
                raise sqlite3.DatabaseError(f"Backup integrity check failed: {result}")
        finally:
            target.close()
        info = [
            "CDRS Video Catalogue backup",
            f"Created: {datetime.now().isoformat(timespec='seconds')}",
            f"Database: {backup_path.name}",
            f"Schema version: {SCHEMA_VERSION}",
        ]
        (folder / "info.txt").write_text("\n".join(info) + "\n", encoding="utf-8")
        return folder

    @staticmethod
    def validate_backup(path: Path) -> None:
        path = Path(path)
        if not path.is_file():
            raise ValueError("Файл резервной копии не найден.")
        try:
            source = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
            source.create_collation(
                "APP_NOCASE",
                lambda left, right: (_sort_key(left) > _sort_key(right)) - (_sort_key(left) < _sort_key(right)),
            )
            try:
                integrity = source.execute("PRAGMA integrity_check").fetchone()[0]
                if integrity != "ok":
                    raise ValueError(f"Проверка целостности не пройдена: {integrity}")
                tables = {
                    row[0]
                    for row in source.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    ).fetchall()
                }
                required = {"videos", "people", "video_people", "resolutions", "app_meta"}
                if not required.issubset(tables):
                    raise ValueError("Это не файл базы данных CDRS или он неполный.")
                meta = source.execute(
                    "SELECT value FROM app_meta WHERE key='schema_version'"
                ).fetchone()
                if not meta or int(meta[0]) != SCHEMA_VERSION:
                    raise ValueError("Версия базы данных не поддерживается этой версией программы.")
            finally:
                source.close()
        except sqlite3.DatabaseError as exc:
            raise ValueError(f"Не удалось прочитать базу данных: {exc}") from exc

    def restore_backup(self, source_path: Path, backup_root: Path) -> Path:
        source_path = Path(source_path)
        self.validate_backup(source_path)
        safety_folder = self.create_backup(backup_root, "before-restore")
        temp_path = self.path.with_name("catalog.restore.tmp")
        source = sqlite3.connect(f"file:{source_path.resolve().as_posix()}?mode=ro", uri=True)
        target = sqlite3.connect(str(temp_path))
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()
        self.close()
        try:
            os.replace(str(temp_path), str(self.path))
        except Exception:
            self.conn = self._connect(self.path)
            raise
        self.conn = self._connect(self.path)
        return safety_folder

    def count_videos(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) FROM videos").fetchone()[0])
