from alembic import context

from vulntrace.store import database


with database().begin() as connection:
    context.configure(connection=connection)
    context.run_migrations()
