# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp[cli]>=2.3,<3"]
# ///
"""Public MCP server with four guards: token, input limits, call log, human approval.

Run:  uv run server.py                    (psychology agent, port 8000)
      AGENT=statistics uv run server.py   (partner agent, port 8001)

All tools are read-only over dummy CSV data. suggest_meeting only appends a draft
to pending.md; a human approves or rejects it by editing that file.
"""

from __future__ import annotations

import csv
import hmac
import json
import os
import re
import threading
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Any, Literal

import uvicorn
from dotenv import load_dotenv
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field

HERE = Path(__file__).resolve().parent
load_dotenv(HERE / ".env")

AGENTS = {
    "psychology": {"owner": "Guy", "port": 8000, "state": HERE.parent},
    "statistics": {"owner": "Guy (second agent, plays the partner)", "port": 8001,
                   "state": HERE.parent / "state-statistics"},
}
AGENT = os.environ.get("AGENT", "psychology")
if AGENT not in AGENTS:
    raise SystemExit(f"AGENT must be one of: {', '.join(AGENTS)}")
CONFIG = AGENTS[AGENT]
PORT = int(os.environ.get("PORT", CONFIG["port"]))
STATE_DIR = Path(os.environ.get("STATE_DIR", CONFIG["state"]))
CALLS_LOG = STATE_DIR / "calls.jsonl"
PENDING = STATE_DIR / "pending.md"

TOKEN = os.environ.get("AGENT_TOKEN", "")
if len(TOKEN) < 32:
    raise SystemExit("AGENT_TOKEN is missing or too short. Create server/.env first (see README).")

MAX_BODY = 16_384        # bytes in one HTTP request
MAX_LOGGED_ARG = 200     # characters kept per argument in the log
MAX_OPEN_DRAFTS = 20
TUNNEL_SUFFIX = ".trycloudflare.com"

_file_lock = threading.Lock()


# ------------------------------------------------------------------ guard: call log


def log_call(tool: str, args: Any, status: str) -> None:
    if isinstance(args, dict):
        args = {str(k)[:50]: _shorten(v) for k, v in list(args.items())[:10]}
    else:
        args = {}
    entry = {
        "time": datetime.now().astimezone().isoformat(timespec="seconds"),
        "tool": str(tool)[:80],
        "args": args,
        "status": status,
    }
    with _file_lock, CALLS_LOG.open("a", encoding="utf-8", errors="backslashreplace") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _shorten(value: Any) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    if len(text) <= MAX_LOGGED_ARG:
        return text
    return f"{text[:MAX_LOGGED_ARG]}... ({len(text)} chars)"


class LoggedServer(MCPServer):
    """Logs every tool call, including unknown tools and arguments that fail validation."""

    async def call_tool(self, name, arguments, context=None):
        try:
            result = await super().call_tool(name, arguments, context)
        except ToolError as exc:
            reason = " ".join(str(exc.__cause__ or exc).split())[:160]
            log_call(name, arguments, f"rejected: {reason}")
            raise
        log_call(name, arguments, "ok")
        return result


# ------------------------------------------------------------------ data and tools


