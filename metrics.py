from datetime import datetime, timezone, timedelta
from statistics import mean
from collections import Counter
import os, re
from database import run


def report(db, org, days):
    today = datetime.now(timezone.utc).date()
    trend = {str(today - timedelta(days=i)): 0 for i in reversed(range(days))}
    since = next(iter(trend)) + " 00:00:00"
    tickets = run(
        db,
        """SELECT t.*,u.name AS closer, (SELECT min(created) FROM messages WHERE ticket=t.id AND agent=1) AS first_reply
      FROM tickets t LEFT JOIN users u ON t.resolver=u.id WHERE t.org=:o AND t.created>=CAST(:start AS TIMESTAMP)""".replace(
            "CAST(:start AS TIMESTAMP)",
            ":start" if db.dialect.name == "sqlite" else "CAST(:start AS TIMESTAMP)",
        ),
        o=org,
        start=since,
    ).all()
    questions = run(
        db,
        "SELECT * FROM questions WHERE org=:o AND created>=:start",
        o=org,
        start=since if db.dialect.name == "sqlite" else datetime.fromisoformat(since),
    ).all()

    def average(values):
        return round(mean(values), 2) if values else None

    def elapsed(end, start):
        return (
            datetime.fromisoformat(str(end)) - datetime.fromisoformat(str(start))
        ).total_seconds()

    agents = {}
    for t in tickets:
        day = str(t.created)[:10]
        if day in trend:
            trend[day] += 1
        if t.closer:
            key = f"{t.closer} · #{t.resolver}"
            agents[key] = agents.get(key, 0) + 1

    def category(question):
        for name, pattern in [
            ("Billing", "invoice|bill|pay|refund|charge"),
            ("Access", "password|login|sign in|invite|invitation"),
            ("Technical", "error|bug|broken|export|download"),
            ("Workspace", "workspace|team|owner"),
        ]:
            if re.search(pattern, question, re.I):
                return name
        return "Other"

    tokens = sum(q.tokens or 0 for q in questions)
    price = os.getenv("TOKEN_USD_PER_MILLION")

    return dict(
        total=len(tickets),
        resolved=sum(t.status == "Resolved" for t in tickets),
        progress=sum(t.status == "In progress" for t in tickets),
        response=average(
            [elapsed(t.first_reply, t.created) for t in tickets if t.first_reply]
        ),
        resolution=average(
            [elapsed(t.resolved_at, t.created) for t in tickets if t.resolved_at]
        ),
        rating=average([t.rating for t in tickets if t.rating]),
        ratings=sum(bool(t.rating) for t in tickets),
        trend=trend,
        agents=agents,
        questions=len(questions),
        tokens=tokens,
        cost=round(float(price) * tokens / 1e6, 6) if price else None,
        categories=Counter(category(t.question) for t in tickets),
        modes=Counter(q.mode for q in questions),
        helpful=sum(q.helpful == 1 for q in questions),
        votes=sum(q.helpful is not None for q in questions),
        popular=Counter(q.question.lower() for q in questions).most_common(5),
    )
