
import os
import re
import sqlite3
from pathlib import Path
from urllib.parse import urlparse

import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv


BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")

DEFAULT_DB_PATH = BACKEND_DIR / "debugnex.db"
DB_PATH = Path(
    os.getenv("DEBUGNEX_DB_PATH", str(DEFAULT_DB_PATH))
).expanduser()

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

# Expose a database-independent integrity exception.
IntegrityError = (
    sqlite3.IntegrityError,
    psycopg.IntegrityError,
)


class SQLiteConnection:
    """Ensure SQLite connections close after each database operation."""

    def __init__(self, connection):
        self.connection = connection

    def execute(self, query, parameters=()):
        return self.connection.execute(query, parameters)

    def commit(self):
        self.connection.commit()

    def close(self):
        self.connection.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            if exc_type is None:
                self.connection.commit()
            else:
                self.connection.rollback()
        finally:
            self.connection.close()
        return False

def _convert_qmark_placeholders(query):
    """Convert qmark placeholders while preserving quoted SQL text."""
    result = []
    single_quote = False
    double_quote = False
    index = 0

    while index < len(query):
        char = query[index]

        if char == "'" and not double_quote:
            result.append(char)
            if single_quote and index + 1 < len(query) and query[index + 1] == "'":
                result.append("'")
                index += 2
                continue
            single_quote = not single_quote

        elif char == '"' and not single_quote:
            result.append(char)
            if double_quote and index + 1 < len(query) and query[index + 1] == '"':
                result.append('"')
                index += 2
                continue
            double_quote = not double_quote

        elif char == "?" and not single_quote and not double_quote:
            result.append("%s")

        else:
            result.append(char)

        index += 1

    return "".join(result)


class PostgreSQLConnection:
    """Small compatibility layer for existing qmark SQL queries."""

    def __init__(self, connection):
        self.connection = connection

    def execute(self, query, parameters=()):
        # Convert only actual SQL placeholders, not question marks in quoted text.
        query = _convert_qmark_placeholders(query)
        return self.connection.execute(query, parameters)

    def commit(self):
        self.connection.commit()

    def close(self):
        self.connection.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.connection.__exit__(exc_type, exc_value, traceback)


def get_connection():
    if DATABASE_URL:
        url = DATABASE_URL

        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://"):]

        connection = psycopg.connect(
            url,
            row_factory=dict_row,
        )
        return PostgreSQLConnection(connection)

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return SQLiteConnection(connection)


def _sqlite_columns(connection, table_name):
    return {
        row["name"]
        for row in connection.execute(
            f"PRAGMA table_info({table_name})"
        ).fetchall()
    }