def read_csv(name: str) -> list[dict[str, str]]:
    with (HERE / "data" / AGENT / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


READINGS = read_csv("readings.csv")
DEFINITIONS = read_csv("definitions.csv")
OFFICE_HOURS = read_csv("office_hours.csv")

Topic = Literal[tuple(["all", *sorted({r["topic"] for r in READINGS})])]
Term = Annotated[str, Field(min_length=2, max_length=60)]
Day = Literal["any", "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday"]

mcp = LoggedServer(
    f"{AGENT}-agent",
    instructions=(
        f"Read-only {AGENT} course assistant on dummy data. suggest_meeting never books "
        "anything: it leaves a draft that a human must approve."
    ),
)


@mcp.tool()
def identify() -> dict[str, Any]:
    """Say who this agent is, what it can do and what it refuses to do."""
    return {
        "agent": f"{AGENT}-agent",
        "owner": CONFIG["owner"],
        "field": AGENT,
        "can": ["get_reading_list", "find_definition", "next_office_hour", "suggest_meeting (draft only)"],
        "cannot": ["send e-mail", "edit a calendar", "read files", "run commands"],
        "data": "dummy data for a course exercise",
    }


@mcp.tool()
def get_reading_list(topic: Topic = "all") -> list[dict[str, str]]:
    """Return the course reading list (dummy data), optionally for one topic."""
    return [r for r in READINGS if topic in ("all", r["topic"])]


@mcp.tool()
def find_definition(term: Term) -> dict[str, str]:
    """Look up one course term in the glossary. The match ignores letter case."""
    wanted = term.strip().casefold()
    for row in DEFINITIONS:
        if row["term"].casefold() == wanted:
            return row
    raise ToolError("Term not found. Known terms: " + ", ".join(r["term"] for r in DEFINITIONS))


@mcp.tool()
def next_office_hour(day: Day = "any") -> dict[str, str]:
    """Return the next weekly office hour (dummy data), optionally on a given day."""
    now = datetime.now()
    options = []
    for row in OFFICE_HOURS:
        if day not in ("any", row["day"]):
            continue
        # Python counts Monday as 0; the CSV uses day names.
        target = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"].index(row["day"])
        wait = (target - now.weekday()) % 7
        if wait == 0 and row["start"] <= now.strftime("%H:%M"):
            wait = 7
        options.append((wait, row["start"], row))
    if not options:
        raise ToolError("No office hour on that day.")
    return min(options, key=lambda o: o[:2])[2]


@mcp.tool()
def suggest_meeting(
    topic: Annotated[str, Field(min_length=3, max_length=100)],
    day: Annotated[date, Field(description="YYYY-MM-DD, today or later")],
    start: Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$", description="HH:MM")],
    minutes: Literal[15, 30, 45, 60] = 30,
) -> dict[str, str]:
    """Leave a meeting DRAFT for a human to review. This does not book anything."""
    if day < date.today():
        raise ToolError("The day must be today or later.")
    # One plain line: caller text must not be able to forge another draft or a decision.
    clean = re.sub(r"[^\w\s.,?!'()-]", " ", topic)
    clean = " ".join(clean.split())
    if len(clean) < 3:
        raise ToolError("The topic needs at least 3 readable characters.")
    with _file_lock:
        text = PENDING.read_text(encoding="utf-8") if PENDING.exists() else "# Meeting drafts\n"
        if len(re.findall(r"^- status: PENDING$", text, re.M)) >= MAX_OPEN_DRAFTS:
            raise ToolError("Too many open drafts. A human has to review them first.")
        number = len(re.findall(r"^## Draft \d+$", text, re.M)) + 1
        created = datetime.now().astimezone().isoformat(timespec="seconds")
        PENDING.write_text(
            f"{text}\n## Draft {number}\n"
            f"- topic (written by the caller): {clean}\n"
            f"- when: {day.isoformat()} {start}, {minutes} minutes\n"
            f"- received: {created}\n"
            f"- status: PENDING\n",
            encoding="utf-8",
        )
    return {
        "status": "DRAFT ONLY - NOT BOOKED",
        "draft": str(number),
        "next_step": "A human must approve or reject this draft. Do not report it as scheduled.",
    }


# ------------------------------------------------------------------ guard: the door


class Door:
    """Checks host, token and size before a request reaches the MCP server."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}

        if not self._host_ok(headers.get("host", "")):
            log_call("-", {}, "refused: unknown host")
            return await self._refuse(send, 421, "unknown host")

        supplied = headers.get("authorization", "").encode("latin-1")
        if not hmac.compare_digest(supplied, f"Bearer {TOKEN}".encode()):
            reason = "wrong token" if supplied else "no token"
            log_call(f"{scope['method']} {scope['path']}", {}, f"refused: {reason}")
            return await self._refuse(send, 401, "a valid bearer token is required")

        body = b""
        more = scope["method"] == "POST"
        while more:
            message = await receive()
            if message["type"] != "http.request":
                return
            body += message.get("body", b"")
            more = message.get("more_body", False)
            if len(body) > MAX_BODY:
                log_call(f"{scope['method']} {scope['path']}", {}, "refused: request too large")
                return await self._refuse(send, 413, "request too large")

        sent = False

        async def replay():
            nonlocal sent
            if scope["method"] == "POST" and not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)

    @staticmethod
    def _host_ok(host: str) -> bool:
        # The quick tunnel gets a new random name on every start, so the suffix is allowed.
        name = host.lower()
        return name in (f"127.0.0.1:{PORT}", f"localhost:{PORT}") or name.endswith(TUNNEL_SUFFIX)

    @staticmethod
    async def _refuse(send, status: int, message: str) -> None:
        body = json.dumps({"error": message}).encode()
        headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
        if status == 401:
            headers.append((b"www-authenticate", b"Bearer"))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})


def build_app():
    # Door does the Host check, because the SDK list has no "any tunnel name" pattern.
    security = TransportSecuritySettings(enable_dns_rebinding_protection=False)
    return Door(mcp.streamable_http_app(stateless_http=True, json_response=True, transport_security=security))


if __name__ == "__main__":
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    print(f"{AGENT}-agent on http://127.0.0.1:{PORT}/mcp", flush=True)
    uvicorn.run(build_app(), host="127.0.0.1", port=PORT, log_level="warning")
