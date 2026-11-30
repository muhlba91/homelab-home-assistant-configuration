"""Strict schema validation for the dashboard config and the entity IDs it names."""

from dashboard.schema.checks import ENERGY_TAB, GROUP_NAMES, SchemaException, validate
from dashboard.schema.derive import expand
from dashboard.schema.entities import (
    PLUG_FAULTS,
    entity_ids,
    registry_entities,
    room_entities,
    walk,
)
from dashboard.schema.spec import DEVICES, ENTITY, ENTITY_ID, Int, List, Obj, Str

__all__ = [
    "DEVICES",
    "ENERGY_TAB",
    "ENTITY",
    "ENTITY_ID",
    "GROUP_NAMES",
    "PLUG_FAULTS",
    "Int",
    "List",
    "Obj",
    "SchemaException",
    "Str",
    "entity_ids",
    "expand",
    "registry_entities",
    "room_entities",
    "validate",
    "walk",
]
