import os
from datetime import datetime, timezone

from sqlalchemy import JSON, Column, ForeignKey, Integer, MetaData, String, Table, create_engine

engine = create_engine(os.getenv("INVOICEGUARD_DATABASE_URL", "sqlite:///invoiceguard.db"))
metadata = MetaData()
workspaces = Table("workspaces", metadata, Column("id", String(80), primary_key=True),
                   Column("name", String(120), nullable=False))
accounts = Table("accounts", metadata, Column("email", String(254), primary_key=True),
                 Column("name", String(120), nullable=False),
                 Column("password_hash", String(350), nullable=False))
memberships = Table(
    "memberships", metadata,
    Column("email", ForeignKey("accounts.email"), primary_key=True),
    Column("workspace", ForeignKey("workspaces.id"), primary_key=True),
    Column("role", String(20), nullable=False),
)
sessions = Table(
    "sessions", metadata, Column("token_hash", String(64), primary_key=True),
    Column("email", ForeignKey("accounts.email"), nullable=False),
    Column("workspace", ForeignKey("workspaces.id"), nullable=False),
    Column("expires", Integer, nullable=False),
)
invoices = Table("invoices", metadata,
                 Column("workspace", ForeignKey("workspaces.id"), primary_key=True),
                 Column("id", String(80), primary_key=True), Column("data", JSON, nullable=False))
drafts = Table(
    "drafts", metadata, Column("workspace", ForeignKey("workspaces.id"), primary_key=True),
    Column("id", String(80), primary_key=True), Column("status", String(20), nullable=False),
    Column("data", JSON, nullable=False),
)
audit = Table("audit", metadata, Column("sequence", Integer, primary_key=True),
              Column("workspace", ForeignKey("workspaces.id"), nullable=False, index=True),
              Column("data", JSON, nullable=False))
settings = Table("settings", metadata, Column("workspace", ForeignKey("workspaces.id"), primary_key=True),
                 Column("data", JSON, nullable=False))

DEFAULT_SETTINGS = {
    "automaticReminders": False, "requireApproval": True, "reminderDays": 7,
    "tone": "Professional & friendly", "model": "Unconfigured", "schedule": "09:00",
    "timezone": "UTC", "notifyTelegram": False, "sessionTimeout": "30 minutes",
}


def timestamp():
    return datetime.now(timezone.utc).isoformat()
