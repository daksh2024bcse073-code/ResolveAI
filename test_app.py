import httpx, json, os
import pytest
from fastapi.testclient import TestClient
import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(
        app, "DB", os.getenv("TEST_DB") or "sqlite:///" + str(tmp_path / "test.db")
    )
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with TestClient(app.app) as client:
        client.post(
            "/api/register",
            json={
                "organization": "Alpha",
                "name": "Admin",
                "email": "a@example.org",
                "password": "local-test-pass",
            },
        )
        yield client


def test_search(client):
    def ask(question):
        return client.post("/api/ask", json={"question": question}).json()

    assert ask("Reset password")["source"] == "Reset your password"
    assert not ask("Where is my parcel?")["source"]
    client.post(
        "/api/articles", json={"title": "Parcel tracking", "body": "Open Orders."}
    )
    assert ask("Where is my parcel?")["answer"] == "Open Orders."


def test_ticket(client):
    assert (
        client.post("/api/tickets", json={"name": " ", "question": "Hi"}).status_code
        == 422
    )
    number = client.post(
        "/api/tickets", json={"name": "Jo", "question": "Help"}
    ).json()["id"]
    path = f"/api/tickets/{number}"
    assert client.patch(path, json={"status": "Bad", "reply": ""}).status_code == 422
    client.patch(path, json={"status": "Resolved", "reply": "Done"})
    ticket = client.get("/api/workspace").json()["tickets"][0]
    assert ticket["reply"] == "Done" and ticket["status"] == "Resolved"


