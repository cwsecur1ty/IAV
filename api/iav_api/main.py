"""IAV API (slices 1A–1B, 2A). Contract: docs/api.md. Served behind iav-edge on http://127.0.0.1:<IAV_UI_PORT>."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import labs as labs_mod
from . import flags as flags_mod
from .auth import AuthError, AuthService
from .bench import report as report_mod
from .bench.finding_v1 import AdapterError
from .bench.matcher import Options
from .bench.runs import RUN_RE, RunManager, RunRefused
from .config import Settings, load_settings
from .db import DB
from .dockercli import Docker
from .events import TICKET_TTL, EventBus, Tickets
from .instances import InstanceManager, LaunchRefused
from .labs import LabCatalog
from .security import SecurityMiddleware
from .traefik import Routes

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("iav.api")

ID_RE = r"^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$"


class StripQueryStrings(logging.Filter):
    """Access-log lines never show query strings: /api/events?ticket=… carries a single-use ticket."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str) and "?" in args[2]:
            record.args = (*args[:2], args[2].split("?", 1)[0] + "?…", *args[3:])
        return True
INSTANCE_RE = re.compile(r"^[a-z2-7]{6}$")


class Services:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        os.makedirs(settings.data_dir, exist_ok=True)
        self.db = DB(os.path.join(settings.data_dir, "iav.db"))
        self.auth = AuthService(self.db, os.path.join(settings.data_dir, "setup-code"))
        self.docker = Docker(settings)
        self.catalog = LabCatalog(settings.labs_dir, settings.schema_path)
        self.routes = Routes(settings)
        self.bus = EventBus()
        self.tickets = Tickets()
        secret = flags_mod.load_or_create_secret(os.path.join(settings.data_dir, "flag-secret"))
        self.instances = InstanceManager(settings, self.db, self.docker, self.catalog, self.routes, self.bus,
                                         flag_secret=secret)
        self.instances.system_view = self.system_view
        self.runs = RunManager(self.db, self.catalog, self.instances, settings.finding_schema_path,
                               version=settings.version)

    def start(self, workers: bool = True) -> None:
        self.auth.ensure_setup_code()
        self.routes.write_ui()
        self.catalog.load()
        for lab in self.catalog.labs.values():
            warns = len([f for f in lab.findings if f.severity == "warn"])
            log.info("lab %s %s: %s", lab.id, lab.version, lab.error or f"ok (lint: 0 errors, {warns} warnings)")
        self.instances.startup_reconcile()
        if workers:
            self.instances.start_workers()
            self.runs.start_worker()
        if self.settings.dev_origins:
            log.warning("IAV_DEV_ORIGINS is set: the API also accepts state changes from %s. Development only.",
                        ", ".join(self.settings.dev_origins))
        if self.auth.setup_needed():
            log.info("first run: show the one-time setup code with `.\\iav.ps1 setup-code` (it is not logged)")

    def stop(self) -> None:
        self.instances.stop_workers()
        self.runs.stop_worker()

    def system_view(self) -> dict:
        st = self.settings
        version = self.docker.server_version()
        return {
            "version": st.version,
            "bind": st.bind,
            "uiPort": st.ui_port,
            "labsHttpPort": st.labs_http_port,
            "labDomain": st.lab_domain,
            "portRange": [st.port_first, st.port_last],
            "portsInUse": self.instances.ports_in_use(),
            "subnetPool": st.subnet_pool,
            "instances": {"active": self.instances.active_count()},
            "docker": {"reachable": version is not None, "serverVersion": version},
            "capacity": self.instances.capacity(),
            "ttl": {"maxMinutes": st.ttl_max_minutes, "extendMinutes": st.ttl_extend_minutes,
                    "warnMinutes": st.ttl_warn_minutes},
            "reaper": {"intervalSeconds": st.reaper_interval, "lastRunAt": self.instances.reaper_last_run},
            "devOrigins": list(st.dev_origins),
        }