def _postgres_columns(connection, table_name):
    rows = connection.execute(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = current_schema()
          AND table_name = ?
        """,
        (table_name,),
    ).fetchall()
    return {row["column_name"] for row in rows}


def _initialize_sqlite(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS analyses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_name TEXT NOT NULL,
            language TEXT NOT NULL,
            error_type TEXT NOT NULL,
            severity TEXT NOT NULL,
            root_cause TEXT NOT NULL,
            explanation TEXT NOT NULL,
            suggested_fix TEXT NOT NULL,
            corrected_code TEXT,
            confidence INTEGER NOT NULL,
            engine TEXT NOT NULL,
            original_content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL DEFAULT 'New conversation',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    for table_name, columns in {
        "analyses": {
            "error_line": "INTEGER",
            "file_path": "TEXT",
            "source_context": "TEXT",
            "location_confidence": "INTEGER",
            "user_id": "INTEGER",
        },
        "conversations": {
            "user_id": "INTEGER",
        },
    }.items():
        existing = _sqlite_columns(connection, table_name)

        for column, column_type in columns.items():
            if column not in existing:
                connection.execute(
                    f"ALTER TABLE {table_name} "
                    f"ADD COLUMN {column} {column_type}"
                )

    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_analyses_user_id
        ON analyses(user_id)
    """)

    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_conversations_user_id
        ON conversations(user_id)
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS chat_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (conversation_id)
                REFERENCES conversations(id) ON DELETE CASCADE
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS password_reset_otps (
            email TEXT PRIMARY KEY,
            otp_hash TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """)


def _initialize_postgres(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id BIGSERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS analyses (
            id BIGSERIAL PRIMARY KEY,
            project_name TEXT NOT NULL,
            language TEXT NOT NULL,
            error_type TEXT NOT NULL,
            severity TEXT NOT NULL,
            root_cause TEXT NOT NULL,
            explanation TEXT NOT NULL,
            suggested_fix TEXT NOT NULL,
            corrected_code TEXT,
            confidence INTEGER NOT NULL,
            engine TEXT NOT NULL,
            original_content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id BIGSERIAL PRIMARY KEY,
            title TEXT NOT NULL DEFAULT 'New conversation',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            user_id BIGINT
        )
    """)

    for column, column_type in {
        "error_line": "INTEGER",
        "file_path": "TEXT",
        "source_context": "TEXT",
        "location_confidence": "INTEGER",
        "user_id": "BIGINT",
    }.items():
        connection.execute(
            f"ALTER TABLE analyses ADD COLUMN IF NOT EXISTS "
            f"{column} {column_type}"
        )

    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_analyses_user_id
        ON analyses(user_id)
    """)

    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_conversations_user_id
        ON conversations(user_id)
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS chat_messages (
            id BIGSERIAL PRIMARY KEY,
            conversation_id BIGINT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (conversation_id)
                REFERENCES conversations(id) ON DELETE CASCADE
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS password_reset_otps (
            email TEXT PRIMARY KEY,
            otp_hash TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """)


def initialize_database():
    with get_connection() as connection:
        if DATABASE_URL:
            _initialize_postgres(connection)
        else:
            _initialize_sqlite(connection)


def _insert_and_get_id(connection, query, parameters):
    cursor = connection.execute(
        query.rstrip().rstrip(";") + " RETURNING id",
        parameters,
    )
    row = cursor.fetchone()
    return row["id"]


def save_analysis(project_name, result, original_content, user_id):
    with get_connection() as connection:
        return _insert_and_get_id(connection, """
            INSERT INTO analyses (
                project_name, language, error_type, severity,
                root_cause, explanation, suggested_fix,
                corrected_code, confidence, engine, original_content,
                error_line, file_path, source_context,
                location_confidence, user_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            project_name,
            result["language"],
            result["error_type"],
            result["severity"],
            result["root_cause"],
            result["explanation"],
            result["suggested_fix"],
            result.get("corrected_code"),
            result["confidence"],
            result["engine"],
            original_content,
            result.get("error_line"),
            result.get("file_path"),
            result.get("source_context"),
            result.get("location_confidence"),
            user_id,
        ))


def get_history(user_id, limit=50):
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT id, project_name, language, error_type,
                   severity, root_cause, confidence, engine, created_at
            FROM analyses
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT ?
        """, (user_id, limit)).fetchall()
        return [dict(row) for row in rows]


def create_conversation(user_id, title="New conversation"):
    with get_connection() as connection:
        return _insert_and_get_id(connection, """
            INSERT INTO conversations (title, user_id)
            VALUES (?, ?)
        """, (title, user_id))


def save_chat_message(conversation_id, role, content, user_id):
    with get_connection() as connection:
        cursor = connection.execute("""
            INSERT INTO chat_messages (conversation_id, role, content)
            SELECT id, ?, ?
            FROM conversations
            WHERE id = ? AND user_id = ?
        """, (role, content, conversation_id, user_id))
        return cursor.rowcount > 0


