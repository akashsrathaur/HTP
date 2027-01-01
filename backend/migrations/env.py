from alembic import context

from backend.app.database import engine
from backend.app.schema import metadata

db = engine()
try:
    with db.connect() as connection:
        context.configure(connection=connection, target_metadata=metadata, compare_server_default=True)
        with context.begin_transaction():
            context.run_migrations()
finally:
    db.dispose()