def svc(request: Request) -> Services:
    return request.app.state.svc


def bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    return token.strip() if scheme.lower() == "bearer" else ""


def current_user(request: Request, s: Annotated[Services, Depends(svc)]) -> str:
    user = s.auth.session_user(bearer(request))
    if user is None:
        raise HTTPException(401, "Sign in to continue.")
    return user


def auth_error(exc: AuthError) -> JSONResponse:
    body: dict = {"detail": exc.detail}
    headers = {}
    if exc.retry_after:
        body["retryAfter"] = exc.retry_after
        headers["Retry-After"] = str(exc.retry_after)
    return JSONResponse(body, status_code=exc.status, headers=headers)


Svc = Annotated[Services, Depends(svc)]
User = Annotated[str, Depends(current_user)]


class SetupBody(BaseModel):
    code: str = Field(max_length=64)
    username: str = Field(max_length=64)
    password: str = Field(max_length=256)


class LoginBody(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=256)


class LaunchBody(BaseModel):
    lab: str = Field(pattern=ID_RE)
    variant: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9-]{0,30}$")
    ttlMinutes: int | None = Field(default=None, ge=1, le=10080)


class ExtendBody(BaseModel):
    minutes: int | None = Field(default=None, ge=1, le=10080)


class EmptyBody(BaseModel):
    pass


class TicketBody(BaseModel):
    purpose: Literal["events"]


class RunBody(BaseModel):
    suite: str = Field(pattern=ID_RE)
    mode: Literal["external"] = "external"     # containerised mode comes with slice 2D
    withControls: bool = False
    timeoutMinutes: int | None = Field(default=None, ge=1, le=10080)
    labs: list[Annotated[str, Field(pattern=ID_RE)]] | None = Field(default=None, max_length=50)


MAX_SUBMISSION_BYTES = 32 * 1024 * 1024


def sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


