import { createRoot } from "react-dom/client";
import { useState, useEffect, useRef } from "react";
import {
  Inbox,
  ChartColumn,
  BookOpen,
  Sparkles,
  Plus,
  Search,
  Layers,
  Clock,
  CheckCircle2,
  CircleDot,
  ChevronRight,
  X,
  ArrowUpRight,
} from "lucide-react";
type Ticket = {
  unread: number;
  id: number;
  name: string;
  question: string;
  status: string;
  reply: string;
};
type Article = { id: number; title: string; body: string };
type Answer = {
  qid: number;
  citations: { title: string; part: number; excerpt: string }[];
  source: string;
  answer: string;
  mode: string;
};
const states = ["Open", "In progress", "Resolved"];
const pages = ["Inbox", "Knowledge base", "Ask support", "Analytics"];
async function api(path: string, data?: object, method = "POST") {
  const res = await fetch(
    "/api/" + path,
    data instanceof FormData
      ? { method, body: data }
      : data
        ? {
            method,
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(data),
          }
        : {},
  );
  if (!res.ok) {
    if (res.status === 401 && !["login", "me"].includes(path))
      location.reload();
    const detail = (await res.json()).detail;
    throw Error(
      typeof detail === "string" ? detail : "Check the fields and try again.",
    );
  }
  return res.json();
}
type User = {
  organization: string;
  invite: string;
  id: number;
  name: string;
  role: string;
  email: string;
};
function Gate() {
  const [join, joining] = useState(false);
  const [user, set] = useState<User>(),
    [ready, start] = useState(false),
    [register, toggle] = useState(false),
    [error, fail] = useState(""),
    [busy, wait] = useState(false);
  useEffect(() => {
    api("me")
      .then(set)
      .catch(() => {})
      .finally(() => start(true));
  }, []);
  if (!ready) return null;
  if (user) return <App user={user} />;
  return (
    <div className="welcome">
      <article>
        <strong>
          <span>
            <Layers />
          </span>
          ResolveAI
        </strong>
        <h1>{register ? "Create account" : "Welcome back"}</h1>
        <p>
          {register
            ? "Create a workspace as its administrator or use a join code to become a customer."
            : "Sign in to your support workspace."}
        </p>
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            wait(true);
            fail("");
            try {
              await api(
                register ? "register" : "login",
                Object.fromEntries(new FormData(e.currentTarget)),
              );
              set(await api("me"));
            } catch (e) {
              fail(String(e));
            } finally {
              wait(false);
            }
          }}
        >
          {register && (
            <>
              <label>
                Workspace
                <select
                  value={join ? "join" : "create"}
                  onChange={(e) => joining(e.target.value === "join")}
                >
                  <option value="create">Create a workspace</option>
                  <option value="join">Join an existing workspace</option>
                </select>
              </label>
              <label>
                {join ? "Join code" : "Workspace name"}
                <input
                  key={String(join)}
                  name={join ? "invite" : "organization"}
                  required
                  maxLength={join ? 64 : 80}
                />
              </label>
            </>
          )}
          {register && (
            <label>
              Full name
              <input required name="name" maxLength={80} />
            </label>
          )}
          <label>
            Email
            <input name="email" type="email" required autoComplete="email" />
          </label>
          <label>
            Password
            <input
              name="password"
              type="password"
              required
              minLength={10}
              maxLength={128}
              autoComplete={register ? "new-password" : "current-password"}
              placeholder="At least 10 characters"
            />
          </label>
          {error && <p role="alert">{error}</p>}
          <button disabled={busy} className="primary">
            {register ? "Register" : "Sign in"}
          </button>
        </form>
        <button
          disabled={busy}
          onClick={() => {
            toggle(!register);
            fail("");
          }}
        >
          {register ? "Already registered? Sign in" : "Create account"}
        </button>
      </article>
    </div>
  );
}
type ChatData = {
  ticket: Ticket & { rating: number };
  messages: {
    id: number;
    name: string;
    sender: number;
    body: string;
    agent: number;
    seen: number;
    created: string;
  }[];
};
function Chat({
  number,
  user,
  socket,
  live,
}: {
  number: number;
  user: User;
  socket: WebSocket | null;
  live: boolean;
}) {
  const base = "tickets/" + number;
  const [data, set] = useState<ChatData>(),
    [error, fail] = useState(""),
    [draft, write] = useState(""),
    [busy, wait] = useState(false),
    [present, here] = useState(false),
    [typing, type] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const ping = (kind: string) => {
    if (socket?.readyState === 1)
      socket.send(JSON.stringify({ kind, ticket: number }));
  };
  const customer = user.role === "customer";
  async function fetchChat() {
    const info: ChatData = await api(base + "/chat");
    set(info);
    if (
      document.visibilityState === "visible" &&
      info.messages.some((m) => !m.seen && m.agent === Number(customer))
    )
      await api(base + "/read?through=" + info.messages.at(-1)!.id, {});
  }
  useEffect(() => {
    let timer: number, expiry: number;
    function receive(e: MessageEvent) {
      const msg = JSON.parse(e.data);
      if (msg.ticket !== number) return;
      if (["typing", "present"].includes(msg.kind)) {
        if (msg.sender === user.id) return;
        here(true);
        clearTimeout(expiry);
        expiry = window.setTimeout(() => here(false), 13000);
        if (msg.kind === "typing") {
          type(true);
          clearTimeout(timer);
          timer = window.setTimeout(() => type(false), 2200);
        }
      } else {
        type(false);
        sync();
      }
    }
    function sync() {
      fetchChat().catch((e) => fail(e.message));
    }
    sync();
    ping("present");
    const interval = setInterval(() => {
      if (live) ping("present");
      else sync();
    }, 5000);
    document.addEventListener("visibilitychange", sync);
    socket?.addEventListener("message", receive);
    return () => {
      clearInterval(interval);
      clearTimeout(timer);
      clearTimeout(expiry);
      socket?.removeEventListener("message", receive);
      document.removeEventListener("visibilitychange", sync);
    };
  }, [socket, live, number]);
  useEffect(() => {
    if (box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [data?.messages.length]);
  async function save(path: string, payload: object, method = "POST") {
    wait(true);
    fail("");
    try {
      await api(base + path, payload, method);
      if (path === "/chat") write("");
      await fetchChat();
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  return (
    <>
      {error && <p role="alert">{error}</p>}
      {data && (
        <>
          <b>{data.ticket.name}</b>
          <p>{data.ticket.question}</p>
          {customer ? (
            <em>{data.ticket.status}</em>
          ) : (
            <label>
              Status
              <select
                disabled={busy}
                value={data.ticket.status}
                onChange={(e) =>
                  save("", { status: e.target.value, reply: "" }, "PATCH")
                }
              >
                {states.map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
            </label>
          )}
          <div className="stream" ref={box} role="log">
            {data.ticket.reply &&
              !data.messages.some(
                (m) => m.agent && m.body === data.ticket.reply,
              ) && <p>Earlier reply · {data.ticket.reply}</p>}
            {data.messages.map((m) => (
              <div
                className={m.sender === user.id ? "mine" : "theirs"}
                key={m.id}
              >
                <small>
                  {m.name} · {m.agent ? "Staff" : "Customer"}
                </small>
                <p>{m.body}</p>
                <sub>
                  {m.created.slice(11, 16)} UTC{" "}
                  {m.sender === user.id && (m.seen ? "· Seen" : "· Sent")}
                </sub>
              </div>
            ))}
          </div>
          <sub>
            {typing
              ? "Typing…"
              : present
                ? "Another participant is here"
                : live
                  ? "Live chat"
                  : "Reconnecting…"}
          </sub>
          <form
            className="compose"
            onSubmit={(e) => {
              e.preventDefault();
              save("/chat", { body: draft });
            }}
          >
            <input
              aria-label="Message"
              placeholder="Write a message…"
              required
              disabled={busy}
              value={draft}
              maxLength={3000}
              onChange={(e) => {
                write(e.target.value);
                ping("typing");
              }}
            />
            <button disabled={busy || !draft.trim()} className="primary">
              Send
            </button>
          </form>
          {customer && data.ticket.status === "Resolved" && (
            <label>
              Rate your support
              <select
                value={data.ticket.rating || ""}
                onChange={(e) => save("/rating?score=" + e.target.value, {})}
              >
                <option disabled value="">
                  Choose a score
                </option>
                {[1, 2, 3, 4, 5].map((i) => (
                  <option key={i} value={i}>
                    {i} / 5
                  </option>
                ))}
              </select>
            </label>
          )}
        </>
      )}
    </>
  );
}
type Report = {
  total: number;
  resolved: number;
  progress: number;
  response: number | null;
  resolution: number | null;
  rating: number | null;
  ratings: number;
  trend: Record<string, number>;
  agents: Record<string, number>;
  questions: number;
  tokens: number;
  cost: number | null;
  categories: Record<string, number>;
  modes: Record<string, number>;
  helpful: number;
  votes: number;
  popular: [string, number][];
};
function Dashboard() {
  const [days, range] = useState(7),
    [r, set] = useState<Report>(),
    [error, fail] = useState("");
  useEffect(() => {
    let active = true;
    function refresh() {
      api("analytics?days=" + days)
        .then((x) => {
          if (active) {
            set(x);
            fail("");
          }
        })
        .catch((e) => {
          if (active) fail(e.message);
        });
    }
    refresh();
    const timer = setInterval(refresh, 10000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [days]);
  const duration = (s: number | null) =>
    s === null
      ? "—"
      : s < 60
        ? Math.round(s) + "s"
        : s < 3600
          ? Math.round(s / 60) + "m"
          : (s / 3600).toFixed(1) + "h";
  return (
    <>
      <label>
        Tickets and questions created in
        <select
          value={days}
          onChange={(e) => {
            range(+e.target.value);
            set(undefined);
          }}
        >
          {[7, 14, 30].map((n) => (
            <option value={n} key={n}>
              Last {n} days · UTC
            </option>
          ))}
        </select>
      </label>
      {error && <p role="alert">{error}</p>}
      {r && (
        <>
          <div className="kpis">
            {Object.entries({
              Tickets: r.total,
              Open: r.total - r.resolved - r.progress,
              "In progress": r.progress,
              Resolved: r.resolved,
              "Avg. first reply": duration(r.response),
              "Avg. resolution": duration(r.resolution),
              Satisfaction: r.rating ? r.rating + "/5" : "—",
              Ratings: r.ratings,
            }).map(([key, v]) => (
              <article key={key}>
                {key}
                <b>{v}</b>
              </article>
            ))}
          </div>
          <article>
            <h2>Daily ticket volume</h2>
            <div className="bars">
              {Object.entries(r.trend).map(([day, n]) => (
                <div title={day + " · " + n} key={day}>
                  {n}
                  <i
                    style={{
                      height:
                        3 + (105 * n) / Math.max(1, ...Object.values(r.trend)),
                    }}
                  />
                  {day.slice(5)}
                </div>
              ))}
            </div>
          </article>
          <div className="reports">
            <article>
              <h2>Support assistant</h2>
              <p>
                {r.questions} questions · {r.tokens} reported Gemini tokens
              </p>
              {r.cost !== null && <p>Estimated usage · USD {r.cost}</p>}
              {Object.entries(r.modes).map(([mode, n]) => (
                <p key={mode}>
                  {mode} · {n}
                </p>
              ))}
              <p>
                {r.helpful} helpful votes out of {r.votes}
              </p>
            </article>
            <article>
              <h2>Resolutions by agent</h2>
              {Object.entries(r.agents).map(([a, n]) => (
                <p key={a}>
                  {a} · {n}
                </p>
              ))}
              {!Object.keys(r.agents).length && (
                <p>No assigned resolutions yet.</p>
              )}
            </article>
          </div>
          <article>
            <h2>Ticket categories · estimated</h2>
            {Object.entries(r.categories).map(([name, n]) => (
              <p key={name}>
                {name} · {n}
              </p>
            ))}
          </article>
          <article>
            <h2>Top questions</h2>
            {r.popular.map(([q, n]) => (
              <p key={q}>
                {n} × {q}
              </p>
            ))}
            {!r.questions && <p>No questions yet.</p>}
          </article>
          <p>
            Updates every 10 seconds. Averages exclude missing timestamps.
            Sample tickets are included.
          </p>
        </>
      )}
    </>
  );
}

function App({ user }: { user: User }) {
  const customer = user.role === "customer";

  const [page, go] = useState(0),
    [filter, setFilter] = useState(""),
    [search, setSearch] = useState("");
  const [{ tickets, articles, members }, load] = useState<{
    tickets: Ticket[];
    articles: Article[];
    members: User[];
  }>({ tickets: [], articles: [], members: [] });
  const [modal, show] = useState(""),
    [selected, pick] = useState<Ticket>(),
    [error, fail] = useState("");
  const [question, ask] = useState(""),
    [answer, setAnswer] = useState<Answer>(),
    [busy, wait] = useState(false);
  const [history, remember] = useState<{ q: string; a: string }[]>([]);
  async function manage(path: string, data: object, method = "POST") {
    wait(true);
    fail("");
    try {
      await api(path, data, method);
      await refresh();
      setAnswer(undefined);
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  const refresh = () => api("workspace").then(load);
  useEffect(() => {
    refresh().catch((e) => fail(e.message));
  }, []);
  const [socket, connect] = useState<WebSocket | null>(null),
    [live, online] = useState(false),
    [notice, announce] = useState(""),
    [voted, vote] = useState(0);
  useEffect(() => {
    let stopped = false,
      timer: number,
      ws: WebSocket,
      hide: number;
    function start() {
      ws = new WebSocket(
        (location.protocol === "https:" ? "wss://" : "ws://") +
          location.host +
          "/api/live",
      );
      connect(ws);
      ws.onmessage = (e) => {
        const msg = JSON.parse(e.data);
        if (msg.kind === "ready") online(true);
        if (["change", "ready", "message", "read"].includes(msg.kind))
          refresh().catch((e) => fail(e.message));
        if (msg.kind === "message" && msg.sender !== user.id) {
          announce("New message · #" + msg.ticket);
          clearTimeout(hide);
          hide = window.setTimeout(() => announce(""), 4500);
        }
      };
      ws.onclose = (e) => {
        if (!stopped) {
          online(false);
          if (e.code === 1008) api("me").catch(() => location.reload());
          timer = window.setTimeout(start, 3000);
        }
      };
    }
    start();
    return () => {
      stopped = true;
      clearTimeout(timer);
      clearTimeout(hide);
      ws.close();
    };
  }, []);

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(e.currentTarget));
    wait(true);
    fail("");
    try {
      if (!modal) {
        setAnswer(await api("ask", { ...data, previous: history.at(-1)?.q }));
        return;
      }
      if (modal === "Ticket")
        await api("tickets/" + selected!.id, data, "PATCH");
      else await api(modal === "New article" ? "articles" : "tickets", data);
      await refresh();
      show("");
      setFilter("");
      setSearch("");
      if (modal === "New ticket") {
        remember([]);
        go(0);
        ask("");
        setAnswer(undefined);
      }
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  const visible = tickets.filter(
    (t) =>
      (!filter || t.status === filter) &&
      [t.name, t.question, "#" + t.id]
        .join(" ")
        .toLowerCase()
        .includes(search.toLowerCase()),
  );
  return (
    <div className="layout">
      <aside>
        <strong>
          <span>
            <Layers size={21} />
          </span>
          ResolveAI
        </strong>
        <small>WORKSPACE</small>
        {(customer
          ? [Inbox, BookOpen, Sparkles]
          : [Inbox, BookOpen, Sparkles, ChartColumn]
        ).map((Icon, i) => (
          <button
            key={i}
            className={page === i ? "active" : ""}
            onClick={() => {
              go(i);
              fail("");
            }}
          >
            <Icon />
            {pages[i]}
          </button>
        ))}
        {user.role === "admin" && (
          <button onClick={() => show("Team")}>Manage team</button>
        )}
        <footer>
          {user.name} · {user.role}
          <sub>{live ? "● Connected" : "Connecting…"}</sub>
        </footer>
        <button
          onClick={() =>
            api("logout", {})
              .then(() => location.reload())
              .catch((e) => fail(e.message))
          }
        >
          Sign out
        </button>
      </aside>
      <main>
        <header>
          <div>
            <small>{user.organization} / SUPPORT</small>
            <h1>{pages[page]}</h1>
          </div>
          {(page === 0 || (page === 1 && user.role === "admin")) && (
            <button
              className="primary"
              onClick={() => show(page ? "New article" : "New ticket")}
            >
              <Plus />
              New {page ? "article" : "ticket"}
            </button>
          )}
        </header>
        {error && !modal && <p role="alert">{error}</p>}
        {notice && (
          <div role="status" className="notice">
            {notice}
          </div>
        )}{" "}
        {page === 3 ? (
          <Dashboard />
        ) : page === 0 ? (
          <>
            <section>
              {[Inbox, CircleDot, Clock, CheckCircle2].map((Icon, i) => {
                const label = states[i - 1] || "";
                return (
                  <button
                    key={i}
                    className={filter === label ? "chosen" : ""}
                    onClick={() => setFilter(label)}
                  >
                    <Icon />
                    {label || "All tickets"}
                    <b>
                      {
                        tickets.filter((t) => !label || t.status === label)
                          .length
                      }
                    </b>
                  </button>
                );
              })}
            </section>
            <article>
              <header>
                <h2>{filter || "All tickets"}</h2>
                <label className="search">
                  <Search />
                  <input
                    placeholder="Search tickets"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                  />
                </label>
              </header>
              {visible.map((t) => (
                <button
                  className="row"
                  key={t.id}
                  onClick={() => {
                    pick(t);
                    show("Ticket");
                  }}
                >
                  <span className={"avatar c" + (t.id % 4)}>
                    {t.name
                      .split(/\s+/)
                      .map((s) => s[0])
                      .join("")
                      .slice(0, 2)}
                  </span>
                  <div>
                    {t.question}
                    <sub>
                      {t.name} · #{t.id}{" "}
                      {t.unread > 0 && <b> · {t.unread} unread</b>}
                    </sub>
                  </div>
                  <em className={"s" + states.indexOf(t.status)}>{t.status}</em>
                  <ChevronRight />
                </button>
              ))}
              {!visible.length && <p>No matching tickets</p>}
            </article>
          </>
        ) : page === 1 ? (
          <>
            {user.role === "admin" && (
              <article>
                <h2>Index a document</h2>
                <p>
                  PDF, DOCX or TXT · 5 MB max · Visible to everyone in{" "}
                  {user.organization}
                </p>
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    manage("documents", new FormData(e.currentTarget));
                  }}
                >
                  <input
                    required
                    type="file"
                    name="file"
                    accept=".pdf,.docx,.txt"
                  />
                  <button className="primary" disabled={busy}>
                    {busy ? "Updating index…" : "Upload and index"}
                  </button>
                </form>
              </article>
            )}
            {articles.map((a) => (
              <article key={a.id}>
                <details>
                  <summary>{a.title}</summary>
                  <p>{a.body}</p>
                </details>
                {user.role === "admin" && (
                  <div className="tools">
                    <button
                      disabled={busy}
                      onClick={() =>
                        manage("articles/" + a.id + "/reindex", {})
                      }
                    >
                      Reindex
                    </button>
                    <button
                      disabled={busy}
                      onClick={() => {
                        if (
                          confirm(
                            "Delete this article and its search passages?",
                          )
                        )
                          manage("articles/" + a.id, {}, "DELETE");
                      }}
                    >
                      Delete
                    </button>
                  </div>
                )}
              </article>
            ))}
          </>
        ) : (
          <article>
            <h2>How can we help?</h2>
            <p>Search the knowledge base or send a question to an agent.</p>
            {history.map((turn, i) => (
              <details key={i}>
                <summary>{turn.q}</summary>
                <p>{turn.a}</p>
              </details>
            ))}
            {history.length > 0 && (
              <button
                disabled={busy}
                onClick={() => {
                  remember([]);
                  ask("");
                  setAnswer(undefined);
                }}
              >
                Start over
              </button>
            )}
            <form onSubmit={submit}>
              <textarea
                required
                disabled={busy}
                name="question"
                maxLength={800}
                placeholder="How do I reset my password?"
                value={question}
                onChange={(e) => {
                  ask(e.target.value);
                  setAnswer(undefined);
                }}
              />
              <button className="primary" disabled={busy}>
                <Sparkles />
                {busy ? "Searching…" : "Ask support"}
              </button>
            </form>
            {answer && (
              <>
                <p>{answer.answer}</p>
                {answer.source &&
                  (voted === answer.qid ? (
                    <sub>Feedback saved</sub>
                  ) : (
                    <div className="tools">
                      Helpful?
                      {["Yes", "No"].map((v, i) => (
                        <button
                          key={v}
                          onClick={() =>
                            api("feedback/" + answer.qid + "?helpful=" + !i, {})
                              .then(() => vote(answer.qid))
                              .catch((e) => fail(e.message))
                          }
                        >
                          {v}
                        </button>
                      ))}
                    </div>
                  ))}
                {answer.source && (
                  <>
                    <small>{answer.mode} · Retrieved passages</small>
                    {answer.citations.map((c, i) => (
                      <details key={i}>
                        <summary>
                          {c.title} · Passage {c.part}
                        </summary>
                        <p>{c.excerpt}</p>
                      </details>
                    ))}
                  </>
                )}
                <button
                  disabled={busy}
                  onClick={() => {
                    remember([...history, { q: question, a: answer.answer }]);
                    ask("");
                    setAnswer(undefined);
                  }}
                >
                  Ask a follow-up
                </button>
                <button onClick={() => show("New ticket")}>
                  Send to agent <ArrowUpRight />
                </button>
              </>
            )}
          </article>
        )}
      </main>
      {modal && (
        <div className="overlay">
          <article role="dialog" aria-label={modal}>
            <header>
              <h2>
                {modal}
                {modal === "Ticket" ? " #" + selected!.id : ""}
              </h2>
              <button
                aria-label="Close"
                disabled={busy}
                onClick={() => {
                  show("");
                  fail("");
                }}
              >
                <X />
              </button>
            </header>
            {modal === "Team" ? (
              <>
                <p>Share this join code only with your customers.</p>
                <code>{user.invite}</code>
                {!members.length && <p>No other accounts yet.</p>}
                {members.map((m) => (
                  <label key={m.id}>
                    {m.email}
                    <select
                      value={m.role}
                      onChange={async (e) => {
                        try {
                          await api(
                            "users/" + m.id,
                            { role: e.target.value },
                            "PATCH",
                          );
                          await refresh();
                        } catch (e) {
                          fail(String(e));
                        }
                      }}
                    >
                      <option value="agent">Agent</option>
                      <option value="customer">Customer</option>
                    </select>
                  </label>
                ))}
                {error && <p>{error}</p>}
              </>
            ) : modal === "Ticket" ? (
              <Chat
                number={selected!.id}
                user={user}
                socket={socket}
                live={live}
              />
            ) : (
              <form onSubmit={submit}>
                {modal === "New ticket" ? (
                  <>
                    {customer ? (
                      <input type="hidden" name="name" value={user.name} />
                    ) : (
                      <label>
                        Customer name
                        <input name="name" required maxLength={80} />
                      </label>
                    )}
                    <label>
                      Question
                      <textarea
                        name="question"
                        required
                        maxLength={800}
                        defaultValue={page === 2 ? question : ""}
                      />
                    </label>
                  </>
                ) : (
                  <>
                    <label>
                      Title
                      <input required name="title" maxLength={120} />
                    </label>
                    <label>
                      Article text
                      <textarea required name="body" maxLength={6000} />
                    </label>
                  </>
                )}
                {error && <p role="alert">{error}</p>}
                <button disabled={busy} className="primary">
                  {modal === "Ticket"
                    ? "Save changes"
                    : modal === "New ticket"
                      ? "Create ticket"
                      : "Publish article"}
                </button>
              </form>
            )}
          </article>
        </div>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<Gate />);
