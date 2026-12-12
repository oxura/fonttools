from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from fontTools.designspaceLib import DesignSpaceDocument
from fontTools.feaLib.ast import LocationDefinition, _formatCoordinate
from fontTools.ttLib.ttFont import TTFont
from fontTools.varLib.models import (
    VariationModel,
    noRound,
    normalizeValue,
    piecewiseLinearMap,
)

import typing
import warnings

if typing.TYPE_CHECKING:
    from typing import Self


@dataclass(frozen=True)
class AxisValue:
    """A coordinate with an explicit unit or a one-step adjustment."""

    value: float
    suffix: str

    def __str__(self):
        return f"{_formatCoordinate(self.value)}{self.suffix}"


LocationTuple = tuple[tuple[str, float | AxisValue], ...]
"""A hashable location."""


def Location(location: Mapping[str, float | AxisValue]) -> LocationTuple:
    """Create a hashable location from a dictionary-like location."""
    return tuple(sorted(location.items()))


class VariableScalar:
    """A scalar with different values at different points in the designspace."""

    values: dict[LocationTuple | LocationDefinition, int]
    """Values at inline or named locations. Must include the default location
    by the time of building."""

    def __init__(self, location_value=None):
        self.values = {
            Location(location): value
            for location, value in (location_value or {}).items()
        }
        # Deprecated: only used by the add_to_variation_store() backwards-compat
        # shim. New code should use VariableScalarBuilder instead.
        self.axes = []

    def __repr__(self):
        items = []
        for location, value in self.values.items():
            if isinstance(location, LocationDefinition):
                items.append(f"@{location.name}:{value}")
            elif location:
                loc = ",".join(
                    f"{ax.rstrip()}={_formatCoordinate(coord)}"
                    for ax, coord in location
                )
                items.append("%s:%i" % (loc, value))
            else:
                items.append("%i" % value)
        return "(" + (" ".join(items)) + ")"

    @property
    def does_vary(self) -> bool:
        values = list(self.values.values())
        return any(v != values[0] for v in values[1:])

    def add_value(self, location: Mapping[str, float], value: int):
        self.values[Location(location)] = value

    def add_to_variation_store(self, store_builder, model_cache=None, avar=None):
        """Deprecated: use VariableScalarBuilder.add_to_variation_store() instead."""
        warnings.warn(
            "VariableScalar.add_to_variation_store() is deprecated. "
            "Use VariableScalarBuilder.add_to_variation_store() instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        if not self.axes:
            raise ValueError(
                ".axes must be defined on variable scalar before calling "
                "add_to_variation_store()"
            )
        builder = VariableScalarBuilder(
            axis_triples={
                ax.axisTag: (ax.minValue, ax.defaultValue, ax.maxValue)
                for ax in self.axes
            },
            axis_mappings=({} if avar is None else dict(avar.segments)),
            model_cache=model_cache if model_cache is not None else {},
        )
        return builder.add_to_variation_store(self, store_builder)


def _design_triples(doc, axis_triples):
    return {
        axis.tag: tuple(map(axis.map_forward, axis_triples[axis.tag]))
        for axis in doc.axes
        if axis.tag in axis_triples
    }


@dataclass
class VariableScalarBuilder:
    """A helper class for building variable scalars, or otherwise interrogating
    their variation model for interpolation or similar."""

    axis_triples: dict[str, tuple[float, float, float]]
    """Minimum, default, and maximum for each axis in user-coordinates."""
    axis_mappings: dict[str, Mapping[float, float]]
    """Optional mappings from normalized user-coordinates to normalized
    design-coordinates."""

    model_cache: dict[tuple[LocationTuple, ...], VariationModel]
    """We often use the same exact locations (i.e. font sources) for a large
    number of variable scalars. Instead of creating a model for each, cache
    them. Cache by user-location to avoid repeated mapping computations."""

    design_triples: dict[str, tuple[float, float, float]] = field(default_factory=dict)
    """Minimum, default, maximum in design units, unavailable from fvar/avar alone."""

    @classmethod
    def from_ttf(
        cls, ttf: TTFont, designspace: DesignSpaceDocument | None = None
    ) -> Self:
        axis_triples = {
            axis.axisTag: (axis.minValue, axis.defaultValue, axis.maxValue)
            for axis in ttf["fvar"].axes
        }
        return cls(
            axis_triples=axis_triples,
            design_triples=(
                _design_triples(designspace, axis_triples)
                if designspace is not None
                else {}
            ),
            axis_mappings=(
                {}
                if (avar := ttf.get("avar")) is None
                else {axis: segments for axis, segments in avar.segments.items()}
            ),
            model_cache={},
        )

    @classmethod
    def from_designspace(cls, doc: DesignSpaceDocument) -> Self:
        axis_triples = {
            axis.tag: (axis.minimum, axis.default, axis.maximum) for axis in doc.axes
        }
        design_triples = _design_triples(doc, axis_triples)
        return cls(
            axis_triples=axis_triples,
            design_triples=design_triples,
            axis_mappings={
                axis.tag: {
                    normalizeValue(user, axis_triples[axis.tag]): normalizeValue(
                        design, design_triples[axis.tag], allow_decreasing=True
                    )
                    for user, design in axis.map
                }
                for axis in doc.axes
                if axis.map
            },
            model_cache={},
        )

    def _fully_specify_location(
        self, location: LocationTuple | LocationDefinition
    ) -> LocationTuple:
        """Validate a location and fill in missing axes with user-space defaults."""

        if isinstance(location, LocationDefinition):
            location = location.coordinates.items()
        full = {}
        for axtag, value in location:
            if axtag not in self.axis_triples:
                raise ValueError("Unknown axis %s in %s" % (axtag, location))
            if (
                isinstance(value, AxisValue)
                and value.suffix.startswith("d")
                and axtag not in self.design_triples
            ):
                raise ValueError(
                    f"Design units require a designspace with axis {axtag}"
                )
            full[axtag] = value

        for axtag, (_, axis_default, _) in self.axis_triples.items():
            if axtag not in full:
                full[axtag] = axis_default

        return Location(full)

    def _normalize_axis(self, tag, coordinate):
        suffix = ""
        if isinstance(coordinate, AxisValue):
            suffix = coordinate.suffix
            coordinate = coordinate.value
        if suffix.startswith("n"):
            normalized = coordinate
        elif suffix.startswith("d"):
            normalized = normalizeValue(
                coordinate, self.design_triples[tag], allow_decreasing=True
            )
        else:
            normalized = normalizeValue(coordinate, self.axis_triples[tag])
            # Only user coordinates need avar (per-axis mappings only).
            mapping = self.axis_mappings.get(tag)
            if mapping is not None:
                normalized = piecewiseLinearMap(normalized, mapping)

        if suffix.endswith("+"):
            normalized += 1 / 16384
        elif suffix.endswith("-"):
            normalized -= 1 / 16384
        if not -1 <= normalized <= 1:
            raise ValueError(f"Adjusted coordinate outside normalized range for {tag}")
        return normalized

    def _normalize_location(self, location: LocationTuple) -> dict[str, float]:
        return {tag: self._normalize_axis(tag, value) for tag, value in location}

    def _full_locations_and_values(
        self, scalar: VariableScalar
    ) -> list[tuple[LocationTuple, int]]:
        """Return a list of (fully-specified location, value) pairs,
        preserving order and length of scalar.values."""

        return [
            (self._fully_specify_location(loc), val)
            for loc, val in scalar.values.items()
        ]

    def default_value(self, scalar: VariableScalar) -> int:
        """Get the default value of a variable scalar."""

        for location, value in self._full_locations_and_values(scalar):
            if all(
                (
                    self._normalize_axis(tag, coord) == 0
                    if isinstance(coord, AxisValue)
                    else coord == self.axis_triples[tag][1]
                )
                for tag, coord in location
            ):
                return value

        raise ValueError("Default value could not be found")

    def value_at_location(
        self, scalar: VariableScalar, location: LocationTuple
    ) -> float:
        """Interpolate the value of a scalar from a user-location."""

        location = self._fully_specify_location(location)
        pairs = self._full_locations_and_values(scalar)

        # If user location matches exactly, no axis mapping or variation model needed.
        for loc, val in pairs:
            if loc == location:
                return val

        values = [val for _, val in pairs]
        normalized_location = self._normalize_location(location)

        value = self.model(scalar).interpolateFromMasters(normalized_location, values)
        if value is None:
            raise ValueError("Insufficient number of values to interpolate")

        return value

    def model(self, scalar: VariableScalar) -> VariationModel:
        """Return a variation model based on a scalar's values.

        Variable scalars with the same fully-specified user-locations will use
        the same cached variation model."""

        pairs = self._full_locations_and_values(scalar)
        cache_key = tuple(loc for loc, _ in pairs)

        cached_model = self.model_cache.get(cache_key)
        if cached_model is not None:
            return cached_model

        normalized_locations = [self._normalize_location(loc) for loc, _ in pairs]
        axisOrder = list(self.axis_triples.keys())
        model = self.model_cache[cache_key] = VariationModel(
            normalized_locations, axisOrder=axisOrder
        )

        return model

    def get_deltas_and_supports(self, scalar: VariableScalar):
        """Calculate deltas and supports from this scalar's variation model."""
        values = list(scalar.values.values())
        return self.model(scalar).getDeltasAndSupports(values, round=round)

    def add_to_variation_store(
        self, scalar: VariableScalar, store_builder
    ) -> tuple[int, int]:
        """Serialize this scalar's variation model to a store, returning the
        default value and variation index."""

        deltas, supports = self.get_deltas_and_supports(scalar)
        store_builder.setSupports(supports)
        index = store_builder.storeDeltas(deltas, round=noRound)

        # NOTE: Default value should be an exact integer by construction of
        #       VariableScalar.
        return int(self.default_value(scalar)), index