def get_conversations(user_id):
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT c.id, c.title, c.created_at,
                   MAX(m.created_at) AS updated_at
            FROM conversations c
            LEFT JOIN chat_messages m
                ON m.conversation_id = c.id
            WHERE c.user_id = ?
            GROUP BY c.id
            ORDER BY COALESCE(MAX(m.created_at), c.created_at) DESC
        """, (user_id,)).fetchall()
        return [dict(row) for row in rows]


def get_chat_messages(conversation_id, user_id):
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT m.id, m.role, m.content, m.created_at
            FROM chat_messages m
            INNER JOIN conversations c
                ON c.id = m.conversation_id
            WHERE c.id = ? AND c.user_id = ?
            ORDER BY m.id ASC
        """, (conversation_id, user_id)).fetchall()
        return [dict(row) for row in rows]


def delete_conversation(conversation_id, user_id):
    with get_connection() as connection:
        connection.execute("""
            DELETE FROM chat_messages
            WHERE conversation_id = ?
              AND conversation_id IN (
                  SELECT id FROM conversations WHERE user_id = ?
              )
        """, (conversation_id, user_id))

        cursor = connection.execute("""
            DELETE FROM conversations
            WHERE id = ? AND user_id = ?
        """, (conversation_id, user_id))
        return cursor.rowcount > 0


def rename_conversation(conversation_id, new_title, user_id):
    with get_connection() as connection:
        cursor = connection.execute("""
            UPDATE conversations
            SET title = ?
            WHERE id = ? AND user_id = ?
        """, (new_title, conversation_id, user_id))
        return cursor.rowcount > 0


def get_analysis_by_id(analysis_id, user_id):
    with get_connection() as connection:
        row = connection.execute("""
            SELECT *
            FROM analyses
            WHERE id = ? AND user_id = ?
        """, (analysis_id, user_id)).fetchone()
        return dict(row) if row else None


def create_user(name, email, password_hash):
    with get_connection() as connection:
        return _insert_and_get_id(connection, """
            INSERT INTO users (name, email, password_hash)
            VALUES (?, ?, ?)
        """, (name.strip(), email.lower().strip(), password_hash))


def get_user_by_email(email):
    with get_connection() as connection:
        row = connection.execute("""
            SELECT id, name, email, password_hash
            FROM users
            WHERE email = ?
        """, (email.lower().strip(),)).fetchone()
        return dict(row) if row else None


def get_user_by_id(user_id):
    with get_connection() as connection:
        row = connection.execute("""
            SELECT id, name, email
            FROM users
            WHERE id = ?
        """, (user_id,)).fetchone()
        return dict(row) if row else None



def save_password_reset_otp(email, otp_hash, expires_at, created_at):
    with get_connection() as connection:
        connection.execute("""
            INSERT INTO password_reset_otps (
                email, otp_hash, expires_at, attempts, created_at
            ) VALUES (?, ?, ?, 0, ?)
            ON CONFLICT(email) DO UPDATE SET
                otp_hash = excluded.otp_hash,
                expires_at = excluded.expires_at,
                attempts = 0,
                created_at = excluded.created_at
        """, (email.lower().strip(), otp_hash, expires_at, created_at))


def get_password_reset_otp(email):
    with get_connection() as connection:
        row = connection.execute("""
            SELECT email, otp_hash, expires_at, attempts, created_at
            FROM password_reset_otps
            WHERE email = ?
        """, (email.lower().strip(),)).fetchone()
        return dict(row) if row else None


def increment_password_reset_attempts(email):
    with get_connection() as connection:
        connection.execute("""
            UPDATE password_reset_otps
            SET attempts = attempts + 1
            WHERE email = ?
        """, (email.lower().strip(),))


def delete_password_reset_otp(email):
    with get_connection() as connection:
        connection.execute("""
            DELETE FROM password_reset_otps
            WHERE email = ?
        """, (email.lower().strip(),))


def update_user_password(email, password_hash):
    with get_connection() as connection:
        cursor = connection.execute("""
            UPDATE users
            SET password_hash = ?
            WHERE email = ?
        """, (password_hash, email.lower().strip()))
        return cursor.rowcount > 0