def test_gemini(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")

    def mock(*args, **kwargs):
        return httpx.Response(
            200,
            request=httpx.Request("POST", args[0]),
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        dict(
                                            answer="Click Forgot password.", sources=[1]
                                        )
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx, "post", mock)
    assert (
        client.post("/api/ask", json={"question": "Reset password"}).json()["mode"]
        == "Gemini"
    )


def test_accounts(client):
    token = client.cookies["resolve"]
    assert client.post("/api/logout").is_success
    client.cookies.set("resolve", token)
    assert client.get("/api/workspace").status_code == 401
    client.cookies.clear()
    credentials = {"email": "a@example.org", "password": "local-test-pass"}
    assert client.post("/api/login", json=credentials).is_success
    assert client.get("/api/me").json()["role"] == "admin"
    assert (
        client.post(
            "/api/register",
            json=dict(credentials, name="Duplicate", organization="Beta"),
        ).status_code
        == 409
    )


def test_access(client):
    admin_cookie = client.cookies["resolve"]
    code = client.get("/api/me").json()["invite"]
    for name in ["Lee", "Jo"]:
        client.post(
            "/api/register",
            json={
                "invite": code,
                "name": name,
                "email": name + "@example.org",
                "password": "local-test-pass",
            },
        )
        assert client.get("/api/workspace").json()["tickets"] == []
        client.post("/api/tickets", json={"name": "Other", "question": "Private"})
        assert client.get("/api/workspace").json()["tickets"][0]["name"] == name
    uid = client.get("/api/me").json()["id"]
    customer_cookie = client.cookies["resolve"]
    patch = {"reply": "Done", "status": "Resolved"}
    assert client.patch("/api/tickets/1", json=patch).status_code == 403
    assert client.patch(f"/api/users/{uid}", json={"role": "agent"}).status_code == 403
    client.cookies.clear()
    client.cookies.set("resolve", admin_cookie)
    assert client.patch(f"/api/users/{uid}", json={"role": "agent"}).is_success
    client.cookies.set("resolve", customer_cookie)
    assert client.patch("/api/tickets/1", json=patch).is_success
    assert (
        client.post("/api/articles", json={"title": "Hi", "body": "Test"}).status_code
        == 403
    )


def test_tenants(client):
    first = client.cookies["resolve"]
    path = "/api/documents"
    doc = client.post(
        path,
        files={
            "file": (
                "manual.txt",
                "The Zephyr reimbursement window is 43 days after purchase.",
            )
        },
    ).json()["id"]
    query = {"question": "What is the Zephyr reimbursement window?"}
    assert "43" in client.post("/api/ask", json=query).json()["answer"]
    assert client.post(f"/api/articles/{doc}/reindex").is_success
    client.post(
        "/api/register",
        json=dict(
            name="B",
            email="b@example.org",
            organization="Beta",
            password="more-than-ten",
        ),
    )
    assert client.get("/api/me").json()["organization"] == "Beta"
    assert "Zephyr" not in client.get("/api/workspace").text
    assert "43 days" not in client.post("/api/ask", json=query).text
    assert client.delete(f"/api/articles/{doc}").status_code == 404
    assert (
        client.patch(
            "/api/tickets/1", json=dict(status="Open", reply="Bad")
        ).status_code
        == 404
    )
    client.cookies.clear()
    client.cookies.set("resolve", first)
    assert client.delete(f"/api/articles/{doc}").is_success
    assert "43 days" not in client.post("/api/ask", json=query).text
    assert client.post(path, files={"file": ("broken.pdf", b"bad")}).status_code == 422


def test_docx(client):
    from docx import Document
    from io import BytesIO

    doc = Document()
    doc.add_paragraph("Platinum memberships renew every seven months.")
    out = BytesIO()
    doc.save(out)
    assert client.post(
        "/api/documents", files={"file": ("Policy.docx", out.getvalue())}
    ).is_success
    result = client.post(
        "/api/ask", json={"question": "When does my platinum membership renew?"}
    ).json()
    assert "seven" in result["answer"]
    assert result["citations"][0]["title"] == "Policy.docx"


def test_chat_report(client):
    code = client.get("/api/me").json()["invite"]
    admin_cookie = client.cookies["resolve"]

    def switch(token):
        client.cookies.clear()
        client.cookies.set("resolve", token)

    client.post(
        "/api/register",
        json=dict(
            invite=code, name="Lee", email="lee@example.org", password="test-password"
        ),
    )
    customer = client.cookies["resolve"]
    assert client.get("/api/analytics").status_code == 403
    assert client.get("/api/tickets/1/chat").status_code == 404
    n = client.post("/api/tickets", json=dict(question="Hi", name="Lee")).json()["id"]
    path = f"/api/tickets/{n}"
    with client.websocket_connect("/api/live") as socket:
        assert socket.receive_json()["kind"] == "ready"
        assert client.post(path + "/chat", json={"body": "Hello"}).is_success
        assert socket.receive_json()["ticket"] == n
        # Let the ASGI disconnect finish before TestClient cancels its portal.
        import live, time
        socket.close()
        for _ in range(200):
            if not live.queues:
                break
            time.sleep(0.005)
        assert not live.queues
    switch(admin_cookie)
    assert client.post(path + "/read").is_success
    assert client.post(path + "/chat", json={"body": "Thanks"}).is_success
    assert client.patch(path, json={"status": "Resolved", "reply": ""}).is_success
    switch(customer)
    assert client.post(path + "/rating?score=5").is_success
    messages = client.get(path + "/chat").json()["messages"]
    assert messages[0]["seen"] and messages[1]["body"] == "Thanks"
    q = client.post("/api/ask", json=dict(question="Reset password")).json()["qid"]
    assert client.post(f"/api/feedback/{q}?helpful=true").is_success
    switch(admin_cookie)
    report = client.get("/api/analytics").json()
    assert report["total"] == sum(report["trend"].values()) == 5
    assert report["resolved"] == 2 and report["rating"] == 5
    assert report["response"] >= 0 and report["resolution"] >= 0
    assert report["helpful"] == 1 and report["questions"] == 1
    client.cookies.clear()
    client.post(
        "/api/register",
        json=dict(
            organization="Other",
            name="Other",
            email="other@example.org",
            password="test-password",
        ),
    )
    assert client.post(path + "/chat", json={"body": "Hi"}).status_code == 404
    assert client.get(path + "/chat").status_code == 404
    assert client.get("/api/analytics").json()["ratings"] == 0
