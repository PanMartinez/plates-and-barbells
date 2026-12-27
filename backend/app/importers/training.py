"""Import a validated training-plan package: plan the changes (the preview), then apply them.

Rules that keep history safe:
- Exercises are a per-user library. They are matched by id, then by name, and never deleted.
- Re-importing a program with the same id updates it in place. Ladders, workouts and items are
  matched by their ids, so targets and ladder progress survive.
- Removed workouts and items are deleted, but sessions and logged sets are never deleted: they
  keep a snapshot of the workout name and lose only the link to the removed template.
"""

import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.exporters.plan_package import build_training_package
from app.importers.plan_diff import ladder_changes, program_changes, workout_changes
from app.importers.preview import ImportPreview, PreviewChange
from app.models import (
    Exercise,
    Ladder,
    LadderStage,
    Program,
    SetLog,
    Target,
    TemplateItem,
    TemplateItemAlternative,
    WorkoutTemplate,
)
from app.models.enums import Tracking
from app.packages.training import ExerciseDef, ItemDef, TrainingPlanPackage

ImportMode = Literal["update", "copy"]


def exercise_values(d: ExerciseDef) -> dict[str, Any]:
    return {
        "name": d.name,
        "muscle_group": d.muscle_group,
        "equipment": d.equipment,
        "tracking": Tracking(d.tracking),
        "unilateral": d.unilateral,
        "increment": Decimal(str(d.increment)),
        "loadable": d.loadable,
        "note": d.note,
        "garmin_category": d.garmin_category,
        "garmin_name": d.garmin_name,
    }


def _diff(obj: object, values: dict[str, Any]) -> list[str]:
    out = []
    for name, new in values.items():
        old = getattr(obj, name)
        if old != new:
            out.append(f"{name}: {_show(old)} -> {_show(new)}")
    return out


def _show(value: Any) -> str:
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    return str(getattr(value, "value", value))


@dataclass
class TrainingImportPlan:
    package: TrainingPlanPackage
    preview: ImportPreview
    exercises: dict[str, Exercise | None] = field(default_factory=dict)
    existing_program: Program | None = None


def _load_program(db: Session, user_id: uuid.UUID, key: str) -> Program | None:
    return db.scalar(
        select(Program)
        .where(Program.user_id == user_id, Program.key == key)
        .options(
            selectinload(Program.ladders).selectinload(Ladder.stages),
            selectinload(Program.templates)
            .selectinload(WorkoutTemplate.items)
            .selectinload(TemplateItem.alternatives),
        )
    )


def _free_key(db: Session, user_id: uuid.UUID, base: str) -> str:
    taken = set(db.scalars(select(Program.key).where(Program.user_id == user_id)))
    n = 1
    candidate = f"{base[:58]}_copy"
    while candidate in taken:
        n += 1
        candidate = f"{base[:56]}_copy_{n}"
    return candidate


def _with_library_keys(
    pkg: TrainingPlanPackage, matched: dict[str, Exercise | None]
) -> TrainingPlanPackage:
    """The package as it will read once saved: exercises matched by name get the library's id."""
    keys = {d.id: (e.key if (e := matched[d.id]) else d.id) for d in pkg.exercises}
    out = pkg.model_copy(deep=True)
    for d in out.exercises:
        d.id = keys[d.id]
    for ladder in out.ladders:
        for stage in ladder.stages:
            stage.exercise = keys[stage.exercise]
    for workout in out.workouts:
        # Settle the item ids first: they come from the ids in the package, as on import.
        for item, key in zip(workout.items, workout.item_keys(), strict=True):
            item.id = key
        for item in workout.items:
            item.exercise = keys[item.exercise] if item.exercise else None
            item.alternatives = [keys[a] for a in item.alternatives]
    return out


