import argparse
import getpass
from uuid import uuid4

from sqlalchemy import insert, select, update

from .database import accounts, drafts, engine, invoices, memberships, metadata, timestamp, workspaces
from .main import hasher


def provision(args):
    password = getpass.getpass("Password (at least 12 characters): ")
    if len(password) < 12 or password != getpass.getpass("Confirm password: "):
        raise SystemExit("Password validation failed.")
    email = args.email.strip().lower()
    with engine.begin() as db:
        if not db.scalar(select(workspaces.c.id).where(workspaces.c.id == args.workspace)):
            db.execute(insert(workspaces).values(id=args.workspace, name=args.workspace_name))
        if db.scalar(select(accounts.c.email).where(accounts.c.email == email)):
            try:
                valid = hasher.verify(db.scalar(select(accounts.c.password_hash)
                                                .where(accounts.c.email == email)), password)
            except Exception:
                valid = False
            if not valid:
                raise SystemExit("Use the existing account password to add a workspace membership.")
        else:
            db.execute(insert(accounts).values(email=email, name=args.name, password_hash=hasher.hash(password)))
        scope = (memberships.c.email == email, memberships.c.workspace == args.workspace)
        if db.scalar(select(memberships.c.role).where(*scope)):
            db.execute(update(memberships).where(*scope).values(role=args.role))
        else:
            db.execute(insert(memberships).values(email=email, workspace=args.workspace, role=args.role))


def seed(workspace):
    invoice_id = "SAMPLE-001"
    with engine.begin() as db:
        if not db.scalar(select(workspaces.c.id).where(workspaces.c.id == workspace)):
            raise SystemExit("Create the workspace before seeding sample records.")
        if db.scalar(select(invoices.c.id).where(invoices.c.workspace == workspace, invoices.c.id == invoice_id)):
            return
        db.execute(insert(invoices).values(workspace=workspace, id=invoice_id, data={
            "id": invoice_id, "customer": "Example Finance", "email": "finance@example.test",
            "initials": "EF", "tone": "blue", "invoiceDate": "2026-10-01",
            "dueDate": "2026-10-31", "amount": 1200, "daysOverdue": 30, "status": "Overdue",
        }))
        draft_id = str(uuid4())
        db.execute(insert(drafts).values(workspace=workspace, id=draft_id, status="Pending", data={
            "id": draft_id, "invoiceId": invoice_id, "subject": "Payment reminder for SAMPLE-001",
            "body": "Can you confirm the expected payment date for this sample invoice?",
            "generatedAt": timestamp(), "status": "Pending",
        }))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init")
    account = commands.add_parser("account")
    for field in ("email", "workspace", "workspace-name", "name"):
        account.add_argument("--" + field, required=True)
    account.add_argument("--role", required=True, choices=["admin", "reviewer", "viewer"])
    sample = commands.add_parser("seed")
    sample.add_argument("workspace")
    args = parser.parse_args()
    metadata.create_all(engine)
    if args.command == "account":
        provision(args)
    elif args.command == "seed":
        seed(args.workspace)
