import hashlib
import os
import secrets
import time
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, StringConstraints
from sqlalchemy import delete, insert, select, update
from sqlalchemy.engine import Connection

from dotenv import load_dotenv

load_dotenv()

from .database import (
    DEFAULT_SETTINGS, accounts, audit, drafts, engine, invoices,
    memberships, sessions, settings, timestamp, workspaces,
)
from . import delivery, reminders, vendors
from .reminders import lock_workspace

COOKIE = "invoiceguard_session"
SESSION_SECONDS = 1800
SECURE_COOKIE = os.getenv("INVOICEGUARD_INSECURE_LOCAL_COOKIE") != "1"
ORIGINS = {
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "INVOICEGUARD_FRONTEND_ORIGINS",
        "http://127.0.0.1:3000,http://127.0.0.1:5173,http://localhost:5173",
    ).split(",")
    if origin.strip()
}
if not ORIGINS or any(
    (url := urlsplit(origin)).scheme not in {"http", "https"}
    or not url.hostname or url.username or url.password or url.path or url.query or url.fragment
    for origin in ORIGINS
):
    raise RuntimeError("Configure exact browser origins for InvoiceGuard.")
hasher = PasswordHasher()
dummy_hash = hasher.hash(secrets.token_urlsafe(40))
app = FastAPI(title="InvoiceGuard API")


@app.exception_handler(RequestValidationError)
async def invalid_input(_request: Request, _error: RequestValidationError):
    return JSONResponse({"detail": "Invalid request fields"}, status_code=422)


@app.middleware("http")
async def secure_requests(request: Request, call_next):
    if request.method in {"POST", "PATCH", "PUT", "DELETE"} and request.headers.get("origin") not in ORIGINS:
        response = JSONResponse({"detail": "Invalid request origin"}, status_code=403)
    else:
        response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


app.add_middleware(
    CORSMiddleware, allow_origins=sorted(ORIGINS), allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH"], allow_headers=["Content-Type", "X-InvoiceGuard-Session"],
)


def connection():
    with engine.begin() as db:
        yield db


Database = Annotated[Connection, Depends(connection, scope="function")]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=254)]


class Login(BaseModel):
    email: ShortText
    workspace: ShortText
    password: Annotated[str, StringConstraints(min_length=1, max_length=1024)]


class DraftEdit(BaseModel):
    subject: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=254)]
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000)]


class Identity(BaseModel):
    email: str
    name: str
    workspace: str
    workspaceName: str
    role: Literal["admin", "reviewer", "viewer"]
    sessionScope: str


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def session_scope(token):
    return digest("workspace-view:" + token)


def identity_query():
    return select(
        accounts.c.email, accounts.c.name, memberships.c.workspace,
        workspaces.c.name.label("workspaceName"), memberships.c.role,
    ).select_from(
        memberships.join(accounts, accounts.c.email == memberships.c.email)
        .join(workspaces, workspaces.c.id == memberships.c.workspace)
    )


def current_identity(request: Request, db: Database) -> Identity:
    token = request.cookies.get(COOKIE)
    if token:
        row = db.execute(identity_query().join(
            sessions, (sessions.c.email == memberships.c.email)
            & (sessions.c.workspace == memberships.c.workspace),
        ).where(sessions.c.token_hash == digest(token), sessions.c.expires > int(time.time())))
        identity = row.mappings().first()
        if identity:
            scope = session_scope(token)
            supplied = request.headers.get("x-invoiceguard-session")
            if supplied is not None and supplied != scope:
                raise HTTPException(401, "The active session has changed")
            return Identity.model_validate({**identity, "sessionScope": scope})
    raise HTTPException(401, "Sign-in required")


Member = Annotated[Identity, Depends(current_identity)]


def reviewer(user: Member, request: Request) -> Identity:
    if user.role not in {"reviewer", "admin"}:
        raise HTTPException(403, "Reviewer permission required")
    if request.headers.get("x-invoiceguard-session") != user.sessionScope:
        raise HTTPException(401, "Refresh the workspace session")
    return user


Reviewer = Annotated[Identity, Depends(reviewer)]


def administrator(user: Reviewer) -> Identity:
    if user.role != "admin":
        raise HTTPException(403, "Administrator permission required")
    return user


Administrator = Annotated[Identity, Depends(administrator)]


