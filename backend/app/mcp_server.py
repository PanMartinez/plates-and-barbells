"""The MCP server: how an AI client such as Claude reads the log and proposes changes.

It is served at /mcp over Streamable HTTP. A client identifies itself with a connector token in the
Authorization header. The SDK's own auth support is not used: it advertises an OAuth server, and
there is none.
"""

import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from contextvars import ContextVar
from datetime import timedelta
from typing import Annotated, Any, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.api.ai_schemas import AiTarget, AiTargets
from app.api.packages import validation_report
from app.auth.service import resolve_token
from app.config import Settings
from app.exporters.plan_package import build_meal_package, build_training_package
from app.importers import ImportRejectedError, PreparedImport, apply_import, prepare_import
from app.models import MealPlan, User
from app.models.base import utcnow
from app.models.enums import TokenKind
from app.packages.common import Name, Text
from app.packages.meals import Unit
from app.services import ai
from app.services import meals as meals_svc
from app.services import workouts as svc
from app.services.common import ConflictError, NotFoundError

OpenDb = Callable[[], AbstractContextManager[Session]]
Json = dict[str, Any]

INSTRUCTIONS = """\
Plates and Barbells is the user's own gym log, training plan and weekly menu.

To analyse a workout: get_latest_workout, get_program for the rules, get_proposed_targets for what
the app proposes next, get_pain_log for pains and injuries, then set_next_targets for the changes
you would make. Change only what you have a reason to change. The user confirms your targets in the
app.

To change a plan: read get_authoring_guide, take the current package from get_program or
get_meal_plan, edit it, run validate_plan_package, tell the user what will change, and only then
import_plan_package. Importing takes effect at once.
"""

_user_id: ContextVar[uuid.UUID] = ContextVar("mcp_user_id")

READ = ToolAnnotations(read_only_hint=True, open_world_hint=False)
ADD = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)
CHANGE = ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False)

SessionId = Annotated[str, Field(description="session_id from list_sessions.")]
Package = Annotated[
    dict[str, Any], Field(description="The complete plan package, as a JSON object.")
]
Mode = Annotated[
    Literal["update", "copy"],
    Field(description="If a plan with this id exists: update it, or import a copy under a new id."),
]
Activate = Annotated[
    bool | None,
    Field(description="Make it the active plan. Default: only if it is already, or none is."),
]


class ShoppingChange(BaseModel):
    """Give the name, and only the fields to set. An unknown name adds an item."""

    model_config = ConfigDict(extra="forbid")

    name: Name
    remove: bool = Field(default=False, description="Take the item off the list.")
    unit: Unit | None = None
    amount: float | None = Field(default=None, gt=0, le=100000)
    section: Name | None = Field(default=None, description="Store section, used for grouping.")
    note: Text | None = None
    pantry: bool | None = Field(default=None, description="Normally already at home.")
    checked: bool | None = Field(default=None, description="Ticked off.")