def plan_training_import(
    db: Session,
    user_id: uuid.UUID,
    pkg: TrainingPlanPackage,
    mode: ImportMode = "update",
    activate: bool | None = None,
) -> TrainingImportPlan:
    changes: list[PreviewChange] = []
    clashes: list[str] = []

    # Exercises: by id, then by name (case-insensitive). Each library entry is used once.
    library = list(db.scalars(select(Exercise).where(Exercise.user_id == user_id)))
    by_key = {e.key: e for e in library}
    by_name = {e.name.casefold(): e for e in library}
    package_keys = {d.id for d in pkg.exercises}
    matched: dict[str, Exercise | None] = {}
    used: set[uuid.UUID] = set()
    for d in pkg.exercises:
        existing = by_key.get(d.id)
        matched_by: Literal["id", "name"] | None = "id" if existing else None
        if existing is None:
            candidate = by_name.get(d.name.casefold())
            if candidate is not None and candidate.key not in package_keys:
                existing, matched_by = candidate, "name"
        if existing is not None and existing.id in used:
            existing, matched_by = None, None
        matched[d.id] = existing
        if existing is None:
            changes.append(PreviewChange(entity="exercise", key=d.id, name=d.name, action="create"))
            continue
        used.add(existing.id)
        diff = _diff(existing, exercise_values(d))
        changes.append(
            PreviewChange(
                entity="exercise",
                key=existing.key,
                name=d.name,
                action="update" if diff else "unchanged",
                matched_by=matched_by,
                details=diff,
            )
        )
        if matched_by == "name":
            clashes.append(
                f"Exercise '{d.name}' already exists with id '{existing.key}'; "
                f"the package id '{d.id}' will use it."
            )
        if existing.tracking != Tracking(d.tracking):
            logged = db.scalar(
                select(func.count()).select_from(SetLog).where(SetLog.exercise_id == existing.id)
            )
            if logged:
                clashes.append(
                    f"Exercise '{existing.key}' changes tracking from "
                    f"{existing.tracking.value} to {d.tracking}; its {logged} logged "
                    "sets keep their values."
                )

    # Program: update in place, or import as a copy under a new key.
    existing_program = _load_program(db, user_id, pkg.id)
    target_key, target_name = pkg.id, pkg.name
    action: Literal["create", "update", "copy"] = "create"
    if existing_program is not None:
        if mode == "copy":
            action, target_key = "copy", _free_key(db, user_id, pkg.id)
            target_name = f"{pkg.name} (copy)"
            existing_program = None
        else:
            action = "update"
            clashes.append(
                f"Program '{existing_program.name}' ({pkg.id}) already exists and "
                "will be updated. Logged sessions and sets are kept."
            )
    program_change = PreviewChange(
        entity="program", key=target_key, name=target_name, action="create"
    )
    changes.insert(0, program_change)

    if existing_program is None:
        changes += [
            PreviewChange(entity="ladder", key=lad.id, name=lad.name, action="create")
            for lad in pkg.ladders
        ]
        changes += [
            PreviewChange(
                entity="workout",
                key=w.id,
                name=w.name,
                action="create",
                details=[f"{len(w.items)} exercise{'' if len(w.items) == 1 else 's'}"],
            )
            for w in pkg.workouts
        ]
    else:
        saved = build_training_package(db, user_id, existing_program.id)
        new = _with_library_keys(pkg, matched)
        names = {e.key: e.name for e in library} | {d.id: d.name for d in new.exercises}
        names |= {lad.id: lad.name for lad in [*saved.ladders, *new.ladders]}

        def named(key: str) -> str:
            return names.get(key, key)

        def set_details(change: PreviewChange, details: list[str]) -> PreviewChange:
            change.action, change.details = "update" if details else "unchanged", details
            return change

        set_details(program_change, program_changes(saved, new))
        saved_ladders = {lad.id: lad for lad in saved.ladders}
        saved_workouts = {w.id: w for w in saved.workouts}
        old_ladders = {lad.key: lad for lad in existing_program.ladders}
        for lad in new.ladders:
            change = PreviewChange(entity="ladder", key=lad.id, name=lad.name, action="create")
            if lad.id in saved_ladders:
                change.matched_by = "id"
                set_details(change, ladder_changes(saved_ladders[lad.id], lad, named))
            changes.append(change)
        for key in old_ladders.keys() - {lad.id for lad in pkg.ladders}:
            changes.append(
                PreviewChange(entity="ladder", key=key, name=old_ladders[key].name, action="delete")
            )
        old_templates = {t.key: t for t in existing_program.templates}
        for w in new.workouts:
            old = old_templates.get(w.id)
            if old is None:
                changes.append(
                    PreviewChange(entity="workout", key=w.id, name=w.name, action="create")
                )
                continue
            change = PreviewChange(
                entity="workout", key=w.id, name=w.name, action="update", matched_by="id"
            )
            changes.append(set_details(change, workout_changes(saved_workouts[w.id], w, named)))
            saved_items = zip(
                saved_workouts[w.id].item_keys(), saved_workouts[w.id].items, strict=True
            )
            kept = set(w.item_keys())
            for key, item in saved_items:
                if key in kept:
                    continue
                changes.append(
                    PreviewChange(
                        entity="item",
                        key=f"{w.id}.{key}",
                        name=f"{named(item.ref)} ({w.name})",
                        action="delete",
                        details=["Its next target is removed; logged sets are kept."],
                    )
                )
        for key in old_templates.keys() - {w.id for w in pkg.workouts}:
            changes.append(
                PreviewChange(
                    entity="workout",
                    key=key,
                    name=old_templates[key].name,
                    action="delete",
                    details=["Past sessions keep their history and the workout name."],
                )
            )

    active = db.scalar(select(Program).where(Program.user_id == user_id, Program.is_active))
    if activate is None:
        will_activate = active is None or (
            existing_program is not None and active is not None and active.id == existing_program.id
        )
    else:
        will_activate = activate
    if (
        will_activate
        and active is not None
        and (existing_program is None or active.id != existing_program.id)
    ):
        clashes.append(f"'{active.name}' stops being the active program.")

    preview = ImportPreview(
        format="training-plan",
        target_key=target_key,
        target_name=target_name,
        action=action,
        will_activate=will_activate,
        changes=changes,
        clashes=clashes,
    )
    return TrainingImportPlan(pkg, preview, matched, existing_program)


