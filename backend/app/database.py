
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "debugnex.db"


def get_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database():
    with get_connection() as connection:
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
                # Safely add diagnostic-location fields to existing databases.
        existing_columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(analyses)"
            ).fetchall()
        }

        new_columns = {
            "error_line": "INTEGER",
            "file_path": "TEXT",
            "source_context": "TEXT",
            "location_confidence": "INTEGER"
        }

        for column_name, column_type in new_columns.items():
            if column_name not in existing_columns:
                connection.execute(
                    f"ALTER TABLE analyses ADD COLUMN "
                    f"{column_name} {column_type}"
                )

        connection.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL DEFAULT 'New conversation',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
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

        connection.commit()



def save_analysis(project_name, result, original_content):
    with get_connection() as connection:
        cursor = connection.execute("""
            INSERT INTO analyses (
                project_name, language, error_type, severity,
                root_cause, explanation, suggested_fix,
                corrected_code, confidence, engine, original_content,
                error_line, file_path, source_context,
                location_confidence
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
            result.get("location_confidence")
        ))

        connection.commit()
        return cursor.lastrowid


def get_history(limit=50):
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT id, project_name, language, error_type,
                   severity, root_cause, confidence, engine, created_at
            FROM analyses
            ORDER BY id DESC
            LIMIT ?
        """, (limit,)).fetchall()

        return [dict(row) for row in rows]

def create_conversation(title="New conversation"):
    with get_connection() as connection:
        cursor = connection.execute("""
            INSERT INTO conversations (title)
            VALUES (?)
        """, (title,))
        connection.commit()
        return cursor.lastrowid


def save_chat_message(conversation_id, role, content):
    with get_connection() as connection:
        connection.execute("""
            INSERT INTO chat_messages (conversation_id, role, content)
            VALUES (?, ?, ?)
        """, (conversation_id, role, content))
        connection.commit()


def get_conversations():
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT c.id, c.title, c.created_at,
                   MAX(m.created_at) AS updated_at
            FROM conversations c
            LEFT JOIN chat_messages m
                ON m.conversation_id = c.id
            GROUP BY c.id
            ORDER BY COALESCE(MAX(m.created_at), c.created_at) DESC
        """).fetchall()
        return [dict(row) for row in rows]


def get_chat_messages(conversation_id):
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT id, role, content, created_at
            FROM chat_messages
            WHERE conversation_id = ?
            ORDER BY id ASC
        """, (conversation_id,)).fetchall()
        return [dict(row) for row in rows]
def delete_conversation(conversation_id):
    with get_connection() as connection:
        connection.execute("""
            DELETE FROM chat_messages
            WHERE conversation_id = ?
        """, (conversation_id,))

        cursor = connection.execute("""
            DELETE FROM conversations
            WHERE id = ?
        """, (conversation_id,))

        connection.commit()
        return cursor.rowcount > 0
def rename_conversation(conversation_id, new_title):
    with get_connection() as connection:
        cursor = connection.execute("""
            UPDATE conversations
            SET title = ?
            WHERE id = ?
        """, (new_title, conversation_id))

        connection.commit()
        return cursor.rowcount > 0
def get_analysis_by_id(analysis_id):
    with get_connection() as connection:
        row = connection.execute("""
            SELECT *
            FROM analyses
            WHERE id = ?
        """, (analysis_id,)).fetchone()

        return dict(row) if row else None