def create_app(settings: Settings | None = None, services: Services | None = None) -> FastAPI:
    settings = settings or load_settings()
    access = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, StripQueryStrings) for f in access.filters):
        access.addFilter(StripQueryStrings())

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        s = services or Services(settings)
        await asyncio.to_thread(s.start, services is None)
        app.state.svc = s
        yield
        s.stop()

    app = FastAPI(title="IAV", version=settings.version, lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(SecurityMiddleware, allowed_hosts=settings.allowed_hosts,
                       allowed_origins=settings.allowed_origins)

    # --- public --------------------------------------------------------------------------------------
    @app.get("/api/health")
    def health():
        return {"ok": True}

    @app.get("/api/setup")
    def setup_state(s: Svc):
        return {"needed": s.auth.setup_needed(),
                "checks": {"docker": s.docker.server_version() is not None, "bind": s.settings.bind}}

    @app.post("/api/setup")
    def setup(body: SetupBody, s: Svc):
        try:
            token = s.auth.complete_setup(body.code, body.username, body.password)
        except AuthError as exc:
            return auth_error(exc)
        return {"token": token, "user": {"username": body.username}}

    @app.post("/api/login")
    def login(body: LoginBody, s: Svc):
        try:
            token = s.auth.login(body.username, body.password)
        except AuthError as exc:
            return auth_error(exc)
        return {"token": token, "user": {"username": body.username}}

    # --- authenticated -------------------------------------------------------------------------------
    @app.post("/api/logout", status_code=204)
    def logout(request: Request, s: Svc, _user: User):
        s.auth.logout(bearer(request))
        return Response(status_code=204)

    @app.get("/api/me")
    def me(user: User):
        return {"username": user}

    @app.get("/api/system")
    def system(s: Svc, _user: User):
        return s.system_view()

    def digests_for(s: Services, lab) -> dict[str, str | None]:
        return {ref: s.docker.image_digest(ref) for _svc, ref in lab.images}

    @app.get("/api/labs")
    def list_labs(s: Svc, _user: User):
        return [labs_mod.summary(lab, digests_for(s, lab), s.settings.ttl_max_minutes)
                for lab in s.catalog.labs.values()]

    @app.get("/api/labs/{lab_id}")
    def get_lab(lab_id: str, s: Svc, _user: User):
        lab = s.catalog.get(lab_id)
        if lab is None:
            raise HTTPException(404, "No such lab.")
        return labs_mod.detail(lab, digests_for(s, lab), s.settings.ttl_max_minutes)

    @app.get("/api/instances")
    def list_instances(s: Svc, _user: User):
        return s.instances.list()

    @app.post("/api/instances", status_code=202)
    def launch(body: LaunchBody, s: Svc, user: User):
        try:
            return s.instances.create(body.lab, body.variant, user, body.ttlMinutes)
        except KeyError:
            raise HTTPException(404, "No such lab.") from None
        except LaunchRefused as exc:
            raise HTTPException(409, str(exc)) from None
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    def check_instance_id(instance_id: str) -> None:
        if not INSTANCE_RE.fullmatch(instance_id):
            raise HTTPException(404, "No such instance.")

    @app.get("/api/instances/{instance_id}")
    def get_instance(instance_id: str, s: Svc, _user: User):
        check_instance_id(instance_id)
        inst = s.instances.get(instance_id)
        if inst is None:
            raise HTTPException(404, "No such instance.")
        return inst

    @app.post("/api/instances/{instance_id}/stop", status_code=202)
    def stop_instance(instance_id: str, s: Svc, user: User):
        check_instance_id(instance_id)
        try:
            return s.instances.stop(instance_id, user, reason="user")
        except KeyError:
            raise HTTPException(404, "No such instance.") from None
        except LaunchRefused as exc:
            raise HTTPException(409, str(exc)) from None

    @app.post("/api/instances/{instance_id}/reset", status_code=202)
    def reset_instance(instance_id: str, s: Svc, user: User, _body: EmptyBody | None = None):
        check_instance_id(instance_id)
        try:
            return s.instances.reset(instance_id, user)
        except KeyError:
            raise HTTPException(404, "No such instance.") from None
        except LaunchRefused as exc:
            raise HTTPException(409, str(exc)) from None

    @app.post("/api/instances/{instance_id}/extend")
    def extend_instance(instance_id: str, s: Svc, user: User, body: ExtendBody | None = None):
        check_instance_id(instance_id)
        try:
            return s.instances.extend(instance_id, user, body.minutes if body else None)
        except KeyError:
            raise HTTPException(404, "No such instance.") from None
        except LaunchRefused as exc:
            raise HTTPException(409, str(exc)) from None
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.get("/api/reconcile")
    def reconcile(s: Svc, _user: User):
        return s.instances.reconcile_report

    @app.post("/api/tickets", status_code=201)
    def issue_ticket(body: TicketBody, request: Request, s: Svc, _user: User):
        return {"ticket": s.tickets.issue(bearer(request), body.purpose), "expiresIn": int(TICKET_TTL)}

    @app.get("/api/events")
    async def events(request: Request, s: Svc, ticket: Annotated[str, Query(max_length=128)] = ""):
        session_hash = s.tickets.redeem(ticket, "events")
        if session_hash is None or not await asyncio.to_thread(s.auth.session_user_by_hash, session_hash, False):
            raise HTTPException(401, "Ticket missing, used or expired. Ask for a new one.")
        queue = s.bus.subscribe()

        async def stream():
            try:
                yield sse("hello", {"instances": await asyncio.to_thread(s.instances.list)})
                checked = time.monotonic()
                while True:
                    try:
                        event, data = await asyncio.wait_for(queue.get(), timeout=15)
                        yield sse(event, data)
                    except asyncio.TimeoutError:
                        yield ": ping\n\n"
                    if time.monotonic() - checked >= 15:
                        checked = time.monotonic()
                        if await request.is_disconnected() or not await asyncio.to_thread(
                                s.auth.session_user_by_hash, session_hash, False):
                            break
            finally:
                s.bus.unsubscribe(queue)

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"X-Accel-Buffering": "no"})

    # --- benchmark runs (slice 2A; benchmark.md) -------------------------------------------------------
    def check_run_id(run_id: str) -> None:
        if not RUN_RE.fullmatch(run_id):
            raise HTTPException(404, "No such run.")

    @app.get("/api/runs")
    def list_runs(s: Svc, _user: User, active: bool = False):
        return s.runs.active() if active else s.runs.list()

    @app.post("/api/runs", status_code=202)
    def create_run(body: RunBody, s: Svc, user: User):
        try:
            return s.runs.create(body.suite, user, body.withControls, body.timeoutMinutes, body.labs)
        except LaunchRefused as exc:
            raise HTTPException(409, str(exc)) from None
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.get("/api/runs/{run_id}")
    def get_run(run_id: str, s: Svc, _user: User):
        check_run_id(run_id)
        run = s.runs.get(run_id)
        if run is None:
            raise HTTPException(404, "No such run.")
        return run

    @app.get("/api/runs/{run_id}/targets")
    def run_targets(run_id: str, s: Svc, _user: User):
        check_run_id(run_id)
        try:
            return s.runs.targets_document(run_id)
        except KeyError:
            raise HTTPException(404, "No such run.") from None
        except RunRefused as exc:
            raise HTTPException(409, str(exc)) from None

    @app.post("/api/runs/{run_id}/findings")
    async def submit_findings(run_id: str, request: Request, s: Svc, user: User,
                              adapter: Annotated[str, Query(max_length=40)] = "finding.v1"):
        check_run_id(run_id)
        chunks, size = [], 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > MAX_SUBMISSION_BYTES:
                raise HTTPException(413, f"A submission is at most {MAX_SUBMISSION_BYTES // (1024 * 1024)} MiB.")
            chunks.append(chunk)
        try:
            text = b"".join(chunks).decode("utf-8")
        except UnicodeDecodeError:
            raise HTTPException(422, "The submission isn't UTF-8.") from None
        try:
            return await asyncio.to_thread(s.runs.submit, run_id, text, adapter, user)
        except KeyError:
            raise HTTPException(404, "No such run.") from None
        except RunRefused as exc:
            raise HTTPException(409, str(exc)) from None
        except (AdapterError, ValueError) as exc:
            raise HTTPException(422, str(exc)) from None

    @app.get("/api/runs/{run_id}/report")
    def run_report(run_id: str, s: Svc, _user: User, format: Literal["json", "md"] = "json",
                   strictCwe: bool = False, strictLocation: bool = False, includeInfo: bool = False):
        check_run_id(run_id)
        try:
            rep = s.runs.report(run_id, Options(strict_cwe=strictCwe, strict_location=strictLocation,
                                                include_info=includeInfo))
        except KeyError:
            raise HTTPException(404, "No such run.") from None
        except RunRefused as exc:
            raise HTTPException(409, str(exc)) from None
        if format == "md":
            return PlainTextResponse(report_mod.markdown(rep), media_type="text/markdown; charset=utf-8")
        return rep

    @app.post("/api/runs/{run_id}/end")
    def end_run(run_id: str, s: Svc, user: User, _body: EmptyBody | None = None):
        check_run_id(run_id)
        try:
            return s.runs.end(run_id, user)
        except KeyError:
            raise HTTPException(404, "No such run.") from None
        except RunRefused as exc:
            raise HTTPException(409, str(exc)) from None

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "DELETE", "PUT", "PATCH"])
    def api_not_found(rest: str):
        raise HTTPException(404, "Not found.")

    if os.path.isdir(settings.static_dir):
        app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="spa")
    return app
