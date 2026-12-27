"""Describe in plain words what an import changes in a program that already exists.

Works on two packages, the saved program and the new one, so anything a package can say is
compared and an edit cannot go unmentioned in the preview.
"""

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

from app.packages.training import ItemDef, LadderDef, TrainingPlanPackage, WorkoutDef

Named = Callable[[str], str]

# Texts and structures too long to print: the preview only says that they changed.
LONG = {"description", "note", "warmup", "set_overrides", "pain_hold", "avoid"}
LABELS = {
    "rir": "reps in reserve",
    "target_rir": "reps in reserve",
    "rest_seconds": "rest, s",
    "warmup": "warm-up",
    "set_overrides": "set changes",
    "pain_hold": "pain rule",
    "avoid": "exercises left out",
    "regression_pct": "weight cut, %",
    "regression_after_sessions": "misses in a row",
    "seconds_increment": "seconds added to holds",
    "deload_set_reduction": "fewer sets in a deload",
    "earliest_week": "from week",
}


def _show(value: Any) -> str:
    if value is None or value == []:
        return "none"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, tuple):
        return "-".join(str(v) for v in dict.fromkeys(value))
    if isinstance(value, list):
        return ", ".join(_show(v) for v in value)
    if isinstance(value, float):
        return f"{value:g}"
    return str(getattr(value, "value", value))


def _fields(old: BaseModel, new: BaseModel, skip: set[str]) -> list[str]:
    out = []
    for name in type(new).model_fields:
        before, after = getattr(old, name), getattr(new, name)
        if name in skip or before == after:
            continue
        label = LABELS.get(name, name.replace("_", " "))
        if name in LONG:
            out.append(f"{label} changed")
        else:
            out.append(f"{label}: {_show(before)} -> {_show(after)}")
    return out


def _reordered(old: list[str], new: list[str]) -> bool:
    return [k for k in old if k in new] != [k for k in new if k in old]


def program_changes(old: TrainingPlanPackage, new: TrainingPlanPackage) -> list[str]:
    parts = {"format", "version", "id", "rules", "exercises", "ladders", "workouts"}
    out = _fields(old, new, parts) + _fields(old.rules, new.rules, set())
    if _reordered([w.id for w in old.workouts], [w.id for w in new.workouts]):
        out.append("order of workouts changed")
    if _reordered([lad.id for lad in old.ladders], [lad.id for lad in new.ladders]):
        out.append("order of ladders changed")
    return out


def ladder_changes(old: LadderDef, new: LadderDef, named: Named) -> list[str]:
    out = _fields(old, new, {"id", "stages"})
    before = {s.stage: s for s in old.stages}
    for stage in new.stages:
        was = before.pop(stage.stage, None)
        label = f"stage {stage.stage}"
        if was is None:
            out.append(f"{label} added: {named(stage.exercise)}")
            continue
        if was.exercise != stage.exercise:
            out.append(f"{label}: {named(was.exercise)} -> {named(stage.exercise)}")
        out += [f"{label}, {c}" for c in _fields(was, stage, {"stage", "exercise"})]
    out += [f"stage {s.stage} removed: {named(s.exercise)}" for s in before.values()]
    return out


def workout_changes(old: WorkoutDef, new: WorkoutDef, named: Named) -> list[str]:
    """Everything but removed items, which the preview lists on their own."""
    out = _fields(old, new, {"id", "items"})
    before = dict(zip(old.item_keys(), old.items, strict=True))
    after = dict(zip(new.item_keys(), new.items, strict=True))
    for key, item in after.items():
        was = before.get(key)
        name = named(item.ref)
        if was is None:
            out.append(f"{name} added: {_prescription(item)}")
            continue
        if was.ref != item.ref:
            out.append(f"{named(was.ref)} -> {name}")
        out += [
            f"{name}, {c}" for c in _fields(was, item, {"id", "exercise", "ladder", "alternatives"})
        ]
        if was.alternatives != item.alternatives:
            alternatives = ", ".join(named(a) for a in item.alternatives)
            out.append(f"{name}, alternatives: {alternatives or 'none'}")
    if _reordered(list(before), list(after)):
        out.append("order of exercises changed")
    return out


def _prescription(item: ItemDef) -> str:
    amount = _show(item.reps) if item.reps else f"{item.seconds} s"
    return f"{item.sets} x {amount}"
