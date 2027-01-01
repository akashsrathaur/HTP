"""Two independently assigned risk reviewers for disposable scenarios."""

from sqlalchemy import select

from backend.app import admin, organization
from backend.app.schema import proposals
from backend.database_tests.test_postgres import add


def reviewers(tx):
    pair = [add(tx, "users", status="active") for _ in range(2)]
    for user in pair:
        organization.designate(tx, user, "risk")
    return pair


def propose(tx, actor, ticket):
    admin.change(tx, actor, "clear_device", str(ticket))
    return str(tx.scalar(select(proposals.c.id).where(proposals.c.target == ticket)))
