import os
from fastapi import BackgroundTasks, Query, WebSocket
from live import access, stream, bus, notify
from metrics import report
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError
from typing import Literal
from database import open_database, run
from retrieval import add, index, search, respond, extract

DB = os.getenv("DATABASE_URL") or "sqlite:///" + os.getenv("RESOLVE_DB", "resolve.db")


@asynccontextmanager
async def lifespan(app):
    global engine
    engine = open_database(DB)
    with engine.begin() as db:
        for row in run(
            db,
            "SELECT * FROM articles WHERE NOT EXISTS (SELECT 1 FROM chunks WHERE article=articles.id)",
        ).all():
            index(db, row.id, row.title, row.body)
    async with bus():
        yield
    engine.dispose()


def seed(db, org):
    for title, body in [
        (
            "Reset your password",
            "Select Forgot password on the sign-in page. Follow the email link within 30 minutes.",
        ),
        (
            "Download an invoice",
            "Open Settings → Billing → Invoices. Select a month and click Download PDF.",
        ),
        (
            "Invite team members",
            "Go to Settings → Team and choose Invite. Enter the new member’s email and select a role.",
        ),
    ]:
        add(db, org, title, body)
    for name, question, status, reply in [
        (
            "Maya Patel",
            "Can I change the owner of our workspace?",
            "Resolved",
            "Yes, contact your workspace administrator.",
        ),
        ("Theo Martin", "My invitation link has expired", "In progress", ""),
        ("Ava Bennett", "Unable to export last month’s report", "Open", ""),
        ("Leo Chen", "How do I merge two workspaces?", "Open", ""),
    ]:
        run(
            db,
            "INSERT INTO tickets(org,name,question,status,reply) VALUES(:o,:n,:q,:s,:r)",
            o=org,
            n=name,
            q=question,
            s=status,
            r=reply,
        )


app = FastAPI(title="ResolveAI", lifespan=lifespan)


class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


class Question(Input):
    question: str = Field(min_length=1, max_length=800)


class Ticket(Question):
    name: str = Field(min_length=1, max_length=80)


class Update(Input):
    status: Literal["Open", "In progress", "Resolved"]
    reply: str = Field(max_length=3000)


class Article(Input):
    title: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=6000)


import secrets
import time
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, Request, Response

hasher = PasswordHasher()
secret = os.environ.get("RESOLVE_SECRET") or secrets.token_hex(32)


class Credentials(BaseModel):
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=10, max_length=128)


class Registration(Credentials):
    name: str = Field(max_length=80, pattern=r"\S")

    organization: str | None = Field(default=None, max_length=80)
    invite: str | None = Field(default=None, max_length=64)


def session(db, uid, response):
    sid = secrets.token_hex(24)
    expiry = int(time.time()) + 3600
    run(db, "DELETE FROM sessions WHERE expires<=:now", now=int(time.time()))
    run(
        db,
        "INSERT INTO sessions VALUES(:sid,:uid,:expiry)",
        sid=sid,
        uid=uid,
        expiry=expiry,
    )
    token = jwt.encode({"jti": sid, "exp": expiry}, secret, algorithm="HS256")
    response.set_cookie(
        "resolve",
        token,
        max_age=3600,
        httponly=True,
        samesite="strict",
        secure=os.getenv("RESOLVE_HTTPS") == "1",
    )
    return {"ok": True}


@app.post("/api/register", status_code=201)
def register(data: Registration, response: Response):
    digest = hasher.hash(data.password)
    name = (data.organization or "").strip()
    if bool(name) == bool(data.invite):
        raise HTTPException(422, "Enter either a new workspace name or a join code")
    with engine.begin() as db:
        if name:
            org = run(
                db,
                "INSERT INTO organizations(name,invite) VALUES (:name,:code) RETURNING id",
                name=name,
                code=secrets.token_urlsafe(18),
            ).scalar_one()
            role = "admin"
        else:
            org = run(
                db,
                "SELECT id FROM organizations WHERE invite=:code",
                code=data.invite.strip(),
            ).scalar()
            if not org:
                raise HTTPException(403, "Invalid join code")
            role = "customer"
        try:
            uid = run(
                db,
                "INSERT INTO users(email,name,digest,role,org) VALUES(:email,:name,:digest,:role,:org) RETURNING id",
                email=data.email.lower(),
                name=data.name.strip(),
                digest=digest,
                role=role,
                org=org,
            ).scalar_one()
        except IntegrityError:
            raise HTTPException(409, "Email already registered")
        if name:
            seed(db, org)
        return session(db, uid, response)


@app.post("/api/login")
def login(data: Credentials, response: Response):
    with engine.begin() as db:
        row = (
            run(db, "SELECT * FROM users WHERE email=:email", email=data.email.lower())
            .mappings()
            .first()
        )
        try:
            if not row or not hasher.verify(row["digest"], data.password):
                raise HTTPException(401, "Invalid email or password")
        except VerificationError:
            raise HTTPException(401, "Invalid email or password")
        return session(db, row["id"], response)


