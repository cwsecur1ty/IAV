"""IAV API (slice 1A). Contract: docs/api.md. Served behind iav-edge on http://127.0.0.1:<IAV_UI_PORT>."""

from __future__ import annotations

import asyncio
import logging
import os
import re
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import labs as labs_mod
from .auth import AuthError, AuthService
from .config import Settings, load_settings
from .db import DB
from .dockercli import Docker
from .instances import InstanceManager, LaunchRefused
from .labs import LabCatalog
from .security import SecurityMiddleware
from .traefik import Routes

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("iav.api")

ID_RE = r"^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$"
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
        self.instances = InstanceManager(settings, self.db, self.docker, self.catalog, self.routes)

    def start(self) -> None:
        self.auth.ensure_setup_code()
        self.routes.write_ui()
        self.catalog.load()
        for lab in self.catalog.labs.values():
            log.info("lab %s %s: %s", lab.id, lab.version, lab.error or "ok")
        self.instances.startup_reconcile()
        if self.auth.setup_needed():
            log.info("first run: show the one-time setup code with `.\\iav.ps1 setup-code` (it is not logged)")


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


def create_app(settings: Settings | None = None, services: Services | None = None) -> FastAPI:
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        s = services or Services(settings)
        await asyncio.to_thread(s.start)
        app.state.svc = s
        yield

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
        st = s.settings
        version = s.docker.server_version()
        return {
            "version": st.version,
            "bind": st.bind,
            "uiPort": st.ui_port,
            "labsHttpPort": st.labs_http_port,
            "labDomain": st.lab_domain,
            "portRange": [st.port_first, st.port_last],
            "portsInUse": s.instances.ports_in_use(),
            "subnetPool": st.subnet_pool,
            "instances": {"active": s.instances.active_count()},
            "docker": {"reachable": version is not None, "serverVersion": version},
        }

    def digests_for(s: Services, lab) -> dict[str, str | None]:
        return {ref: s.docker.image_digest(ref) for _svc, ref in lab.images}

    @app.get("/api/labs")
    def list_labs(s: Svc, _user: User):
        return [labs_mod.summary(lab, digests_for(s, lab)) for lab in s.catalog.labs.values()]

    @app.get("/api/labs/{lab_id}")
    def get_lab(lab_id: str, s: Svc, _user: User):
        lab = s.catalog.get(lab_id)
        if lab is None:
            raise HTTPException(404, "No such lab.")
        return labs_mod.detail(lab, digests_for(s, lab))

    @app.get("/api/instances")
    def list_instances(s: Svc, _user: User):
        return s.instances.list()

    @app.post("/api/instances", status_code=202)
    def launch(body: LaunchBody, s: Svc, user: User):
        try:
            return s.instances.create(body.lab, body.variant, user)
        except KeyError:
            raise HTTPException(404, "No such lab.") from None
        except LaunchRefused as exc:
            raise HTTPException(409, str(exc)) from None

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
            return s.instances.stop(instance_id, user)
        except KeyError:
            raise HTTPException(404, "No such instance.") from None
        except LaunchRefused as exc:
            raise HTTPException(409, str(exc)) from None

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "DELETE", "PUT", "PATCH"])
    def api_not_found(rest: str):
        raise HTTPException(404, "Not found.")

    if os.path.isdir(settings.static_dir):
        app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="spa")
    return app