def apply_training_import(db: Session, user_id: uuid.UUID, plan: TrainingImportPlan) -> Program:
    """Apply a plan made by plan_training_import. The caller commits."""
    pkg, preview = plan.package, plan.preview

    exercises: dict[str, Exercise] = {}
    for d in pkg.exercises:
        values = exercise_values(d)
        existing = plan.exercises.get(d.id)
        if existing is None:
            existing = Exercise(user_id=user_id, key=d.id, **values)
            db.add(existing)
        else:
            for name, value in values.items():
                setattr(existing, name, value)
            existing.archived_at = None  # in use again
        exercises[d.id] = existing
    db.flush()

    program = plan.existing_program
    if program is None:
        program = Program(user_id=user_id, key=preview.target_key)
        db.add(program)
    program.name = preview.target_name
    program.description = pkg.description
    program.start_date = pkg.start_date
    program.weeks = pkg.weeks
    program.units = pkg.units
    program.rules = pkg.rules.model_dump(mode="json")
    program.warmup = [w.model_dump(mode="json", exclude_none=True) for w in pkg.warmup]
    db.flush()

    ladders = _apply_ladders(db, user_id, program, pkg, exercises)
    stale_ladders = [lad for lad in program.ladders if lad.key not in ladders]
    _apply_templates(db, user_id, program, pkg, exercises, ladders)
    for ladder in stale_ladders:
        program.ladders.remove(ladder)
    db.flush()

    if preview.will_activate:
        db.execute(
            update(Program)
            .where(Program.user_id == user_id, Program.id != program.id)
            .values(is_active=False)
        )
        db.flush()
        program.is_active = True
        db.flush()
    return program


