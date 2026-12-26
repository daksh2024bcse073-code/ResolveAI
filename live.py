"""Redis carries change notifications only. Clients fetch content with fresh authorization."""

import asyncio, json, os
from contextlib import asynccontextmanager
from urllib.parse import urlsplit
from fastapi import HTTPException, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool
from redis.asyncio import Redis
from redis.exceptions import RedisError
from database import run

channel = "resolve:activity"
queues = set()
broker = None


def deliver(event):
    for queue in tuple(queues):
        if not queue.full():
            queue.put_nowait(event)


async def listen(pub):
    async for event in pub.listen():
        if event["type"] == "message":
            deliver(json.loads(event["data"]))


@asynccontextmanager
async def bus():
    global broker
    if not os.getenv("REDIS_URL"):
        yield
        return
    async with Redis.from_url(
        os.environ["REDIS_URL"]
    ) as client, client.pubsub() as pub:
        await pub.subscribe(channel)
        broker = client
        task = asyncio.create_task(listen(pub))
        try:
            yield
        finally:
            broker = None
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


async def notify(org, ticket, kind="change", sender=0):
    event = [org, ticket, kind, sender]
    if broker:
        try:
            await broker.publish(channel, json.dumps(event))
            return
        except RedisError:
            pass
    deliver(event)


def access(db, user, number):
    row = (
        run(
            db,
            """SELECT * FROM tickets WHERE id=:n AND org=:o AND
    (owner=:u OR :staff)""",
            n=number,
            o=user["org"],
            u=user["id"],
            staff=user["role"] != "customer",
        )
        .mappings()
        .first()
    )
    if not row:
        raise HTTPException(404, "Ticket not found")
    return row


async def stream(ws, engine, current):
    origin = ws.headers.get("origin")
    if origin and urlsplit(origin).netloc != ws.headers.get("host"):
        return await ws.close(1008)

    def check(number=None):
        user = current(ws)
        if number:
            with engine.begin() as db:
                access(db, user, number)
        return user

    queue = asyncio.Queue(100)
    pending = set()
    try:
        user = await run_in_threadpool(check)
        queues.add(queue)
        await ws.accept()
        await ws.send_json({"kind": "ready"})
        incoming = asyncio.create_task(ws.receive_text())
        event = asyncio.create_task(queue.get())
        while True:
            pending = {incoming, event}
            done, _ = await asyncio.wait(
                pending, timeout=25, return_when=asyncio.FIRST_COMPLETED
            )
            if not done:
                await run_in_threadpool(check)
                await ws.send_json({"kind": "heartbeat"})
            if incoming in done:
                data = json.loads(incoming.result())
                number = int(data["ticket"])
                if number > 0 and data["kind"] in ("typing", "present"):
                    await run_in_threadpool(check, number)
                    await notify(user["org"], number, data["kind"], user["id"])
                incoming = asyncio.create_task(ws.receive_text())
            if event in done:
                org, number, kind, sender = event.result()
                if org == user["org"]:
                    try:
                        await run_in_threadpool(check, number)
                        await ws.send_json(
                            dict(kind=kind, ticket=number, sender=sender)
                        )
                    except HTTPException as exc:
                        if exc.status_code != 404:
                            raise
                event = asyncio.create_task(queue.get())
    except WebSocketDisconnect:
        pass
    except (HTTPException, KeyError, ValueError, TypeError):
        await ws.close(1008)
    finally:
        queues.discard(queue)
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