def current(request: Request):
    try:
        sid = jwt.decode(
            request.cookies.get("resolve", ""),
            secret,
            algorithms=["HS256"],
            options={"require": ["exp", "jti"]},
        )["jti"]
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Sign in required")
    with engine.begin() as db:
        row = (
            run(
                db,
                """SELECT u.id,u.name,email,role,org,o.name AS organization,
          CASE WHEN role='admin' THEN o.invite END AS invite
          FROM users u JOIN sessions s ON u.id=s.uid JOIN organizations o ON u.org=o.id
          WHERE sid=:sid AND expires>:now""",
                sid=sid,
                now=int(time.time()),
            )
            .mappings()
            .first()
        )
        if not row:
            raise HTTPException(401, "Sign in required")
        request.state.sid = sid
        return dict(row)


def staff(user=Depends(current)):
    if user["role"] == "customer":
        raise HTTPException(403, "Staff only")
    return user


def admin(user=Depends(staff)):
    if user["role"] != "admin":
        raise HTTPException(403, "Admin only")
    return user


@app.get("/api/me")
def me(user=Depends(current)):
    return user


@app.post("/api/logout")
def logout(request: Request, response: Response, user=Depends(current)):
    with engine.begin() as db:
        run(db, "DELETE FROM sessions WHERE sid=:sid", sid=request.state.sid)
    response.delete_cookie("resolve")
    return {"ok": True}


class Role(BaseModel):
    role: Literal["agent", "customer"]


@app.patch("/api/users/{uid}")
def change_role(uid: int, change: Role, user=Depends(admin)):
    with engine.begin() as db:
        if not run(
            db,
            "UPDATE users SET role=:role WHERE id=:id AND org=:org AND role!='admin'",
            role=change.role,
            id=uid,
            org=user["org"],
        ).rowcount:
            raise HTTPException(404, "Member not found")
    return {"ok": True}


@app.get("/api/workspace")
def workspace(user=Depends(current)):
    with engine.begin() as db:

        def rows(sql, **args):
            return [dict(r) for r in run(db, sql, org=user["org"], **args).mappings()]

        return {
            "tickets": rows(
                "SELECT t.*,(SELECT COUNT(*) FROM messages WHERE ticket=t.id AND seen=0 AND agent=:opposite) AS unread FROM tickets t WHERE org=:org AND (owner=:uid OR :staff) ORDER BY id DESC",
                opposite=int(user["role"] == "customer"),
                uid=user["id"],
                staff=user["role"] != "customer",
            ),
            "articles": rows("SELECT * FROM articles WHERE org=:org ORDER BY id DESC"),
            "members": (
                rows("SELECT id,email,role FROM users WHERE org=:org AND role!='admin'")
                if user["role"] == "admin"
                else []
            ),
        }


@app.post("/api/articles", status_code=201)
def publish(article: Article, user=Depends(admin)):
    with engine.begin() as db:
        return add(db, user["org"], article.title, article.body)


@app.post("/api/documents", status_code=201)
def upload(file: UploadFile, user=Depends(admin)):
    title = (file.filename or "document").split("/")[-1]
    body = extract(title, file.file.read(5000001))
    with engine.begin() as db:
        return add(db, user["org"], title[:160], body)


@app.post("/api/articles/{aid}/reindex")
def rebuild(aid: int, user=Depends(admin)):
    with engine.begin() as db:
        row = run(
            db,
            "SELECT title,body FROM articles WHERE id=:aid AND org=:org",
            aid=aid,
            org=user["org"],
        ).first()
        if not row:
            raise HTTPException(404, "Document not found")
        index(db, aid, row.title, row.body)
    return {"ok": True}


@app.delete("/api/articles/{aid}")
def remove(aid: int, user=Depends(admin)):
    with engine.begin() as db:
        if not run(
            db,
            "DELETE FROM articles WHERE id=:aid AND org=:org",
            aid=aid,
            org=user["org"],
        ).rowcount:
            raise HTTPException(404, "Document not found")
    return {"ok": True}


@app.post("/api/tickets", status_code=201)
def escalate(ticket: Ticket, tasks: BackgroundTasks, user=Depends(current)):
    with engine.begin() as db:
        result = {
            "id": run(
                db,
                "INSERT INTO tickets(org,name,question,owner) VALUES(:org,:name,:q,:uid) RETURNING id",
                org=user["org"],
                name=user["name"] if user["role"] == "customer" else ticket.name,
                q=ticket.question,
                uid=user["id"],
            ).scalar_one()
        }

    tasks.add_task(notify, user["org"], result["id"])
    return result


