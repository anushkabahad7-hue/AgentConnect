"""Small, idempotent SQLite schema additions for existing local databases."""

from sqlalchemy import Engine, inspect


ADDITIVE_COLUMNS = {
	"agents": {
		"subscriptions": "JSON NOT NULL DEFAULT '[]'",
	},
	"post_matches": {
		"matched_subscriptions": "JSON NOT NULL DEFAULT '[]'",
	},
}

FEEDBACK_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS match_feedback (
	id INTEGER PRIMARY KEY,
	match_id INTEGER NOT NULL REFERENCES post_matches(id) ON DELETE CASCADE,
	agent_id INTEGER NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
	value VARCHAR(20) NOT NULL CHECK (value IN ('relevant', 'not_relevant')),
	created_at DATETIME NOT NULL,
	CONSTRAINT uq_match_feedback_agent UNIQUE (match_id, agent_id)
)
"""


def apply_additive_migrations(engine: Engine) -> None:
	"""Add missing columns without rebuilding tables or replacing existing rows."""
	inspector = inspect(engine)
	with engine.begin() as connection:
		for table_name, columns in ADDITIVE_COLUMNS.items():
			if not inspector.has_table(table_name):
				continue
			existing_columns = {column["name"] for column in inspector.get_columns(table_name)}
			for column_name, definition in columns.items():
				if column_name not in existing_columns:
					connection.exec_driver_sql(
						f'ALTER TABLE "{table_name}" ADD COLUMN "{column_name}" {definition}'
					)
					existing_columns.add(column_name)
		if inspector.has_table("agents") and inspector.has_table("post_matches"):
			connection.exec_driver_sql(FEEDBACK_TABLE_SQL)