def _apply_ladders(
    db: Session,
    user_id: uuid.UUID,
    program: Program,
    pkg: TrainingPlanPackage,
    exercises: dict[str, Exercise],
) -> dict[str, Ladder]:
    existing = {lad.key: lad for lad in program.ladders}
    out: dict[str, Ladder] = {}
    for position, d in enumerate(pkg.ladders):
        ladder = existing.get(d.id)
        if ladder is None:
            ladder = Ladder(user_id=user_id, key=d.id, current_stage=1)
            program.ladders.append(ladder)
        ladder.name, ladder.advance, ladder.note, ladder.position = (
            d.name,
            d.advance,
            d.note,
            position,
        )
        stages = {s.stage: s for s in ladder.stages}
        # The user is at an exercise, not a number: follow it when stages are added or moved.
        here = stages.get(ladder.current_stage)
        followed = next(
            (s.stage for s in d.stages if here and exercises[s.exercise].id == here.exercise_id),
            None,
        )
        wanted = {s.stage for s in d.stages}
        for stage in [s for s in ladder.stages if s.stage not in wanted]:
            ladder.stages.remove(stage)
        db.flush()
        for s in d.stages:
            row = stages.get(s.stage)
            if row is None:
                row = LadderStage(user_id=user_id, stage=s.stage)
                ladder.stages.append(row)
            row.earliest_week = s.earliest_week
            row.exercise_id = exercises[s.exercise].id
            row.optional = s.optional
            row.note = s.note
        ladder.current_stage = followed or min(max(ladder.current_stage, 1), max(wanted))
        out[d.id] = ladder
    db.flush()
    return out


def _apply_templates(
    db: Session,
    user_id: uuid.UUID,
    program: Program,
    pkg: TrainingPlanPackage,
    exercises: dict[str, Exercise],
    ladders: dict[str, Ladder],
) -> None:
    existing = {t.key: t for t in program.templates}
    wanted = {w.id for w in pkg.workouts}
    for template in [t for t in program.templates if t.key not in wanted]:
        program.templates.remove(template)
    db.flush()

    for position, w in enumerate(pkg.workouts):
        template = existing.get(w.id)
        if template is None:
            template = WorkoutTemplate(user_id=user_id, key=w.id)
            program.templates.append(template)
        template.name, template.weekday, template.optional, template.position = (
            w.name,
            w.weekday,
            w.optional,
            position,
        )

        keys = w.item_keys()
        old_items = {i.key: i for i in template.items}
        for item in [i for i in template.items if i.key not in set(keys)]:
            template.items.remove(item)
        db.flush()
        for item_position, (key, d) in enumerate(zip(keys, w.items, strict=True)):
            item = old_items.get(key)
            if item is None:
                item = TemplateItem(user_id=user_id, key=key)
                template.items.append(item)
            _apply_item(db, user_id, item, d, item_position, exercises, ladders)
    db.flush()


def _apply_item(
    db: Session,
    user_id: uuid.UUID,
    item: TemplateItem,
    d: ItemDef,
    position: int,
    exercises: dict[str, Exercise],
    ladders: dict[str, Ladder],
) -> None:
    exercise_id = exercises[d.exercise].id if d.exercise else None
    ladder_id = ladders[d.ladder].id if d.ladder else None
    slot_changed = item.id is not None and (
        item.exercise_id != exercise_id or item.ladder_id != ladder_id
    )
    item.position = position
    item.exercise_id, item.ladder_id = exercise_id, ladder_id
    item.sets = d.sets
    item.rep_min, item.rep_max = d.reps if d.reps else (None, None)
    item.seconds = d.seconds
    item.rest_seconds = d.rest_seconds
    item.target_rir = d.rir
    item.per_side = d.per_side
    item.note = d.note
    if slot_changed:
        # A different exercise in this slot: the old target no longer applies.
        db.execute(
            update(Target)
            .where(Target.template_item_id == item.id, Target.is_active)
            .values(is_active=False)
        )

    wanted = [exercises[a].id for a in d.alternatives]
    for alt in [a for a in item.alternatives if a.exercise_id not in wanted]:
        item.alternatives.remove(alt)
    db.flush()
    current = {a.exercise_id: a for a in item.alternatives}
    for alt_position, exercise_id_ in enumerate(wanted):
        alt = current.get(exercise_id_)
        if alt is None:
            alt = TemplateItemAlternative(user_id=user_id, exercise_id=exercise_id_)
            item.alternatives.append(alt)
        alt.position = alt_position