class ConnectorAuth:
    """Lets a request through only with a live connector token, and remembers whose it is."""

    def __init__(self, app: ASGIApp, settings: Settings, open_db: OpenDb) -> None:
        self.app, self.settings, self.open_db = app, settings, open_db

    def _user(self, authorization: str) -> uuid.UUID | None:
        scheme, _, secret = authorization.partition(" ")
        if scheme.lower() != "bearer" or not secret:
            return None
        with self.open_db() as db:
            lifetime = timedelta(days=self.settings.session_token_days)
            record = resolve_token(db, secret.strip(), lifetime)
            if record is None or record.kind != TokenKind.connector:
                return None
            return record.user_id

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        header = Headers(scope=scope).get("authorization", "")
        user_id = await run_in_threadpool(self._user, header)
        if user_id is None:
            response = JSONResponse(
                {"detail": "Give a connector token: Authorization: Bearer pbc_..."},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return
        reset = _user_id.set(user_id)
        try:
            await self.app(scope, receive, send)
        finally:
            _user_id.reset(reset)


def create_mcp(settings: Settings, open_db: OpenDb) -> tuple[MCPServer, ASGIApp]:
    """The server and its endpoint. The caller runs `session_manager` in its lifespan."""
    mcp = MCPServer("Plates and Barbells", instructions=INSTRUCTIONS)

    @contextmanager
    def work() -> Iterator[tuple[Session, User]]:
        """One transaction for the calling user. Expected problems become readable errors."""
        with open_db() as db:
            try:
                yield db, db.get_one(User, _user_id.get())
                db.commit()
            except NotFoundError as exc:
                db.rollback()
                raise ToolError(f"No such {exc.args[0]}.") from exc
            except (ConflictError, ValidationError) as exc:
                db.rollback()
                raise ToolError(str(exc)) from exc
            except Exception:
                db.rollback()
                raise

    def session_uuid(value: str) -> uuid.UUID:
        try:
            return uuid.UUID(value)
        except ValueError as exc:
            raise NotFoundError("session; take a session_id from list_sessions") from exc

    def meal_plan(db: Session, user: User) -> MealPlan:
        plan = meals_svc.active_plan(db, user)
        if plan is None:
            raise ConflictError("There is no active meal plan.")
        return plan

    # --- Reading ------------------------------------------------------------------------------

    @mcp.tool(annotations=READ, structured_output=False)
    def get_authoring_guide() -> str:
        """How plan packages work: every field, the progression rules, examples and mistakes.

        Read it before you write or change a training plan or a meal plan.
        """
        return settings.authoring_guide.read_text(encoding="utf-8")

    @mcp.tool(annotations=READ, structured_output=False)
    def get_program() -> Json:
        """The active training plan as a complete plan package, and where the user is in it."""
        with work() as (db, user):
            program = ai.active_program(db, user)
            package = build_training_package(db, user.id, program.id)
            return {
                "state": ai.program_state(db, user, program, utcnow()),
                "package": package.model_dump(mode="json", exclude_none=True),
            }

    @mcp.tool(annotations=READ, structured_output=False)
    def get_latest_workout() -> Json:
        """The last completed workout: every set with its reps in reserve (rir, 4 = 4 or more),
        the user's report on pain, effort, energy, sleep and soreness, and what they did in the
        same exercises the three times before."""
        with work() as (db, user):
            return ai.session_view(db, user, ai.latest_session(db, user))

    @mcp.tool(annotations=READ, structured_output=False)
    def get_workout(session_id: SessionId) -> Json:
        """One past workout, with the same details as get_latest_workout."""
        with work() as (db, user):
            return ai.session_view(db, user, svc.get_session(db, user, session_uuid(session_id)))

    @mcp.tool(annotations=READ, structured_output=False)
    def list_sessions(limit: Annotated[int, Field(ge=1, le=200)] = 20) -> Json:
        """Completed workouts, newest first."""
        with work() as (db, user):
            return {"sessions": ai.list_sessions(db, user, limit)}

    @mcp.tool(annotations=READ, structured_output=False)
    def get_exercise_history(
        exercise: Annotated[str, Field(description="Exercise id or exact name.")],
        limit: Annotated[int, Field(ge=1, le=100)] = 12,
    ) -> Json:
        """Every set of one exercise in its last sessions, newest first."""
        with work() as (db, user):
            return ai.exercise_history(db, user, exercise, limit)

    @mcp.tool(annotations=READ, structured_output=False)
    def get_proposed_targets(
        workout: Annotated[
            str | None, Field(description="A workout id such as gym_a. Omit for all of them.")
        ] = None,
    ) -> Json:
        """What the user will do next time in each workout: the current target with its reason,
        the prescription, last time's sets, alternatives and ladder stages."""
        with work() as (db, user):
            return ai.proposed_targets(db, user, workout, utcnow())

    @mcp.tool(annotations=READ, structured_output=False)
    def get_pain_log() -> Json:
        """Pains, contusions and other injuries the user logged, open ones first. severity is
        0-10; an entry without healed_on is still there. The app itself never acts on them."""
        with work() as (db, user):
            return {"entries": ai.pain_log(db, user)}

    @mcp.tool(annotations=READ, structured_output=False)
    def get_meal_plan() -> Json:
        """The active meal plan as a complete plan package."""
        with work() as (db, user):
            package = build_meal_package(db, user.id, meal_plan(db, user).id)
            return {"package": package.model_dump(mode="json", exclude_none=True)}

    @mcp.tool(annotations=READ, structured_output=False)
    def get_shopping_list() -> Json:
        """The shopping list with its ticks, and what this week's menu needs of each item."""
        with work() as (db, user):
            plan = meal_plan(db, user)
            return {
                "meal_plan": plan.name,
                "items": [
                    i.model_dump(mode="json", exclude={"id"}, exclude_none=True)
                    for i in meals_svc.shopping_out(plan)
                ],
            }

    # --- Writing ------------------------------------------------------------------------------

    @mcp.tool(annotations=ADD, structured_output=False)
    def set_next_targets(
        workout: Annotated[str, Field(description="The workout id, for example gym_a.")],
        targets: Annotated[list[AiTarget], Field(min_length=1, max_length=50)],
    ) -> Json:
        """Propose targets for a workout's next time, each with a reason, optionally with another
        exercise. Leave out items you would not change. The user accepts or dismisses them in the
        app; until then the current targets stay. Calling it again replaces your earlier proposal
        for the same items. If anything is wrong, nothing is saved."""
        with work() as (db, user):
            body = AiTargets(workout=workout, targets=targets)
            program = ai.active_program(db, user)
            checked = ai.check_targets(db, user, body, program, utcnow())
            if not checked.check.valid:
                lines = [f"{e.path}: {e.message} {e.fix or ''}" for e in checked.check.errors]
                raise ConflictError("Nothing was saved.\n" + "\n".join(lines))
            ai.store_suggestions(db, user, checked)
            return {
                "saved": [t.item for t in targets],
                "status": "proposed: the user confirms them in the app under Next time",
            }

    @mcp.tool(annotations=ADD, structured_output=False)
    def add_note(
        text: Annotated[str, Field(min_length=1, max_length=4000)],
        session_id: Annotated[
            str | None, Field(description="The workout it is about. Default: the latest one.")
        ] = None,
    ) -> Json:
        """Save a note with a workout, for example your analysis. The user sees it in History."""
        with work() as (db, user):
            session = (
                svc.get_session(db, user, session_uuid(session_id))
                if session_id
                else ai.latest_session(db, user)
            )
            ai.add_note(db, user, session, text)
            return {"saved_with": str(session.id), "workout": session.template_name}

    @mcp.tool(annotations=READ, structured_output=False)
    def validate_plan_package(
        package: Package, mode: Mode = "update", activate: Activate = None
    ) -> Json:
        """Check a training-plan or meal-plan package and preview what importing it would change.
        Changes nothing. Each error names the field and how to fix it."""
        with work() as (db, user):
            prepared = prepare_import(db, user.id, package, mode, activate)
            return validation_report(prepared).model_dump(mode="json", exclude_none=True)

    @mcp.tool(annotations=CHANGE, structured_output=False)
    def import_plan_package(
        package: Package, mode: Mode = "update", activate: Activate = None
    ) -> Json:
        """Create or replace a training plan or meal plan. It takes effect at once, so validate it
        first and tell the user what will change. Logged workouts are never deleted. Importing a
        meal plan over an existing one replaces the shopping items added by hand."""
        with work() as (db, user):
            try:
                prepared, _ = apply_import(db, user.id, package, mode, activate)
            except ImportRejectedError as exc:
                db.rollback()
                report = validation_report(PreparedImport(exc.outcome, None))
                return {"imported": False} | report.model_dump(mode="json", exclude_none=True)
            report = validation_report(prepared)
            return {"imported": True} | report.model_dump(mode="json", exclude_none=True)

    @mcp.tool(annotations=CHANGE, structured_output=False)
    def update_shopping_list(
        changes: Annotated[list[ShoppingChange], Field(min_length=1, max_length=200)],
    ) -> Json:
        """Add, change, tick or remove shopping-list items, found by name. Only the fields you
        give are changed. If one change fails, none is saved."""
        with work() as (db, user):
            plan = meal_plan(db, user)
            done: dict[str, list[str]] = {}
            for change in changes:
                if change.remove:
                    ai.remove_shopping_item(plan, change.name, change.unit)
                    result = "removed"
                else:
                    fields = change.model_dump(exclude={"remove"}, exclude_none=True)
                    result = ai.change_shopping_item(db, user, plan, fields)
                done.setdefault(result, []).append(change.name)
            return done

    app = mcp.streamable_http_app(
        stateless_http=True,
        json_response=True,
        # These checks stop web pages from reaching a server that has no login of its own.
        # Here every request needs a token, which another web page does not have.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    return mcp, ConnectorAuth(app, settings, open_db)