def record_event(db, user, action, resource):
    db.execute(insert(audit).values(workspace=user.workspace, data={
        "id": str(uuid4()), "timestamp": timestamp(), "user": user.email,
        "action": action, "resource": resource, "result": "Success",
    }))


@app.post("/api/session", response_model=Identity)
def sign_in(form: Login, request: Request, response: Response, db: Database):
    email = form.email.lower()
    password_hash = db.scalar(select(accounts.c.password_hash).where(accounts.c.email == email))
    try:
        valid = hasher.verify(password_hash or dummy_hash, form.password)
    except VerificationError:
        valid = False
    identity = db.execute(identity_query().where(
        memberships.c.email == email, memberships.c.workspace == form.workspace,
    )).mappings().first()
    if not valid or not identity:
        raise HTTPException(401, "Invalid email, password, or workspace")
    previous = request.cookies.get(COOKIE)
    if previous:
        db.execute(delete(sessions).where(sessions.c.token_hash == digest(previous)))
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    db.execute(delete(sessions).where(sessions.c.expires <= now))
    db.execute(insert(sessions).values(
        token_hash=digest(token), email=email, workspace=form.workspace, expires=now + SESSION_SECONDS,
    ))
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
                        secure=SECURE_COOKIE, samesite="lax", path="/api")
    return Identity.model_validate({**identity, "sessionScope": session_scope(token)})


@app.get("/api/session", response_model=Identity)
def get_session(user: Member):
    return user


@app.post("/api/session/logout", status_code=204)
def sign_out(request: Request, response: Response, db: Database):
    token = request.cookies.get(COOKIE)
    if token:
        if request.headers.get("x-invoiceguard-session") != session_scope(token):
            raise HTTPException(401, "The active session has changed")
        db.execute(delete(sessions).where(sessions.c.token_hash == digest(token)))
    response.delete_cookie(COOKIE, path="/api", httponly=True, secure=SECURE_COOKIE, samesite="lax")


def records(db, table, workspace, order):
    return list(db.scalars(select(table.c.data).where(table.c.workspace == workspace).order_by(order)))


@app.get("/api/invoices")
def list_invoices(user: Member, db: Database):
    return records(db, invoices, user.workspace, invoices.c.id)


@app.post("/api/invoices/sync")
def sync_invoices(user: Administrator, db: Database):
    if not vendors.availability(user.workspace)["odoo"]:
        raise HTTPException(503, "Odoo is not configured for this workspace")
    started = timestamp()
    try:
        imported = vendors.fetch_odoo_invoices()
    except vendors.IntegrationError as error:
        raise HTTPException(502, str(error)) from error

    try:
        unavailable = reminders.sync_invoices(db, user.workspace, imported, started)
    except reminders.StaleSync as error:
        raise HTTPException(409, str(error)) from error
    record_event(db, user, f"Synced {len(imported)} Odoo invoices. {unavailable} became unavailable.", "Odoo ERP")
    return {"count": len(imported)}


@app.get("/api/invoices/{invoice_id}")
def get_invoice(invoice_id: str, user: Member, db: Database):
    record = db.scalar(select(invoices.c.data).where(
        invoices.c.workspace == user.workspace, invoices.c.id == invoice_id,
    ))
    if record is None:
        raise HTTPException(404, "Invoice not found")
    return record


@app.get("/api/reminders")
def list_reminders(user: Member, db: Database):
    return records(db, drafts, user.workspace, drafts.c.id)


@app.get("/api/audit-logs")
def list_audit(user: Member, db: Database):
    return records(db, audit, user.workspace, audit.c.sequence.desc())


@app.get("/api/settings")
def get_settings(user: Member, db: Database):
    return db.scalar(select(settings.c.data).where(settings.c.workspace == user.workspace)) or DEFAULT_SETTINGS


@app.get("/api/integrations")
def get_integrations(user: Member):
    configured = vendors.availability(user.workspace)
    return [
        {"name": "Odoo ERP", "connected": configured["odoo"]},
        {"name": "Google Gemini", "connected": configured["drafting"]},
        {"name": "Telegram Bot", "connected": False},
        {"name": "Mailpit", "connected": False},
    ]


@app.get("/api/dashboard")
def dashboard(user: Member, db: Database):
    queue = list_reminders(user, db)
    stored = list_invoices(user, db)
    return {
        "invoices": stored, "drafts": reminders.with_revisions(queue, stored),
        "audit": list_audit(user, db), "emails": reminders.email_records(queue), "settings": get_settings(user, db),
        "capabilities": {**vendors.availability(user.workspace), "email": delivery.email_mode(user.workspace)},
    }