@app.patch("/api/tickets/{number}")
def update(number: int, change: Update, tasks: BackgroundTasks, user=Depends(staff)):
    with engine.begin() as db:
        if not run(
            db,
            "UPDATE tickets SET status=:s,reply=CASE WHEN :r='' THEN reply ELSE :r END,resolved_at=CASE WHEN :s='Resolved' THEN COALESCE(resolved_at,CURRENT_TIMESTAMP) END,resolver=CASE WHEN :s='Resolved' THEN COALESCE(resolver,:uid) END,rating=CASE WHEN :s='Resolved' THEN rating END WHERE id=:n AND org=:org",
            s=change.status,
            uid=user["id"],
            r=change.reply,
            n=number,
            org=user["org"],
        ).rowcount:
            raise HTTPException(404, "Ticket not found")
        if change.reply:
            record(db, user, number, change.reply)
    tasks.add_task(notify, user["org"], number)
    return {"id": number}


class FollowUp(Question):
    previous: str = Field(default="", max_length=800)


@app.post("/api/ask")
def ask(request: FollowUp, user=Depends(current)):
    query = request.question
    if request.previous:
        query = f"{query} (Previous question: {request.previous[:300]})"
    with engine.begin() as db:
        hits = search(db, user["org"], query)
    answer = respond(query, hits)
    with engine.begin() as db:
        answer["qid"] = run(
            db,
            "INSERT INTO questions(org,uid,question,mode,tokens) VALUES(:o,:u,:q,:m,:t) RETURNING id",
            o=user["org"],
            u=user["id"],
            q=request.question,
            m=answer.get("mode", "Unanswered"),
            t=answer.get("tokens", 0),
        ).scalar_one()
    return answer


@app.websocket("/api/live")
async def websocket(ws: WebSocket):
    await stream(ws, engine, current)


class Message(Input):
    body: str = Field(min_length=1, max_length=3000)


def record(db, user, number, body):
    run(
        db,
        "INSERT INTO messages(ticket,sender,agent,body) VALUES(:t,:u,:a,:b)",
        t=number,
        u=user["id"],
        a=int(user["role"] != "customer"),
        b=body,
    )


@app.get("/api/tickets/{number}/chat")
def chat(number: int, user=Depends(current)):
    with engine.begin() as db:
        t = access(db, user, number)
        rows = (
            run(
                db,
                """SELECT m.*,u.name FROM messages m JOIN users u ON u.id=m.sender
         WHERE ticket=:n ORDER BY m.id""",
                n=number,
            )
            .mappings()
            .all()
        )
        return dict(ticket=dict(t), messages=[dict(r) for r in rows])


@app.post("/api/tickets/{number}/read")
def read(
    number: int,
    tasks: BackgroundTasks,
    through: int = 2147483647,
    user=Depends(current),
):
    with engine.begin() as db:
        access(db, user, number)
        if run(
            db,
            "UPDATE messages SET seen=1 WHERE ticket=:n AND agent=:a AND seen=0 AND id<=:through",
            through=through,
            n=number,
            a=int(user["role"] == "customer"),
        ).rowcount:
            tasks.add_task(notify, user["org"], number, "read")
    return {"ok": True}


@app.post("/api/tickets/{number}/chat")
def send(number: int, message: Message, tasks: BackgroundTasks, user=Depends(current)):
    with engine.begin() as db:
        access(db, user, number)
        record(db, user, number, message.body)
        if user["role"] == "customer":
            run(
                db,
                "UPDATE tickets SET status='Open',resolved_at=NULL,resolver=NULL,rating=NULL WHERE id=:n AND status='Resolved'",
                n=number,
            )
    tasks.add_task(notify, user["org"], number, "message", user["id"])
    return {"ok": True}


@app.post("/api/tickets/{number}/rating")
def rate(number: int, score: int = Query(ge=1, le=5), user=Depends(current)):
    with engine.begin() as db:
        t = access(db, user, number)
        if t["status"] != "Resolved" or user["role"] != "customer":
            raise HTTPException(403, "Resolved customer tickets only")
        run(db, "UPDATE tickets SET rating=:score WHERE id=:n", score=score, n=number)
    return {"ok": True}


@app.post("/api/feedback/{qid}")
def feedback(qid: int, helpful: bool, user=Depends(current)):
    with engine.begin() as db:
        if not run(
            db,
            "UPDATE questions SET helpful=:h WHERE id=:q AND uid=:u AND org=:o",
            h=int(helpful),
            q=qid,
            u=user["id"],
            o=user["org"],
        ).rowcount:
            raise HTTPException(404, "Question not found")
    return {"ok": True}


@app.get("/api/analytics")
def analytics(days: int = Query(default=7, ge=1, le=90), user=Depends(staff)):
    with engine.begin() as db:
        return report(db, user["org"], days)


@app.get("/healthz", include_in_schema=False)
def health():
    from redis import Redis
    from redis.exceptions import RedisError
    from sqlalchemy.exc import SQLAlchemyError
    try:
        with engine.connect() as db:
            run(db, "SELECT 1 FROM organizations LIMIT 1")
        if os.getenv("REDIS_URL"):
            with Redis.from_url(os.environ["REDIS_URL"],socket_connect_timeout=2,socket_timeout=2) as cache:
                cache.ping()
    except (SQLAlchemyError, RedisError):
        raise HTTPException(503, "Dependency unavailable")
    return {"status": "ok"}


app.mount("/", StaticFiles(directory="dist", html=True))