class GenerateDrafts(BaseModel):
    invoiceId: ShortText | None = None


def draft_candidates(db, user, invoice_id):
    pending = {draft["invoiceId"] for draft in list_reminders(user, db) if draft["status"] == "Pending"}
    return sorted((
        invoice for invoice in list_invoices(user, db)
        if invoice.get("source") == "odoo" and invoice["status"] == "Overdue"
        and invoice["amount"] > 0 and invoice["id"] not in pending
        and (invoice_id is None or invoice_id == invoice["id"])
    ), key=lambda invoice: (-invoice["daysOverdue"], invoice["id"]))[:20]


@app.post("/api/reminders/generate")
def generate_drafts(form: GenerateDrafts, user: Reviewer, db: Database):
    if not vendors.availability(user.workspace)["drafting"]:
        raise HTTPException(503, "AI drafting is not configured for this workspace")
    if not draft_candidates(db, user, form.invoiceId):
        return {"count": 0}
    try:
        paragraph = vendors.generate_reminder_copy()
    except vendors.IntegrationError as error:
        raise HTTPException(502, str(error)) from error

    lock_workspace(db, user.workspace)
    candidates = draft_candidates(db, user, form.invoiceId)
    for invoice in candidates:
        identifier = str(uuid4())
        reference = " ".join(invoice["reference"].split())[:200]
        amount = invoice["amount"]
        due = invoice["dueDate"]
        db.execute(insert(drafts).values(workspace=user.workspace, id=identifier, status="Pending", data={
            "id": identifier, "invoiceId": invoice["id"], "subject": f"Payment reminder for {reference}",
            "body": f"Hello,\n\nInvoice {reference} was due on {due} and has an outstanding balance "
                    f"of {reminders.amount_label(invoice)}.\n\n{paragraph}\n\nThank you,\nFinance Team",
            "generatedAt": timestamp(), "status": "Pending", "source": "ai",
            "invoiceFacts": {
                "amount": amount, "currency": invoice.get("currency"), "dueDate": due,
                "reference": invoice["reference"],
            },
        }))
    if candidates:
        record_event(db, user, f"Generated {len(candidates)} AI reminder drafts", "Reminders")
    return {"count": len(candidates)}


def change_pending(reminder_id, user, db, *, status="Pending", edit=None):
    try:
        changed, _ = reminders.review(
            db, user.workspace, reminder_id, reviewer=user.name, actor=user.email, status=status,
            edit=edit.model_dump() if edit is not None else None,
        )
    except reminders.ReminderNotFound as error:
        raise HTTPException(404, str(error)) from error
    except reminders.ReminderConflict as error:
        raise HTTPException(409, str(error)) from error
    return changed


@app.patch("/api/reminders/{reminder_id}")
def edit_reminder(reminder_id: str, edit: DraftEdit, user: Reviewer, db: Database):
    return change_pending(reminder_id, user, db, edit=edit)


class Approval(BaseModel):
    revision: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    email: Literal["real", "test"]


@app.post("/api/reminders/{reminder_id}/approve")
def approve_reminder(reminder_id: str, user: Reviewer, db: Database, form: Approval | None = None):
    mode = delivery.email_mode(user.workspace)
    if mode is None:
        if form is not None:
            raise HTTPException(409, "Email delivery is not available for this workspace")
        return change_pending(reminder_id, user, db, status="Approved")
    # The reviewer must confirm the exact content and destination before anything is sent.
    if form is None or form.email != mode:
        raise HTTPException(409, "Confirm the message and its destination")
    try:
        # Uses its own transactions: the approval must be committed before the email goes out.
        return delivery.approve_and_send(
            engine, user.workspace, reminder_id, reviewer=user.name, actor=user.email, shown=form.revision,
        )["draft"]
    except reminders.ReminderNotFound as error:
        raise HTTPException(404, str(error)) from error
    except reminders.ReminderConflict as error:
        raise HTTPException(409, str(error)) from error


@app.post("/api/reminders/{reminder_id}/reject")
def reject_reminder(reminder_id: str, user: Reviewer, db: Database):
    return change_pending(reminder_id, user, db, status="Rejected")
