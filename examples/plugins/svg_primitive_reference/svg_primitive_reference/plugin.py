"""Bounded standard-library SVG-to-primitive-spec analysis.

This adapter accepts only flat primitive SVG documents. It does not render,
resolve references, load another plugin, or infer semantics from unsupported
SVG features. Its JSON result is the exact input shape expected by OWOW's
native ``svg.synthesize.primitives`` operation.
"""

from __future__ import annotations

import io
import json
import math
import re
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence
from fractions import Fraction
from typing import Any

from owow.adapters.base import AdapterHandler, AdapterInput, ExecutionContext


OP_SVG_TO_PRIMITIVES = "scene2d.analyze.svg-to-primitives"

_SVG_NAMESPACE = "http://www.w3.org/2000/svg"
_MAX_INPUT_BYTES = 8 * 1024 * 1024
_MAX_OUTPUT_BYTES = 8 * 1024 * 1024
_MAX_SHAPES = 1_000
_MAX_GROUPS = 1_000
_MAX_OUTPUT_SHAPES = 1_000
_MAX_POINTS = 10_000
_MAX_PATH_COMMANDS = 10_000
_MAX_PATH_INPUT_SEGMENTS = 10_000
_MAX_PATH_OUTPUT_SEGMENTS = 10_000
_MAX_XML_DEPTH = 16
_MAX_CURVE_DEPTH = 16
_MAX_CURVE_SEGMENTS = 256
_CURVE_TOLERANCE = 0.25
_READ_CHUNK_BYTES = 64 * 1024
_JSON_CHUNK_BYTES = 64 * 1024
_MAX_ABSOLUTE_NUMBER = 1_000_000.0

_NUMBER_TOKEN = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_RGB_INTEGER_COLOR = re.compile(
    r"rgb\([ \t\r\n]*([0-9]+)[ \t\r\n]*,[ \t\r\n]*([0-9]+)"
    r"[ \t\r\n]*,[ \t\r\n]*([0-9]+)[ \t\r\n]*\)",
    re.IGNORECASE | re.ASCII,
)
_RGB_PERCENT_NUMBER = r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
_RGB_PERCENT_COLOR = re.compile(
    rf"rgb\([ \t\r\n]*({_RGB_PERCENT_NUMBER})%"
    rf"[ \t\r\n]*,[ \t\r\n]*({_RGB_PERCENT_NUMBER})%"
    rf"[ \t\r\n]*,[ \t\r\n]*({_RGB_PERCENT_NUMBER})%"
    rf"[ \t\r\n]*\)",
    re.IGNORECASE | re.ASCII,
)
_HSL_NUMBER = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
_HSL_PERCENT_NUMBER = r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
_HSL_COLOR = re.compile(
    rf"hsl\([ \t\r\n\f]*({_HSL_NUMBER})[ \t\r\n\f]*,[ \t\r\n\f]*"
    rf"({_HSL_PERCENT_NUMBER})%[ \t\r\n\f]*,[ \t\r\n\f]*"
    rf"({_HSL_PERCENT_NUMBER})%[ \t\r\n\f]*\)",
    re.IGNORECASE | re.ASCII,
)
_MAX_COLOR_NUMBER_TOKEN_CHARS = 64
_MAX_COLOR_NUMBER_EXPONENT = 323
_ROOT_LENGTH_TOKEN = re.compile(
    r"(?P<number>[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)(?P<unit>[A-Za-z]*)"
)
_PATH_NUMBER_TOKEN = re.compile(r"[+-]?(?:[0-9]+\.[0-9]+|\.[0-9]+|[0-9]+)(?:[eE][+-]?[0-9]+)?")
_PATH_COMMANDS = set("MmLlHhVvCcSsQqTtAaZz")
_PATH_WHITESPACE = " \t\r\n"
_CSS_WHITESPACE = " \t\r\n\f"
_SVG_STYLE_PROPERTIES = {"fill", "stroke", "stroke-width", "opacity"}
_SVG_GROUP_STYLE_PROPERTIES = {"fill", "stroke", "stroke-width"}
_MAX_STYLE_CHARACTERS = 4096
_MAX_STYLE_DECLARATIONS = 8
_XML_DECLARATION = re.compile(r"\A<\?xml(?:[ \t\r\n])([^?]*)\?>")
_XML_ENCODING = re.compile(r"\bencoding\s*=\s*(['\"])(.*?)\1", re.IGNORECASE | re.DOTALL)
_SVG_SHAPE_ATTRIBUTES: dict[str, set[str]] = {
    "rect": {"x", "y", "width", "height", "rx", "ry"},
    "circle": {"cx", "cy", "r"},
    "ellipse": {"cx", "cy", "rx", "ry"},
    "line": {"x1", "y1", "x2", "y2"},
    "polygon": {"points"},
    "polyline": {"points"},
    "path": {"d"},
}
_SVG_SHARED_ATTRIBUTES = {"fill", "stroke", "stroke-width", "opacity"}
_SVG_SAFE_PAINTS = {"none", "black", "white", "red", "green", "blue", "transparent"}
# CSS Color 3's fixed sRGB names (the SVG 1.0 keyword palette), normalized to
# the six-digit representation accepted by the native primitive contract.
_SVG_CSS3_FIXED_COLOR_HEX = {
    "aliceblue": "#f0f8ff",
    "antiquewhite": "#faebd7",
    "aqua": "#00ffff",
    "aquamarine": "#7fffd4",
    "azure": "#f0ffff",
    "beige": "#f5f5dc",
    "bisque": "#ffe4c4",
    "black": "#000000",
    "blanchedalmond": "#ffebcd",
    "blue": "#0000ff",
    "blueviolet": "#8a2be2",
    "brown": "#a52a2a",
    "burlywood": "#deb887",
    "cadetblue": "#5f9ea0",
    "chartreuse": "#7fff00",
    "chocolate": "#d2691e",
    "coral": "#ff7f50",
    "cornflowerblue": "#6495ed",
    "cornsilk": "#fff8dc",
    "crimson": "#dc143c",
    "cyan": "#00ffff",
    "darkblue": "#00008b",
    "darkcyan": "#008b8b",
    "darkgoldenrod": "#b8860b",
    "darkgray": "#a9a9a9",
    "darkgreen": "#006400",
    "darkgrey": "#a9a9a9",
    "darkkhaki": "#bdb76b",
    "darkmagenta": "#8b008b",
    "darkolivegreen": "#556b2f",
    "darkorange": "#ff8c00",
    "darkorchid": "#9932cc",
    "darkred": "#8b0000",
    "darksalmon": "#e9967a",
    "darkseagreen": "#8fbc8f",
    "darkslateblue": "#483d8b",
    "darkslategray": "#2f4f4f",
    "darkslategrey": "#2f4f4f",
    "darkturquoise": "#00ced1",
    "darkviolet": "#9400d3",
    "deeppink": "#ff1493",
    "deepskyblue": "#00bfff",
    "dimgray": "#696969",
    "dimgrey": "#696969",
    "dodgerblue": "#1e90ff",
    "firebrick": "#b22222",
    "floralwhite": "#fffaf0",
    "forestgreen": "#228b22",
    "fuchsia": "#ff00ff",
    "gainsboro": "#dcdcdc",
    "ghostwhite": "#f8f8ff",
    "gold": "#ffd700",
    "goldenrod": "#daa520",
    "gray": "#808080",
    "green": "#008000",
    "greenyellow": "#adff2f",
    "grey": "#808080",
    "honeydew": "#f0fff0",
    "hotpink": "#ff69b4",
    "indianred": "#cd5c5c",
    "indigo": "#4b0082",
    "ivory": "#fffff0",
    "khaki": "#f0e68c",
    "lavender": "#e6e6fa",
    "lavenderblush": "#fff0f5",
    "lawngreen": "#7cfc00",
    "lemonchiffon": "#fffacd",
    "lightblue": "#add8e6",
    "lightcoral": "#f08080",
    "lightcyan": "#e0ffff",
    "lightgoldenrodyellow": "#fafad2",
    "lightgray": "#d3d3d3",
    "lightgreen": "#90ee90",
    "lightgrey": "#d3d3d3",
    "lightpink": "#ffb6c1",
    "lightsalmon": "#ffa07a",
    "lightseagreen": "#20b2aa",
    "lightskyblue": "#87cefa",
    "lightslategray": "#778899",
    "lightslategrey": "#778899",
    "lightsteelblue": "#b0c4de",
    "lightyellow": "#ffffe0",
    "lime": "#00ff00",
    "limegreen": "#32cd32",
    "linen": "#faf0e6",
    "magenta": "#ff00ff",
    "maroon": "#800000",
    "mediumaquamarine": "#66cdaa",
    "mediumblue": "#0000cd",
    "mediumorchid": "#ba55d3",
    "mediumpurple": "#9370db",
    "mediumseagreen": "#3cb371",
    "mediumslateblue": "#7b68ee",
    "mediumspringgreen": "#00fa9a",
    "mediumturquoise": "#48d1cc",
    "mediumvioletred": "#c71585",
    "midnightblue": "#191970",
    "mintcream": "#f5fffa",
    "mistyrose": "#ffe4e1",
    "moccasin": "#ffe4b5",
    "navajowhite": "#ffdead",
    "navy": "#000080",
    "oldlace": "#fdf5e6",
    "olive": "#808000",
    "olivedrab": "#6b8e23",
    "orange": "#ffa500",
    "orangered": "#ff4500",
    "orchid": "#da70d6",
    "palegoldenrod": "#eee8aa",
    "palegreen": "#98fb98",
    "paleturquoise": "#afeeee",
    "palevioletred": "#db7093",
    "papayawhip": "#ffefd5",
    "peachpuff": "#ffdab9",
    "peru": "#cd853f",
    "pink": "#ffc0cb",
    "plum": "#dda0dd",
    "powderblue": "#b0e0e6",
    "purple": "#800080",
    "red": "#ff0000",
    "rosybrown": "#bc8f8f",
    "royalblue": "#4169e1",
    "saddlebrown": "#8b4513",
    "salmon": "#fa8072",
    "sandybrown": "#f4a460",
    "seagreen": "#2e8b57",
    "seashell": "#fff5ee",
    "sienna": "#a0522d",
    "silver": "#c0c0c0",
    "skyblue": "#87ceeb",
    "slateblue": "#6a5acd",
    "slategray": "#708090",
    "slategrey": "#708090",
    "snow": "#fffafa",
    "springgreen": "#00ff7f",
    "steelblue": "#4682b4",
    "tan": "#d2b48c",
    "teal": "#008080",
    "thistle": "#d8bfd8",
    "tomato": "#ff6347",
    "turquoise": "#40e0d0",
    "violet": "#ee82ee",
    "wheat": "#f5deb3",
    "white": "#ffffff",
    "whitesmoke": "#f5f5f5",
    "yellow": "#ffff00",
    "yellowgreen": "#9acd32",
}
_XML_WHITESPACE = " \t\r\n"
_CSS_ABSOLUTE_LENGTH_TO_PX = {
    "px": 1.0,
    "in": 96.0,
    "cm": 96.0 / 2.54,
    "mm": (96.0 / 2.54) / 10.0,
    "q": (96.0 / 2.54) / 40.0,
    "pt": 96.0 / 72.0,
    "pc": 96.0 / 6.0,
}


class SvgPrimitiveAdapterError(ValueError):
    """The SVG is malformed or outside the declared primitive profile."""


class _SvgPathBudget:
    """Bound explicit commands, source segments and emitted straight chords."""

    def __init__(self) -> None:
        self.commands = 0
        self.input_segments = 0
        self.output_segments = 0

    def add_command(self) -> None:
        self.commands += 1
        if self.commands > _MAX_PATH_COMMANDS:
            raise SvgPrimitiveAdapterError("Le SVG dépasse 10000 commandes de chemin.")

    def add_input_segment(self) -> None:
        self.input_segments += 1
        if self.input_segments > _MAX_PATH_INPUT_SEGMENTS:
            raise SvgPrimitiveAdapterError("Le SVG dépasse 10000 segments de chemin source.")

    def add_output_segments(self, count: int = 1) -> None:
        self.output_segments += count
        if self.output_segments > _MAX_PATH_OUTPUT_SEGMENTS:
            raise SvgPrimitiveAdapterError("Le SVG dépasse 10000 segments de chemin aplatis.")


class _SvgPathTokenReader:
    """Scan commands and numbers without materializing an unbounded token list."""

    def __init__(self, value: str) -> None:
        self.value = value
        self.index = 0
        self.previous_kind: str | None = None

    def next(self) -> tuple[str, str] | None:
        had_whitespace = False
        while self.index < len(self.value) and self.value[self.index] in _PATH_WHITESPACE:
            self.index += 1
            had_whitespace = True
        if self.index >= len(self.value):
            return None

        comma_before = False
        if self.value[self.index] == ",":
            if self.previous_kind not in {"number", "arc_flag"}:
                raise SvgPrimitiveAdapterError("Une virgule de chemin SVG doit suivre un nombre.")
            comma_before = True
            self.index += 1
            while self.index < len(self.value) and self.value[self.index] in _PATH_WHITESPACE:
                self.index += 1
            if self.index >= len(self.value) or self.value[self.index] == ",":
                raise SvgPrimitiveAdapterError("Un séparateur virgule de chemin est incomplet.")

        character = self.value[self.index]
        if character.isascii() and character.isalpha():
            if comma_before:
                raise SvgPrimitiveAdapterError("Une virgule ne peut pas précéder une commande de chemin.")
            token = ("command", character)
            self.index += 1
        else:
            match = _PATH_NUMBER_TOKEN.match(self.value, self.index)
            if match is None:
                raise SvgPrimitiveAdapterError("Le chemin SVG contient un token invalide.")
            spelling = match.group(0)
            if (
                self.previous_kind == "number"
                and not had_whitespace
                and not comma_before
                and spelling[0] not in "+-."
            ):
                raise SvgPrimitiveAdapterError("Des nombres adjacents sont ambigus dans le chemin SVG.")
            token = ("number", spelling)
            self.index = match.end()

        self.previous_kind = token[0]
        return token

    def next_arc_flag(self, *, require_separator: bool = False) -> str:
        """Read one SVG arc flag, allowing the two flags to be adjacent."""

        separator_start = self.index
        while self.index < len(self.value) and self.value[self.index] in _PATH_WHITESPACE:
            self.index += 1
        had_separator = self.index > separator_start
        if self.index < len(self.value) and self.value[self.index] == ",":
            if self.previous_kind not in {"number", "arc_flag"}:
                raise SvgPrimitiveAdapterError("Une virgule de chemin SVG doit suivre un nombre.")
            had_separator = True
            self.index += 1
            while self.index < len(self.value) and self.value[self.index] in _PATH_WHITESPACE:
                self.index += 1
            if self.index >= len(self.value) or self.value[self.index] == ",":
                raise SvgPrimitiveAdapterError("Un séparateur virgule de chemin est incomplet.")

        if require_separator and not had_separator:
            raise SvgPrimitiveAdapterError("Un séparateur est requis avant le premier drapeau d'arc.")

        if self.index >= len(self.value) or self.value[self.index] not in "01":
            raise SvgPrimitiveAdapterError("Les drapeaux d'arc SVG doivent être le caractère 0 ou 1.")
        flag = self.value[self.index]
        self.index += 1
        self.previous_kind = "arc_flag"
        return flag


def _checked_path_point(x: float, y: float, label: str) -> tuple[float, float]:
    if not math.isfinite(x) or not math.isfinite(y):
        raise SvgPrimitiveAdapterError(f"{label} calculé n'est pas fini.")
    if abs(x) > _MAX_ABSOLUTE_NUMBER or abs(y) > _MAX_ABSOLUTE_NUMBER:
        raise SvgPrimitiveAdapterError(f"{label} calculé dépasse ±1000000.")
    return x, y


def _midpoint(first: tuple[float, float], second: tuple[float, float]) -> tuple[float, float]:
    return _checked_path_point((first[0] + second[0]) / 2.0, (first[1] + second[1]) / 2.0, "Un point de subdivision")


def _distance_to_segment(
    point: tuple[float, float], start: tuple[float, float], end: tuple[float, float]
) -> float:
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    length_squared = dx * dx + dy * dy
    if length_squared == 0.0:
        return math.hypot(point[0] - start[0], point[1] - start[1])
    projection = ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / length_squared
    projection = min(1.0, max(0.0, projection))
    nearest_x = start[0] + projection * dx
    nearest_y = start[1] + projection * dy
    return math.hypot(point[0] - nearest_x, point[1] - nearest_y)


def _curve_is_flat(
    control_points: tuple[tuple[float, float], ...], tolerance: float
) -> bool:
    """Bound the Bézier hull's distance to the finite endpoint segment."""

    start = control_points[0]
    end = control_points[-1]
    # A Bézier lies inside its control hull. Distance to the endpoint segment is
    # convex, so the control-point bound also bounds the entire curve.
    return all(
        _distance_to_segment(control, start, end) <= tolerance
        for control in control_points[1:-1]
    )


def _split_curve(
    control_points: tuple[tuple[float, float], ...]
) -> tuple[tuple[tuple[float, float], ...], tuple[tuple[float, float], ...]]:
    if len(control_points) == 3:
        first, control, end = control_points
        first_mid = _midpoint(first, control)
        second_mid = _midpoint(control, end)
        middle = _midpoint(first_mid, second_mid)
        return (first, first_mid, middle), (middle, second_mid, end)
    if len(control_points) == 4:
        first, control_one, control_two, end = control_points
        first_one = _midpoint(first, control_one)
        middle_controls = _midpoint(control_one, control_two)
        second_two = _midpoint(control_two, end)
        first_two = _midpoint(first_one, middle_controls)
        second_one = _midpoint(middle_controls, second_two)
        middle = _midpoint(first_two, second_one)
        return (first, first_one, first_two, middle), (middle, second_one, second_two, end)
    raise SvgPrimitiveAdapterError("Le profil de Bézier doit être quadratique ou cubique.")


def _flatten_curve(
    control_points: tuple[tuple[float, float], ...],
    budget: _SvgPathBudget,
    tolerance: float,
) -> list[tuple[float, float]]:
    """Approximate one quadratic/cubic curve with bounded De Casteljau splits."""

    pending: list[tuple[tuple[tuple[float, float], ...], int]] = [(control_points, 0)]
    endpoints: list[tuple[float, float]] = []
    while pending:
        segment, depth = pending.pop()
        if _curve_is_flat(segment, tolerance):
            endpoints.append(segment[-1])
            if len(endpoints) > _MAX_CURVE_SEGMENTS:
                raise SvgPrimitiveAdapterError("Une courbe dépasse 256 segments aplatis.")
            budget.add_output_segments()
            continue
        if depth >= _MAX_CURVE_DEPTH:
            raise SvgPrimitiveAdapterError("La tolérance Bézier exige plus de 16 subdivisions.")
        if len(endpoints) + len(pending) + 2 > _MAX_CURVE_SEGMENTS:
            raise SvgPrimitiveAdapterError("Une courbe exige plus de 256 segments aplatis.")
        left, right = _split_curve(segment)
        pending.append((right, depth + 1))
        pending.append((left, depth + 1))
    return endpoints


def _flatten_arc(
    start: tuple[float, float],
    end: tuple[float, float],
    radius_x: float,
    radius_y: float,
    rotation_degrees: float,
    large_arc: bool,
    sweep: bool,
    tolerance: float,
) -> list[tuple[float, float]]:
    """Flatten one SVG endpoint-parameterized elliptical arc within tolerance."""

    if start == end:
        return []
    radius_x = abs(radius_x)
    radius_y = abs(radius_y)
    if radius_x == 0.0 or radius_y == 0.0:
        return [end]

    phi = math.radians(rotation_degrees % 360.0)
    cos_phi = math.cos(phi)
    sin_phi = math.sin(phi)
    half_dx = (start[0] - end[0]) / 2.0
    half_dy = (start[1] - end[1]) / 2.0
    x_prime = cos_phi * half_dx + sin_phi * half_dy
    y_prime = -sin_phi * half_dx + cos_phi * half_dy

    ratio_x = x_prime / radius_x
    ratio_y = y_prime / radius_y
    radius_ratio = math.hypot(ratio_x, ratio_y)
    if not math.isfinite(radius_ratio):
        raise SvgPrimitiveAdapterError("La correction des rayons d'arc n'est pas finie.")

    corrected = radius_ratio > 1.0
    if corrected:
        radius_x *= radius_ratio
        radius_y *= radius_ratio
        if (
            not math.isfinite(radius_x)
            or not math.isfinite(radius_y)
            or radius_x > _MAX_ABSOLUTE_NUMBER
            or radius_y > _MAX_ABSOLUTE_NUMBER
        ):
            raise SvgPrimitiveAdapterError("Les rayons corrigés de l'arc dépassent ±1000000.")
        # Scaling the radii makes the unique center the midpoint of the endpoints.
        center_x_prime = 0.0
        center_y_prime = 0.0
    else:
        lambda_value = radius_ratio * radius_ratio
        if lambda_value <= 0.0:
            raise SvgPrimitiveAdapterError("Les paramètres de centre de l'arc sont dégénérés.")
        center_factor = math.sqrt(max(0.0, (1.0 - lambda_value) / lambda_value))
        if large_arc == sweep:
            center_factor = -center_factor
        center_x_prime = center_factor * radius_x * ratio_y
        center_y_prime = -center_factor * radius_y * ratio_x

    midpoint_x = (start[0] + end[0]) / 2.0
    midpoint_y = (start[1] + end[1]) / 2.0
    center = _checked_path_point(
        cos_phi * center_x_prime - sin_phi * center_y_prime + midpoint_x,
        sin_phi * center_x_prime + cos_phi * center_y_prime + midpoint_y,
        "Le centre d'arc",
    )

    unit_start_x = (x_prime - center_x_prime) / radius_x
    unit_start_y = (y_prime - center_y_prime) / radius_y
    unit_end_x = (-x_prime - center_x_prime) / radius_x
    unit_end_y = (-y_prime - center_y_prime) / radius_y
    if not all(
        math.isfinite(value)
        for value in (unit_start_x, unit_start_y, unit_end_x, unit_end_y)
    ):
        raise SvgPrimitiveAdapterError("Les angles d'arc calculés ne sont pas finis.")
    start_angle = math.atan2(unit_start_y, unit_start_x)
    end_angle = math.atan2(unit_end_y, unit_end_x)
    delta = end_angle - start_angle
    if sweep and delta < 0.0:
        delta += 2.0 * math.pi
    elif not sweep and delta > 0.0:
        delta -= 2.0 * math.pi

    maximum_radius = max(radius_x, radius_y)
    if maximum_radius <= tolerance:
        maximum_angle = math.pi
    else:
        cosine = 1.0 - tolerance / maximum_radius
        maximum_angle = min(math.pi, 2.0 * math.acos(cosine))
    if not math.isfinite(maximum_angle) or maximum_angle <= 0.0:
        raise SvgPrimitiveAdapterError("La tolérance d'arc ne produit pas un pas angulaire fini.")
    segment_count = max(1, math.ceil(abs(delta) / maximum_angle))
    if segment_count > _MAX_CURVE_SEGMENTS:
        raise SvgPrimitiveAdapterError("Un arc dépasse 256 segments aplatis à la tolérance 0.25.")

    points: list[tuple[float, float]] = []
    for index in range(1, segment_count + 1):
        if index == segment_count:
            points.append(end)
            continue
        angle = start_angle + delta * index / segment_count
        ellipse_x = radius_x * math.cos(angle)
        ellipse_y = radius_y * math.sin(angle)
        points.append(
            _checked_path_point(
                cos_phi * ellipse_x - sin_phi * ellipse_y + center[0],
                sin_phi * ellipse_x + cos_phi * ellipse_y + center[1],
                "Un point d'arc",
            )
        )
    return points


class _SvgPathParser:
    """Parse a bounded path and emit one polygon/polyline per subpath."""

    def __init__(
        self,
        value: str,
        budget: _SvgPathBudget,
        maximum_points: int,
        tolerance: float = _CURVE_TOLERANCE,
    ) -> None:
        self.reader = _SvgPathTokenReader(value)
        self.budget = budget
        self.tolerance = tolerance
        self.maximum_points = maximum_points
        self.completed_point_count = 0
        self.subpaths: list[tuple[str, list[float]]] = []
        self.points: list[tuple[float, float]] = []
        self.current = (0.0, 0.0)
        self.start: tuple[float, float] | None = None
        self.closed = False
        self.active_command: str | None = None
        self.last_cubic_control: tuple[float, float] | None = None
        self.last_quadratic_control: tuple[float, float] | None = None

    def _append_point(self, point: tuple[float, float]) -> None:
        self.points.append(_checked_path_point(point[0], point[1], "Le point du chemin"))
        # A closed subpath may have one explicit terminal copy of its start.
        # It is removed when that subpath is finalized.
        if self.completed_point_count + len(self.points) > self.maximum_points + 1:
            raise SvgPrimitiveAdapterError("Les points polygon/polyline dépassent le budget agrégé.")

    def _finish_subpath(self) -> None:
        if self.start is None or len(self.points) < 2:
            raise SvgPrimitiveAdapterError("Un chemin doit produire au moins deux points.")
        if self.closed and self.points[-1] == self.points[0]:
            self.points.pop()
        minimum_points = 3 if self.closed else 2
        if len(self.points) < minimum_points:
            raise SvgPrimitiveAdapterError(
                f"Un chemin {'fermé' if self.closed else 'ouvert'} exige au moins {minimum_points} points."
            )
        if self.completed_point_count + len(self.points) > self.maximum_points:
            raise SvgPrimitiveAdapterError("Le document dépasse 10000 points polygon/polyline au total.")
        if len(self.subpaths) >= _MAX_OUTPUT_SHAPES:
            raise SvgPrimitiveAdapterError("Le document dépasse 1000 primitives polygon/polyline émises.")

        flat_points = [coordinate for point in self.points for coordinate in point]
        self.subpaths.append(("polygon" if self.closed else "polyline", flat_points))
        self.completed_point_count += len(self.points)
        self.points = []
        self.start = None
        self.closed = False
        self.active_command = None
        self._reset_controls()

    def _read_values(self, count: int) -> list[float]:
        values: list[float] = []
        for _ in range(count):
            token = self.reader.next()
            if token is None or token[0] != "number":
                raise SvgPrimitiveAdapterError("Une commande de chemin a un groupe de paramètres incomplet.")
            values.append(_parse_number(token[1], "Une valeur de chemin"))
        return values

    def _point_from_pair(self, x: float, y: float, relative: bool, label: str) -> tuple[float, float]:
        if relative:
            x += self.current[0]
            y += self.current[1]
        return _checked_path_point(x, y, label)

    def _reset_controls(self) -> None:
        self.last_cubic_control = None
        self.last_quadratic_control = None

    def _process_move(self, command: str) -> None:
        x, y = self._read_values(2)
        point = self._point_from_pair(x, y, command == "m", "Le point initial")
        self.current = point
        self.start = point
        self._append_point(point)
        self._reset_controls()
        self.active_command = "l" if command == "m" else "L"

    def _process_segment(self, command: str) -> None:
        normalized = command.upper()
        relative = command.islower()
        self.budget.add_input_segment()

        if normalized == "L":
            x, y = self._read_values(2)
            endpoint = self._point_from_pair(x, y, relative, "Une extrémité de ligne")
            self._append_point(endpoint)
            self.budget.add_output_segments()
            self.current = endpoint
            self._reset_controls()
            return

        if normalized == "H":
            x = self._read_values(1)[0]
            endpoint = _checked_path_point(
                self.current[0] + x if relative else x,
                self.current[1],
                "Une extrémité horizontale",
            )
            self._append_point(endpoint)
            self.budget.add_output_segments()
            self.current = endpoint
            self._reset_controls()
            return

        if normalized == "V":
            y = self._read_values(1)[0]
            endpoint = _checked_path_point(
                self.current[0],
                self.current[1] + y if relative else y,
                "Une extrémité verticale",
            )
            self._append_point(endpoint)
            self.budget.add_output_segments()
            self.current = endpoint
            self._reset_controls()
            return

        if normalized == "A":
            radius_x, radius_y, rotation = self._read_values(3)
            large_arc = self.reader.next_arc_flag(require_separator=True) == "1"
            sweep = self.reader.next_arc_flag() == "1"
            x, y = self._read_values(2)
            endpoint = self._point_from_pair(x, y, relative, "L'extrémité elliptique")
            flattened = _flatten_arc(
                self.current,
                endpoint,
                radius_x,
                radius_y,
                rotation,
                large_arc,
                sweep,
                self.tolerance,
            )
            self.budget.add_output_segments(len(flattened))
            for point in flattened:
                self._append_point(point)
            self.current = endpoint
            self._reset_controls()
            return

        if normalized == "C":
            values = self._read_values(6)
            control_one = self._point_from_pair(values[0], values[1], relative, "Le premier contrôle cubique")
            control_two = self._point_from_pair(values[2], values[3], relative, "Le second contrôle cubique")
            endpoint = self._point_from_pair(values[4], values[5], relative, "L'extrémité cubique")
            control_points = (self.current, control_one, control_two, endpoint)
            flattened = _flatten_curve(control_points, self.budget, self.tolerance)
            for point in flattened:
                self._append_point(point)
            self.current = endpoint
            self.last_cubic_control = control_two
            self.last_quadratic_control = None
            return

        if normalized == "S":
            values = self._read_values(4)
            if self.last_cubic_control is None:
                control_one = self.current
            else:
                control_one = _checked_path_point(
                    2.0 * self.current[0] - self.last_cubic_control[0],
                    2.0 * self.current[1] - self.last_cubic_control[1],
                    "Le contrôle cubique réfléchi",
                )
            control_two = self._point_from_pair(values[0], values[1], relative, "Le second contrôle cubique")
            endpoint = self._point_from_pair(values[2], values[3], relative, "L'extrémité cubique")
            flattened = _flatten_curve(
                (self.current, control_one, control_two, endpoint), self.budget, self.tolerance
            )
            for point in flattened:
                self._append_point(point)
            self.current = endpoint
            self.last_cubic_control = control_two
            self.last_quadratic_control = None
            return

        if normalized == "Q":
            values = self._read_values(4)
            control = self._point_from_pair(values[0], values[1], relative, "Le contrôle quadratique")
            endpoint = self._point_from_pair(values[2], values[3], relative, "L'extrémité quadratique")
            flattened = _flatten_curve((self.current, control, endpoint), self.budget, self.tolerance)
            for point in flattened:
                self._append_point(point)
            self.current = endpoint
            self.last_cubic_control = None
            self.last_quadratic_control = control
            return

        if normalized == "T":
            values = self._read_values(2)
            if self.last_quadratic_control is None:
                control = self.current
            else:
                control = _checked_path_point(
                    2.0 * self.current[0] - self.last_quadratic_control[0],
                    2.0 * self.current[1] - self.last_quadratic_control[1],
                    "Le contrôle quadratique réfléchi",
                )
            endpoint = self._point_from_pair(values[0], values[1], relative, "L'extrémité quadratique")
            flattened = _flatten_curve((self.current, control, endpoint), self.budget, self.tolerance)
            for point in flattened:
                self._append_point(point)
            self.current = endpoint
            self.last_cubic_control = None
            self.last_quadratic_control = control
            return

        raise SvgPrimitiveAdapterError(f"La commande de chemin {command} n'est pas admise.")

    def parse(self) -> list[tuple[str, list[float]]]:
        first = self.reader.next()
        if first is None or first[0] != "command" or first[1] not in {"M", "m"}:
            raise SvgPrimitiveAdapterError("Un chemin SVG doit commencer par une commande M/m.")

        self.budget.add_command()
        self._process_move(first[1])
        while True:
            token = self.reader.next()
            if token is None:
                break
            if self.closed and (
                token[0] != "command" or token[1] not in {"M", "m"}
            ):
                raise SvgPrimitiveAdapterError(
                    "Après Z/z, seule une nouvelle commande M/m peut commencer un autre sous-chemin."
                )
            if token[0] == "command":
                command = token[1]
                if command not in _PATH_COMMANDS:
                    raise SvgPrimitiveAdapterError(f"La commande de chemin {command} est inconnue.")
                if command in {"M", "m"}:
                    self._finish_subpath()
                    self.budget.add_command()
                    self._process_move(command)
                    continue
                self.budget.add_command()
                if command in {"Z", "z"}:
                    self.budget.add_input_segment()
                    self.budget.add_output_segments()
                    self.closed = True
                    self.current = self.start or self.current
                    self._reset_controls()
                    continue
                self.active_command = command
                self._process_segment(command)
            else:
                if self.active_command is None:
                    raise SvgPrimitiveAdapterError("Un nombre de chemin n'a pas de commande active.")
                self._process_segment(self.active_command)

        self._finish_subpath()
        return self.subpaths


def handlers() -> Mapping[str, AdapterHandler]:
    """Return this optional plugin's handler mapping without probing anything."""

    return {OP_SVG_TO_PRIMITIVES: _svg_to_primitives_handler}


def _one_reader(inputs: Mapping[str, Sequence[AdapterInput]]) -> AdapterInput:
    if not isinstance(inputs, Mapping) or set(inputs) != {"document"}:
        raise SvgPrimitiveAdapterError("Les ports ne correspondent pas au contrat SVG.")
    readers = inputs.get("document")
    if not isinstance(readers, Sequence) or isinstance(readers, (str, bytes)) or len(readers) != 1:
        raise SvgPrimitiveAdapterError("Le port document exige exactement un artefact SVG.")
    reader = readers[0]
    if not callable(getattr(reader, "read", None)):
        raise SvgPrimitiveAdapterError("L'artefact SVG doit fournir un lecteur binaire borné.")
    return reader


def _read_bounded(reader: AdapterInput) -> bytes:
    """Read at most the declared input limit plus one detection byte."""

    payload = bytearray()
    while True:
        request = min(_READ_CHUNK_BYTES, _MAX_INPUT_BYTES + 1 - len(payload))
        if request <= 0:
            raise SvgPrimitiveAdapterError("Le document SVG dépasse la limite de 8 Mio.")
        try:
            chunk = reader.read(request)
        except Exception as exc:
            raise SvgPrimitiveAdapterError("La lecture du document SVG a échoué.") from exc
        if not isinstance(chunk, bytes) or len(chunk) > request:
            raise SvgPrimitiveAdapterError("Le lecteur SVG a retourné un bloc invalide ou trop grand.")
        if not chunk:
            return bytes(payload)
        if len(payload) + len(chunk) > _MAX_INPUT_BYTES:
            raise SvgPrimitiveAdapterError("Le document SVG dépasse la limite de 8 Mio.")
        payload.extend(chunk)


def _check_xml_encoding_and_markup(text: str) -> None:
    """Reject non-UTF-8 declarations, DTD/entity declarations and PIs.

    Comments are intentionally skipped here; they carry no supported scene
    information and are discarded by the parser. Other declarations, such as
    CDATA or DTD syntax, are outside this narrow profile.
    """

    declaration = _XML_DECLARATION.match(text)
    if declaration:
        encoding = _XML_ENCODING.search(declaration.group(1))
        if encoding and encoding.group(2).lower() != "utf-8":
            raise SvgPrimitiveAdapterError("Seul XML UTF-8 est accepté.")

    offset = 0
    while True:
        opening = text.find("<", offset)
        if opening < 0:
            return
        if text.startswith("<!--", opening):
            closing = text.find("-->", opening + 4)
            if closing < 0:
                raise SvgPrimitiveAdapterError("Un commentaire XML n'est pas terminé.")
            offset = closing + 3
            continue
        if text.startswith("<?", opening):
            if opening == 0 and declaration is not None:
                offset = declaration.end()
                continue
            raise SvgPrimitiveAdapterError("Les instructions de traitement XML sont refusées.")
        if text.startswith("<!", opening):
            raise SvgPrimitiveAdapterError("Les déclarations XML, DTD, entités et CDATA sont refusées.")
        offset = opening + 1


def _xml_whitespace_only(value: str | None) -> bool:
    return value is None or all(character in _XML_WHITESPACE for character in value)


def _local_name_and_namespace(tag: Any) -> tuple[str, str | None]:
    if not isinstance(tag, str):
        raise SvgPrimitiveAdapterError("Un nœud XML hors profil a été rencontré.")
    if tag.startswith("{"):
        namespace, separator, local_name = tag[1:].partition("}")
        if not separator or not namespace:
            raise SvgPrimitiveAdapterError("Un nom d'élément XML est invalide.")
        return local_name, namespace
    return tag, None


def _parse_number(token: str, label: str, *, positive: bool = False, nonnegative: bool = False) -> float:
    if not isinstance(token, str) or not _NUMBER_TOKEN.fullmatch(token):
        raise SvgPrimitiveAdapterError(f"{label} doit être un nombre décimal sans unité.")
    try:
        value = float(token)
    except (OverflowError, ValueError) as exc:
        raise SvgPrimitiveAdapterError(f"{label} dépasse la plage numérique prise en charge.") from exc
    significand = token.split("e", 1)[0].split("E", 1)[0]
    nonzero_significand = any(character in "123456789" for character in significand)
    if not math.isfinite(value) or abs(value) > _MAX_ABSOLUTE_NUMBER:
        raise SvgPrimitiveAdapterError(f"{label} doit être fini et dans ±1000000.")
    if value == 0.0 and nonzero_significand:
        raise SvgPrimitiveAdapterError(f"{label} sous-déborde vers zéro et est refusé.")
    if positive and value <= 0.0:
        raise SvgPrimitiveAdapterError(f"{label} doit être strictement positif.")
    if nonnegative and value < 0.0:
        raise SvgPrimitiveAdapterError(f"{label} doit être positif ou nul.")
    return value


def _parse_opacity(token: str) -> float:
    """Parse the historical unitless opacity or the bounded CSS percent form."""

    if isinstance(token, str) and token.endswith("%"):
        number_token = token[:-1]
        if not number_token or number_token[0] in "+-":
            raise SvgPrimitiveAdapterError(
                "opacity en pourcentage exige un nombre décimal sans signe unaire suivi de %."
            )
        percent = _parse_number(number_token, "opacity")
        if not 0.0 <= percent <= 100.0:
            raise SvgPrimitiveAdapterError(
                "opacity en pourcentage doit rester dans l'intervalle [0%, 100%]."
            )
        opacity = percent / 100.0
        if percent != 0.0 and opacity == 0.0:
            raise SvgPrimitiveAdapterError("opacity en pourcentage sous-déborde vers zéro et est refusée.")
        return opacity

    # Keep the pre-percentage parsing and range checks byte-for-byte in behavior.
    number = _parse_number(token, "opacity")
    if not 0.0 <= number <= 1.0:
        raise SvgPrimitiveAdapterError("opacity doit rester dans l'intervalle [0, 1].")
    return number


def _parse_length(
    token: str,
    label: str,
    *,
    positive: bool = False,
    nonnegative: bool = False,
) -> float:
    """Parse an SVG unitless or absolute length, preserving the unitless path."""

    if not isinstance(token, str):
        raise SvgPrimitiveAdapterError(f"{label} doit être une longueur SVG admise.")
    match = _ROOT_LENGTH_TOKEN.fullmatch(token)
    if match is None:
        raise SvgPrimitiveAdapterError(
            f"{label} doit être un nombre éventuellement suivi immédiatement d'une unité absolue admise."
        )

    number_token = match.group("number")
    unit = match.group("unit").lower()
    value = _parse_number(
        number_token, label, positive=positive, nonnegative=nonnegative
    )
    if not unit:
        # Preserve the established numeric path exactly for existing documents.
        return value
    factor = _CSS_ABSOLUTE_LENGTH_TO_PX.get(unit)
    if factor is None:
        raise SvgPrimitiveAdapterError(f"L'unité de {label} est hors du profil absolu pris en charge.")

    converted = value * factor
    if not math.isfinite(converted) or abs(converted) > _MAX_ABSOLUTE_NUMBER:
        raise SvgPrimitiveAdapterError(
            f"{label} converti en px doit rester fini et dans ±1000000."
        )
    if converted == 0.0 and value != 0.0:
        raise SvgPrimitiveAdapterError(f"{label} sous-déborde vers zéro après conversion et est refusé.")
    if positive and converted <= 0.0:
        raise SvgPrimitiveAdapterError(f"{label} converti en px doit être strictement positif.")
    if nonnegative and converted < 0.0:
        raise SvgPrimitiveAdapterError(
            f"{label} converti en px doit être positif ou nul."
        )
    return converted


def _parse_root_dimension(token: str, label: str) -> float:
    """Parse a positive root viewport length and normalize absolute units to CSS px."""

    return _parse_length(token, label, positive=True)


def _number_list(value: str, label: str, *, maximum_values: int) -> list[float]:
    """Parse strict decimal values separated by one comma or XML whitespace."""

    numbers: list[float] = []
    index = 0
    length = len(value)
    while index < length and value[index] in _XML_WHITESPACE:
        index += 1
    if index == length:
        raise SvgPrimitiveAdapterError(f"{label} ne peut pas être vide.")

    while index < length:
        match = _NUMBER_TOKEN.match(value, index)
        if match is None:
            raise SvgPrimitiveAdapterError(f"{label} contient un token numérique invalide.")
        numbers.append(_parse_number(match.group(0), label))
        if len(numbers) > maximum_values:
            raise SvgPrimitiveAdapterError(f"{label} dépasse le nombre maximal de valeurs.")
        index = match.end()
        if index == length:
            break

        separator_start = index
        while index < length and value[index] in _XML_WHITESPACE:
            index += 1
        had_whitespace = index > separator_start
        had_comma = index < length and value[index] == ","
        if had_comma:
            index += 1
            while index < length and value[index] in _XML_WHITESPACE:
                index += 1
        elif not had_whitespace:
            raise SvgPrimitiveAdapterError(f"{label} doit séparer les nombres par virgule ou espace.")

        if index == length:
            if had_comma:
                raise SvgPrimitiveAdapterError(f"{label} ne peut pas finir par une virgule.")
            break
        if value[index] == ",":
            raise SvgPrimitiveAdapterError(f"{label} ne peut pas contenir deux virgules consécutives.")

    return numbers


def _view_box_transform(
    root_attributes: Mapping[str, str], width: float, height: float
) -> tuple[tuple[float, float, float, float] | None, float]:
    """Return the viewBox mapping and source-space path tolerance.

    ``None`` denotes an identity transform and deliberately bypasses all
    arithmetic on shape values to preserve the established JSON output.
    """

    if "viewBox" not in root_attributes:
        if "preserveAspectRatio" in root_attributes:
            raise SvgPrimitiveAdapterError("preserveAspectRatio exige un viewBox dans ce profil.")
        return None, _CURVE_TOLERANCE

    viewbox = _number_list(root_attributes["viewBox"], "viewBox", maximum_values=4)
    if len(viewbox) != 4:
        raise SvgPrimitiveAdapterError("viewBox doit contenir exactement quatre nombres.")
    min_x, min_y, viewbox_width, viewbox_height = viewbox
    if viewbox_width <= 0.0 or viewbox_height <= 0.0:
        raise SvgPrimitiveAdapterError("La largeur et la hauteur de viewBox doivent être positives.")

    raw_aspect = root_attributes.get("preserveAspectRatio", "xMidYMid meet")
    if any(character.isspace() and character not in _XML_WHITESPACE for character in raw_aspect):
        raise SvgPrimitiveAdapterError("preserveAspectRatio contient un séparateur hors profil.")
    parts = [part for part in re.split(r"[ \t\r\n]+", raw_aspect.strip(_XML_WHITESPACE)) if part]

    if parts and parts[0] == "none":
        if len(parts) != 1:
            raise SvgPrimitiveAdapterError("preserveAspectRatio none ne peut pas avoir d'option supplémentaire.")
        scale_x = width / viewbox_width
        scale_y = height / viewbox_height
        if not math.isfinite(scale_x) or not math.isfinite(scale_y):
            raise SvgPrimitiveAdapterError("Les échelles viewBox calculées doivent être finies.")
        if any(
            not math.isfinite(value)
            or value <= 0.0
            or value > _MAX_ABSOLUTE_NUMBER
            for value in (scale_x, scale_y)
        ):
            raise SvgPrimitiveAdapterError(
                "Les échelles preserveAspectRatio none doivent être finies, positives et dans ±1000000."
            )
        translate_x = -min_x * scale_x
        translate_y = -min_y * scale_y
        if not math.isfinite(translate_x) or not math.isfinite(translate_y):
            raise SvgPrimitiveAdapterError("La translation viewBox calculée n'est pas finie.")
        if abs(translate_x) > _MAX_ABSOLUTE_NUMBER or abs(translate_y) > _MAX_ABSOLUTE_NUMBER:
            raise SvgPrimitiveAdapterError("La translation viewBox calculée dépasse ±1000000.")
        if scale_x == 1.0 and scale_y == 1.0 and translate_x == 0.0 and translate_y == 0.0:
            return None, _CURVE_TOLERANCE
        source_tolerance = _CURVE_TOLERANCE / max(scale_x, scale_y)
        if not math.isfinite(source_tolerance) or source_tolerance <= 0.0:
            raise SvgPrimitiveAdapterError("La tolérance d'aplatissement viewBox n'est pas finie.")
        return (scale_x, scale_y, translate_x, translate_y), source_tolerance

    if len(parts) not in {1, 2} or (len(parts) == 2 and parts[1] != "meet"):
        raise SvgPrimitiveAdapterError("Seul preserveAspectRatio <align> [meet] est pris en charge.")
    alignments = {
        "xMinYMin": (0.0, 0.0),
        "xMidYMin": (0.5, 0.0),
        "xMaxYMin": (1.0, 0.0),
        "xMinYMid": (0.0, 0.5),
        "xMidYMid": (0.5, 0.5),
        "xMaxYMid": (1.0, 0.5),
        "xMinYMax": (0.0, 1.0),
        "xMidYMax": (0.5, 1.0),
        "xMaxYMax": (1.0, 1.0),
    }
    if parts[0] not in alignments:
        raise SvgPrimitiveAdapterError(
            "preserveAspectRatio accepte uniquement les neuf alignements meet."
        )
    align_x, align_y = alignments[parts[0]]

    scale_x = width / viewbox_width
    scale_y = height / viewbox_height
    if not math.isfinite(scale_x) or not math.isfinite(scale_y):
        raise SvgPrimitiveAdapterError("Les échelles viewBox calculées doivent être finies.")
    scale = min(scale_x, scale_y)
    if not math.isfinite(scale) or scale <= 0.0 or scale > _MAX_ABSOLUTE_NUMBER:
        raise SvgPrimitiveAdapterError(
            "L'échelle viewBox calculée doit être finie, positive et dans ±1000000."
        )
    remaining_width = width - viewbox_width * scale
    remaining_height = height - viewbox_height * scale
    if not math.isfinite(remaining_width) or not math.isfinite(remaining_height):
        raise SvgPrimitiveAdapterError("Les marges viewBox calculées ne sont pas finies.")
    offset_x = max(0.0, remaining_width) * align_x
    offset_y = max(0.0, remaining_height) * align_y
    translate_x = -min_x * scale + offset_x
    translate_y = -min_y * scale + offset_y
    if not all(math.isfinite(value) for value in (translate_x, translate_y)):
        raise SvgPrimitiveAdapterError("La translation viewBox calculée n'est pas finie.")
    if abs(translate_x) > _MAX_ABSOLUTE_NUMBER or abs(translate_y) > _MAX_ABSOLUTE_NUMBER:
        raise SvgPrimitiveAdapterError("La translation viewBox calculée dépasse ±1000000.")

    if scale == 1.0 and translate_x == 0.0 and translate_y == 0.0:
        return None, _CURVE_TOLERANCE
    source_tolerance = _CURVE_TOLERANCE / scale
    if not math.isfinite(source_tolerance) or source_tolerance <= 0.0:
        raise SvgPrimitiveAdapterError("La tolérance d'aplatissement viewBox n'est pas finie.")
    return (scale, scale, translate_x, translate_y), source_tolerance


def _bounded_output_number(
    value: float, label: str, *, positive: bool = False, nonnegative: bool = False
) -> float:
    if not math.isfinite(value) or abs(value) > _MAX_ABSOLUTE_NUMBER:
        raise SvgPrimitiveAdapterError(f"{label} transformé doit rester fini et dans ±1000000.")
    if positive and value <= 0.0:
        raise SvgPrimitiveAdapterError(f"{label} transformé doit rester strictement positif.")
    if nonnegative and value < 0.0:
        raise SvgPrimitiveAdapterError(f"{label} transformé doit rester positif ou nul.")
    return value


def _apply_element_transform(
    shape: str,
    attributes: dict[str, Any],
    transform: tuple[float, float, float, float],
) -> dict[str, Any]:
    """Apply bounded axis scales and translation in user space."""

    scale_x, scale_y, translate_x, translate_y = transform
    if scale_x == 1.0 and scale_y == 1.0 and translate_x == 0.0 and translate_y == 0.0:
        return attributes

    result = dict(attributes)

    def coordinate(name: str, scale: float, offset: float) -> None:
        scaled = attributes[name] * scale
        if not math.isfinite(scaled) or (attributes[name] != 0.0 and scaled == 0.0):
            raise SvgPrimitiveAdapterError(
                f"La coordonnée {name} devient non finie ou sous-déborde après scale()."
            )
        result[name] = _bounded_output_number(
            scaled + offset, f"Coordonnée {name} après scale()/translate()"
        )

    def length(
        name: str,
        scale: float,
        *,
        positive: bool = False,
        nonnegative: bool = False,
    ) -> None:
        scaled = attributes[name] * scale
        if not math.isfinite(scaled) or (attributes[name] != 0.0 and scaled == 0.0):
            raise SvgPrimitiveAdapterError(
                f"La longueur {name} devient non finie ou sous-déborde après scale()."
            )
        result[name] = _bounded_output_number(
            scaled,
            f"Longueur {name} après scale()",
            positive=positive,
            nonnegative=nonnegative,
        )

    if shape == "rect":
        coordinate("x", scale_x, translate_x)
        coordinate("y", scale_y, translate_y)
        length("width", scale_x, positive=True)
        length("height", scale_y, positive=True)
        if "rx" in attributes:
            length("rx", scale_x, nonnegative=True)
        if "ry" in attributes:
            length("ry", scale_y, nonnegative=True)
        _bounded_output_number(
            result["x"] + result["width"], "Bord droit après transform"
        )
        _bounded_output_number(
            result["y"] + result["height"], "Bord inférieur après transform"
        )
    elif shape == "circle":
        coordinate("cx", scale_x, translate_x)
        coordinate("cy", scale_y, translate_y)
        if scale_x != scale_y:
            raise SvgPrimitiveAdapterError(
                "Un cercle doit être converti en ellipse avant une échelle anisotrope."
            )
        length("r", scale_x, positive=True)
        for value, radius, label in (
            (result["cx"], result["r"], "Bord horizontal après transform"),
            (result["cy"], result["r"], "Bord vertical après transform"),
        ):
            _bounded_output_number(value - radius, label)
            _bounded_output_number(value + radius, label)
    elif shape == "ellipse":
        coordinate("cx", scale_x, translate_x)
        coordinate("cy", scale_y, translate_y)
        length("rx", scale_x, positive=True)
        length("ry", scale_y, positive=True)
        for value, radius, label in (
            (result["cx"], result["rx"], "Bord horizontal après transform"),
            (result["cy"], result["ry"], "Bord vertical après transform"),
        ):
            _bounded_output_number(value - radius, label)
            _bounded_output_number(value + radius, label)
    elif shape == "line":
        for name in ("x1", "x2"):
            coordinate(name, scale_x, translate_x)
        for name in ("y1", "y2"):
            coordinate(name, scale_y, translate_y)

    if "points" in attributes:
        points = attributes["points"]
        translated_points: list[float] = []
        for index, value in enumerate(points):
            scale = scale_x if index % 2 == 0 else scale_y
            scaled = value * scale
            if not math.isfinite(scaled) or (value != 0.0 and scaled == 0.0):
                raise SvgPrimitiveAdapterError(
                    "Une coordonnée de points devient non finie ou sous-déborde après scale()."
                )
            offset = translate_x if index % 2 == 0 else translate_y
            axis = "X" if index % 2 == 0 else "Y"
            translated_points.append(
                _bounded_output_number(
                    scaled + offset, f"Coordonnée {axis} après scale()/translate()"
                )
            )
        result["points"] = translated_points
    if "stroke-width" in attributes:
        if scale_x != scale_y:
            raise SvgPrimitiveAdapterError(
                "stroke-width n'est pas représentable sous une échelle anisotrope."
            )
        length("stroke-width", scale_x, positive=True)
    return result


def _apply_viewbox_transform(
    shape: str,
    attributes: dict[str, Any],
    transform: tuple[float, float, float, float],
) -> dict[str, Any]:
    """Apply one checked viewport transform to a normalized shape."""

    scale_x, scale_y, translate_x, translate_y = transform

    def x_coordinate(value: float, label: str) -> float:
        return _bounded_output_number(value * scale_x + translate_x, label)

    def y_coordinate(value: float, label: str) -> float:
        return _bounded_output_number(value * scale_y + translate_y, label)

    def x_length(
        value: float,
        label: str,
        *,
        positive: bool = False,
        nonnegative: bool = False,
    ) -> float:
        return _bounded_output_number(
            value * scale_x, label, positive=positive, nonnegative=nonnegative
        )

    def y_length(
        value: float,
        label: str,
        *,
        positive: bool = False,
        nonnegative: bool = False,
    ) -> float:
        return _bounded_output_number(
            value * scale_y, label, positive=positive, nonnegative=nonnegative
        )

    result = dict(attributes)
    if shape == "rect":
        result["x"] = x_coordinate(attributes["x"], "x")
        result["y"] = y_coordinate(attributes["y"], "y")
        result["width"] = x_length(attributes["width"], "width", positive=True)
        result["height"] = y_length(attributes["height"], "height", positive=True)
        _bounded_output_number(result["x"] + result["width"], "Bord droit du rectangle")
        _bounded_output_number(result["y"] + result["height"], "Bord inférieur du rectangle")
        if scale_x == scale_y:
            for name in ("rx", "ry"):
                if name in attributes:
                    result[name] = x_length(attributes[name], name, nonnegative=True)
        elif "rx" in attributes or "ry" in attributes:
            source_rx = attributes.get("rx", attributes.get("ry", 0.0))
            source_ry = attributes.get("ry", attributes.get("rx", 0.0))
            source_rx = min(source_rx, attributes["width"] / 2.0)
            source_ry = min(source_ry, attributes["height"] / 2.0)
            if source_rx == 0.0 or source_ry == 0.0:
                source_rx = source_ry = 0.0
            result["rx"] = x_length(source_rx, "rx", nonnegative=True)
            result["ry"] = y_length(source_ry, "ry", nonnegative=True)
    elif shape == "circle":
        result["cx"] = x_coordinate(attributes["cx"], "cx")
        result["cy"] = y_coordinate(attributes["cy"], "cy")
        result["r"] = x_length(attributes["r"], "r", positive=True)
        _bounded_output_number(result["cx"] - result["r"], "Bord gauche du cercle")
        _bounded_output_number(result["cx"] + result["r"], "Bord droit du cercle")
        _bounded_output_number(result["cy"] - result["r"], "Bord supérieur du cercle")
        _bounded_output_number(result["cy"] + result["r"], "Bord inférieur du cercle")
    elif shape == "ellipse":
        result["cx"] = x_coordinate(attributes["cx"], "cx")
        result["cy"] = y_coordinate(attributes["cy"], "cy")
        result["rx"] = x_length(attributes["rx"], "rx", positive=True)
        result["ry"] = y_length(attributes["ry"], "ry", positive=True)
        _bounded_output_number(result["cx"] - result["rx"], "Bord gauche de l'ellipse")
        _bounded_output_number(result["cx"] + result["rx"], "Bord droit de l'ellipse")
        _bounded_output_number(result["cy"] - result["ry"], "Bord supérieur de l'ellipse")
        _bounded_output_number(result["cy"] + result["ry"], "Bord inférieur de l'ellipse")
    elif shape == "line":
        for name in ("x1", "x2"):
            result[name] = x_coordinate(attributes[name], name)
        for name in ("y1", "y2"):
            result[name] = y_coordinate(attributes[name], name)

    if "points" in attributes:
        points = attributes["points"]
        result["points"] = [
            coordinate
            for index in range(0, len(points), 2)
            for coordinate in (
                x_coordinate(points[index], "Un point X"),
                y_coordinate(points[index + 1], "Un point Y"),
            )
        ]
    if "stroke-width" in attributes:
        result["stroke-width"] = x_length(attributes["stroke-width"], "stroke-width", positive=True)
    return result


def _bounded_color_fraction(token: str, label: str) -> Fraction:
    """Validate a bounded decimal token and retain its exact rational value."""

    if len(token) > _MAX_COLOR_NUMBER_TOKEN_CHARS:
        raise SvgPrimitiveAdapterError(
            f"{label} dépasse la longueur numérique admise de 64 caractères."
        )
    exponent_index = max(token.find("e"), token.find("E"))
    if (
        exponent_index >= 0
        and abs(int(token[exponent_index + 1 :])) > _MAX_COLOR_NUMBER_EXPONENT
    ):
        raise SvgPrimitiveAdapterError(
            f"L'exposant de {label} dépasse le profil borné."
        )

    # This shared parser enforces the SVG numeric profile's syntax, finiteness,
    # absolute magnitude and underflow checks before exact rational arithmetic.
    _parse_number(token, label)
    mantissa = token[:exponent_index] if exponent_index >= 0 else token
    exponent = int(token[exponent_index + 1 :]) if exponent_index >= 0 else 0
    sign = -1 if mantissa.startswith("-") else 1
    if mantissa[:1] in {"+", "-"}:
        mantissa = mantissa[1:]
    integer, _, decimal = mantissa.partition(".")
    digits = integer + decimal
    numerator = sign * int(digits)
    decimal_places = len(decimal) - exponent
    if decimal_places > 0:
        return Fraction(numerator, 10**decimal_places)
    return Fraction(numerator * 10 ** (-decimal_places), 1)


def _ceil_fraction(value: Fraction) -> int:
    """Round a nonnegative rational upward without converting it to float."""

    return (value.numerator + value.denominator - 1) // value.denominator


def _parse_paint(name: str, value: str) -> str:
    if name not in {"fill", "stroke"}:
        raise SvgPrimitiveAdapterError("Un attribut de peinture inconnu a été rencontré.")
    if value == "none":
        return value
    ascii_name = value.lower() if value.isascii() else ""
    if ascii_name in _SVG_SAFE_PAINTS and ascii_name != "none":
        return ascii_name
    if ascii_name in _SVG_CSS3_FIXED_COLOR_HEX:
        return _SVG_CSS3_FIXED_COLOR_HEX[ascii_name]
    if value.startswith("#") and len(value) in {4, 7}:
        digits = value[1:]
        if all(char in "0123456789abcdefABCDEF" for char in digits):
            return "#" + "".join(char * 2 for char in digits) if len(digits) == 3 else value
    match = _RGB_PERCENT_COLOR.fullmatch(value)
    if match is not None:
        channels: list[int] = []
        for token in match.groups():
            percent = _bounded_color_fraction(token, "Composante rgb() en pourcentage")
            if not Fraction(0) <= percent <= Fraction(100):
                raise SvgPrimitiveAdapterError(
                    "Les composantes rgb() en pourcentage doivent être dans [0%, 100%]."
                )
            channels.append(_ceil_fraction(percent * Fraction(255, 100)))
        return f"#{channels[0]:02x}{channels[1]:02x}{channels[2]:02x}"
    match = _HSL_COLOR.fullmatch(value)
    if match is not None:
        hue_token, saturation_token, lightness_token = match.groups()
        hue = _bounded_color_fraction(hue_token, "Teinte hsl()") % 360
        saturation_percent = _bounded_color_fraction(
            saturation_token, "Saturation hsl()"
        )
        lightness_percent = _bounded_color_fraction(
            lightness_token, "Luminosité hsl()"
        )
        if not Fraction(0) <= saturation_percent <= Fraction(100):
            raise SvgPrimitiveAdapterError(
                "La saturation hsl() doit être dans [0%, 100%]."
            )
        if not Fraction(0) <= lightness_percent <= Fraction(100):
            raise SvgPrimitiveAdapterError(
                "La luminosité hsl() doit être dans [0%, 100%]."
            )

        saturation = saturation_percent / 100
        lightness = lightness_percent / 100
        chroma = (1 - abs(2 * lightness - 1)) * saturation
        secondary = chroma * (1 - abs((hue / 60) % 2 - 1))
        offset = lightness - chroma / 2
        if hue < 60:
            channels = (chroma, secondary, Fraction(0))
        elif hue < 120:
            channels = (secondary, chroma, Fraction(0))
        elif hue < 180:
            channels = (Fraction(0), chroma, secondary)
        elif hue < 240:
            channels = (Fraction(0), secondary, chroma)
        elif hue < 300:
            channels = (secondary, Fraction(0), chroma)
        else:
            channels = (chroma, Fraction(0), secondary)
        red, green, blue = (
            _ceil_fraction((channel + offset) * 255) for channel in channels
        )
        return f"#{red:02x}{green:02x}{blue:02x}"
    match = _RGB_INTEGER_COLOR.fullmatch(value)
    if match is not None:
        channels: list[int] = []
        for token in match.groups():
            significant_digits = token.lstrip("0") or "0"
            if len(significant_digits) > 3 or (
                len(significant_digits) == 3 and significant_digits > "255"
            ):
                raise SvgPrimitiveAdapterError(
                    "Les composantes rgb() doivent être des entiers compris entre 0 et 255."
                )
            channels.append(int(significant_digits))
        return f"#{channels[0]:02x}{channels[1]:02x}{channels[2]:02x}"
    raise SvgPrimitiveAdapterError(f"La peinture {name} n'est pas dans la palette simple admise.")


def _parse_inline_style(
    value: str, *, group: bool
) -> dict[str, str]:
    """Parse the deliberately small, declaration-only SVG style profile."""

    if len(value) > _MAX_STYLE_CHARACTERS:
        raise SvgPrimitiveAdapterError("Un attribut style SVG dépasse 4096 caractères.")
    if "\\" in value or "/*" in value or "*/" in value:
        raise SvgPrimitiveAdapterError(
            "Les échappements et commentaires CSS sont refusés dans style SVG."
        )

    stripped = value.strip(_CSS_WHITESPACE)
    if not stripped:
        return {}
    declarations = stripped.split(";")
    if declarations[-1].strip(_CSS_WHITESPACE) == "":
        declarations.pop()
    if not declarations or len(declarations) > _MAX_STYLE_DECLARATIONS:
        raise SvgPrimitiveAdapterError("Un attribut style SVG accepte au plus 8 déclarations.")

    allowed = _SVG_GROUP_STYLE_PROPERTIES if group else _SVG_STYLE_PROPERTIES
    parsed: dict[str, str] = {}
    for declaration in declarations:
        if not declaration.strip(_CSS_WHITESPACE) or declaration.count(":") != 1:
            raise SvgPrimitiveAdapterError("Une déclaration style SVG est mal formée.")
        raw_name, raw_value = declaration.split(":", 1)
        property_name = raw_name.strip(_CSS_WHITESPACE)
        property_value = raw_value.strip(_CSS_WHITESPACE)
        if not property_name.isascii() or not re.fullmatch(r"[A-Za-z-]+", property_name):
            raise SvgPrimitiveAdapterError("Un nom de propriété CSS non ASCII ou mal formé est refusé.")
        property_name = property_name.lower()
        if property_name not in allowed:
            raise SvgPrimitiveAdapterError(
                f"La propriété {property_name} n'est pas admise dans style SVG."
            )
        if not property_value or "!" in property_value:
            raise SvgPrimitiveAdapterError(
                "Une valeur style SVG est vide ou utilise une priorité CSS refusée."
            )
        if property_name in {"fill", "stroke"}:
            _parse_paint(property_name, property_value)
        elif property_name == "stroke-width":
            _parse_length(property_value, property_name, positive=True)
        else:
            _parse_opacity(property_value)
        # CSS declarations are applied in source order; a later duplicate wins.
        parsed[property_name] = property_value
    return parsed


def _parse_svg_transform(value: str) -> tuple[float, float, float, float]:
    """Parse one unitless translate() or positive axis-scale function."""

    if not value.isascii():
        raise SvgPrimitiveAdapterError("transform accepte uniquement une syntaxe ASCII.")
    normalized = value.strip(_XML_WHITESPACE)
    match = re.fullmatch(r"([a-z]+)\(([^()]*)\)", normalized, re.ASCII)
    if match is None:
        raise SvgPrimitiveAdapterError(
            "transform accepte uniquement une fonction scale() ou translate() simple."
        )
    function_name, argument_text = match.groups()
    if function_name == "translate":
        numbers = _number_list(argument_text, "translate()", maximum_values=2)
        if len(numbers) not in {1, 2}:
            raise SvgPrimitiveAdapterError("translate() exige un ou deux nombres sans unité.")
        return (1.0, 1.0, numbers[0], numbers[1] if len(numbers) == 2 else 0.0)
    if function_name == "scale":
        numbers = _number_list(argument_text, "scale()", maximum_values=2)
        if len(numbers) not in {1, 2} or any(number <= 0.0 for number in numbers):
            raise SvgPrimitiveAdapterError(
                "scale() exige un ou deux facteurs finis et strictement positifs."
            )
        return (
            numbers[0],
            numbers[1] if len(numbers) == 2 else numbers[0],
            0.0,
            0.0,
        )
    raise SvgPrimitiveAdapterError(
        "transform accepte uniquement une fonction scale() ou translate() simple."
    )


def _combine_element_transforms(
    inherited: tuple[float, float, float, float],
    local: tuple[float, float, float, float],
) -> tuple[float, float, float, float]:
    """Compose axis-scale/translation CTMs as parent × local."""

    inherited_scale_x, inherited_scale_y, inherited_x, inherited_y = inherited
    local_scale_x, local_scale_y, local_x, local_y = local
    combined_scale_x = _bounded_output_number(
        inherited_scale_x * local_scale_x, "Échelle cumulée X", positive=True
    )
    combined_scale_y = _bounded_output_number(
        inherited_scale_y * local_scale_y, "Échelle cumulée Y", positive=True
    )
    scaled_local_x = inherited_scale_x * local_x
    scaled_local_y = inherited_scale_y * local_y
    if (local_x != 0.0 and scaled_local_x == 0.0) or (
        local_y != 0.0 and scaled_local_y == 0.0
    ):
        raise SvgPrimitiveAdapterError(
            "Une translation enfant sous-déborde après composition avec scale()."
        )
    return (
        combined_scale_x,
        combined_scale_y,
        _bounded_output_number(
            scaled_local_x + inherited_x, "Translation cumulée X"
        ),
        _bounded_output_number(
            scaled_local_y + inherited_y, "Translation cumulée Y"
        ),
    )


def _shape_attributes(
    shape: str,
    raw_attributes: Mapping[str, str],
    points_total: int,
    path_budget: _SvgPathBudget,
    path_tolerance: float,
    viewport_transform: tuple[float, float, float, float] | None,
    element_transform: tuple[float, float, float, float],
) -> tuple[list[tuple[str, dict[str, Any]]], int]:
    geometry = _SVG_SHAPE_ATTRIBUTES[shape]
    allowed = geometry | _SVG_SHARED_ATTRIBUTES
    names = set(raw_attributes)
    if not names.issubset(allowed):
        raise SvgPrimitiveAdapterError(f"Attribut inconnu dans la primitive {shape}.")

    required = {"path": {"d"}} if shape == "path" else {
        "rect": {"x", "y", "width", "height"},
        "circle": {"cx", "cy", "r"},
        "ellipse": {"cx", "cy", "rx", "ry"},
        "line": {"x1", "y1", "x2", "y2"},
        "polygon": {"points"},
        "polyline": {"points"},
    }[shape]
    if not required.issubset(names):
        raise SvgPrimitiveAdapterError(f"La primitive {shape} omet un attribut géométrique requis.")

    element_scale_x, element_scale_y = element_transform[:2]
    anisotropic = element_scale_x != element_scale_y or (
        viewport_transform is not None
        and viewport_transform[0] != viewport_transform[1]
    )
    opacity_value: float | None = None
    opacity_parsed = False
    if anisotropic:
        if "stroke-width" in raw_attributes:
            raise SvgPrimitiveAdapterError(
                "stroke-width explicite n'est pas représentable sous une transformation anisotrope."
            )
        stroke = raw_attributes.get("stroke")
        has_visible_stroke = stroke is not None and stroke not in {"none", "transparent"}
        if has_visible_stroke and "opacity" in raw_attributes:
            opacity_value = _parse_opacity(raw_attributes["opacity"])
            opacity_parsed = True
            has_visible_stroke = opacity_value != 0.0
        if has_visible_stroke:
            raise SvgPrimitiveAdapterError(
                "Un trait visible n'est pas représentable sous une transformation anisotrope."
            )

    normalized: dict[str, Any] = {}
    output_shape = shape
    path_subpaths: list[tuple[str, list[float]]] = []
    if shape == "path":
        flattening_tolerance = path_tolerance / max(element_scale_x, element_scale_y)
        if not math.isfinite(flattening_tolerance) or flattening_tolerance <= 0.0:
            raise SvgPrimitiveAdapterError(
                "La tolérance d'aplatissement après scale() doit rester finie et positive."
            )
        path_subpaths = _SvgPathParser(
            raw_attributes["d"],
            path_budget,
            _MAX_POINTS - points_total,
            flattening_tolerance,
        ).parse()
        point_count = sum(len(path_points) // 2 for _path_shape, path_points in path_subpaths)
        if points_total + point_count > _MAX_POINTS:
            raise SvgPrimitiveAdapterError("Le document dépasse 10000 points polygon/polyline au total.")
        points_total += point_count

    for name, value in raw_attributes.items():
        if name == "d":
            continue
        if name in {"fill", "stroke"}:
            normalized[name] = _parse_paint(name, value)
        elif name == "points":
            remaining_values = max(0, 2 * (_MAX_POINTS - points_total))
            numbers = _number_list(value, "points", maximum_values=remaining_values)
            if len(numbers) % 2:
                raise SvgPrimitiveAdapterError("points doit contenir des paires X/Y complètes.")
            point_count = len(numbers) // 2
            minimum = 3 if shape == "polygon" else 2
            if point_count < minimum:
                raise SvgPrimitiveAdapterError(
                    f"{shape} exige au moins {minimum} paires de points."
                )
            points_total += point_count
            if points_total > _MAX_POINTS:
                raise SvgPrimitiveAdapterError("Le document dépasse 10000 points au total.")
            normalized[name] = numbers
        else:
            positive = (
                name in {"width", "height"} and shape == "rect"
            ) or (name == "r" and shape == "circle") or (
                name in {"rx", "ry"} and shape == "ellipse"
            ) or name == "stroke-width"
            nonnegative = name in {"rx", "ry"} and shape == "rect"
            if name == "opacity":
                if not opacity_parsed:
                    opacity_value = _parse_opacity(value)
                    opacity_parsed = True
                number = opacity_value
            else:
                number = _parse_length(value, name, positive=positive, nonnegative=nonnegative)
            normalized[name] = number
    if shape == "circle" and anisotropic:
        normalized = {
            "cx": normalized["cx"],
            "cy": normalized["cy"],
            "rx": normalized["r"],
            "ry": normalized["r"],
            **{name: value for name, value in normalized.items() if name != "r"},
        }
        output_shape = "ellipse"
    if shape == "path":
        if len(path_subpaths) > 1:
            if raw_attributes.get("fill") != "none":
                raise SvgPrimitiveAdapterError(
                    "Plusieurs sous-chemins exigent fill=none explicite pour éviter le remplissage composé."
                )
            if opacity_value is not None and opacity_value != 1.0:
                raise SvgPrimitiveAdapterError(
                    "Plusieurs sous-chemins exigent opacity absente ou égale à 1 après leur décomposition."
                )
        output: list[tuple[str, dict[str, Any]]] = []
        for path_shape, path_points in path_subpaths:
            path_attributes = dict(normalized)
            path_attributes["points"] = path_points
            path_attributes = _apply_element_transform(
                path_shape, path_attributes, element_transform
            )
            if viewport_transform is not None:
                path_attributes = _apply_viewbox_transform(
                    path_shape, path_attributes, viewport_transform
                )
            output.append((path_shape, path_attributes))
        return output, points_total
    if element_transform != (1.0, 1.0, 0.0, 0.0):
        normalized = _apply_element_transform(output_shape, normalized, element_transform)
    if viewport_transform is not None:
        normalized = _apply_viewbox_transform(output_shape, normalized, viewport_transform)
    return [(output_shape, normalized)], points_total


def _parse_svg(payload: bytes) -> dict[str, Any]:
    if payload.startswith(b"\xef\xbb\xbf"):
        raise SvgPrimitiveAdapterError("Le BOM UTF-8 SVG est refusé.")
    try:
        text = payload.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise SvgPrimitiveAdapterError("Le SVG doit être encodé en UTF-8 strict.") from exc
    _check_xml_encoding_and_markup(text)

    root: ET.Element | None = None
    depth = 0
    shape_count = 0
    group_count = 0
    element_stack: list[ET.Element] = []
    try:
        for event, item in ET.iterparse(
            io.BytesIO(payload), events=("start", "end", "start-ns", "comment", "pi")
        ):
            if event == "start-ns":
                _prefix, namespace = item
                if namespace not in {"", _SVG_NAMESPACE}:
                    raise SvgPrimitiveAdapterError("Un namespace XML étranger est refusé.")
            elif event == "pi":
                raise SvgPrimitiveAdapterError("Les instructions de traitement XML sont refusées.")
            elif event == "comment":
                # Comments are non-semantic for this IR and are deliberately discarded.
                continue
            elif event == "start":
                depth += 1
                if depth > _MAX_XML_DEPTH:
                    raise SvgPrimitiveAdapterError("La profondeur XML dépasse 16.")
                if depth == 1:
                    root = item
                else:
                    parent_name, _parent_namespace = _local_name_and_namespace(element_stack[-1].tag)
                    element_name, _namespace = _local_name_and_namespace(item.tag)
                    if depth == 2 or parent_name == "g":
                        if element_name == "g":
                            group_count += 1
                            if group_count > _MAX_GROUPS:
                                raise SvgPrimitiveAdapterError("Le document dépasse 1000 groupes SVG.")
                        elif element_name in _SVG_SHAPE_ATTRIBUTES:
                            shape_count += 1
                            if shape_count > _MAX_SHAPES:
                                raise SvgPrimitiveAdapterError("Le document dépasse 1000 formes source.")
                        else:
                            raise SvgPrimitiveAdapterError(
                                "Les SVG imbriqués ne peuvent contenir que des groupes et primitives autorisés."
                            )
                    else:
                        raise SvgPrimitiveAdapterError("Les formes primitives ne peuvent pas avoir d'enfants.")
                element_stack.append(item)
            elif event == "end":
                depth -= 1
                if element_stack:
                    element_stack.pop()
    except SvgPrimitiveAdapterError:
        raise
    except (ET.ParseError, ValueError, RecursionError) as exc:
        raise SvgPrimitiveAdapterError("Le document SVG est XML invalide ou trop complexe.") from exc
    if root is None or depth != 0:
        raise SvgPrimitiveAdapterError("Le document SVG ne contient pas une racine XML complète.")

    root_name, root_namespace = _local_name_and_namespace(root.tag)
    if root_name != "svg" or root_namespace not in {None, _SVG_NAMESPACE}:
        raise SvgPrimitiveAdapterError("La racine doit être svg, sans namespace ou dans le namespace SVG.")
    root_attributes = set(root.attrib)
    if any(name.startswith("{") for name in root_attributes):
        raise SvgPrimitiveAdapterError("Les attributs XML namespacés sont refusés.")
    if not {"width", "height"}.issubset(root_attributes) or not root_attributes.issubset(
        {"width", "height", "viewBox", "preserveAspectRatio"}
    ):
        raise SvgPrimitiveAdapterError(
            "La racine accepte uniquement width, height, viewBox et preserveAspectRatio optionnels."
        )
    width = _parse_root_dimension(root.attrib["width"], "width")
    height = _parse_root_dimension(root.attrib["height"], "height")
    viewport_transform, path_tolerance = _view_box_transform(root.attrib, width, height)
    if not _xml_whitespace_only(root.text):
        raise SvgPrimitiveAdapterError("Le SVG ne peut contenir que des formes, sans texte.")

    elements: list[dict[str, Any]] = []
    points_total = 0
    path_budget = _SvgPathBudget()

    def append_primitive(
        element: ET.Element,
        inherited_attributes: Mapping[str, str],
        inherited_transform: tuple[float, float, float, float],
    ) -> None:
        nonlocal points_total
        shape, namespace = _local_name_and_namespace(element.tag)
        if namespace != root_namespace:
            raise SvgPrimitiveAdapterError("Les éléments doivent utiliser le namespace de la racine.")
        if shape not in _SVG_SHAPE_ATTRIBUTES:
            raise SvgPrimitiveAdapterError(f"L'élément SVG {shape} est hors du profil primitif.")
        if list(element):
            raise SvgPrimitiveAdapterError("Les éléments primitifs doivent être directement plats.")
        if not _xml_whitespace_only(element.text) or not _xml_whitespace_only(element.tail):
            raise SvgPrimitiveAdapterError("Les primitives ne peuvent contenir que des attributs, sans texte.")
        if any(name.startswith("{") for name in element.attrib):
            raise SvgPrimitiveAdapterError("Les attributs XML namespacés sont refusés.")
        local_transform = (
            _parse_svg_transform(element.attrib["transform"])
            if "transform" in element.attrib
            else (1.0, 1.0, 0.0, 0.0)
        )
        element_transform = _combine_element_transforms(inherited_transform, local_transform)
        raw_attributes = dict(inherited_attributes)
        style_value = element.attrib.get("style")
        raw_attributes.update(
            (name, value)
            for name, value in element.attrib.items()
            if name not in {"style", "transform"}
        )
        if style_value is not None:
            raw_attributes.update(_parse_inline_style(style_value, group=False))
        output_shapes, points_total = _shape_attributes(
            shape,
            raw_attributes,
            points_total,
            path_budget,
            path_tolerance,
            viewport_transform,
            element_transform,
        )
        if not output_shapes:
            raise SvgPrimitiveAdapterError("Une primitive doit produire au moins une géométrie.")
        if len(elements) + len(output_shapes) > _MAX_OUTPUT_SHAPES:
            raise SvgPrimitiveAdapterError("Le document dépasse 1000 primitives émises.")
        for output_shape, normalized_attributes in output_shapes:
            if not normalized_attributes:
                raise SvgPrimitiveAdapterError("Une primitive doit contenir au moins un attribut.")
            elements.append({"type": output_shape, "attributes": normalized_attributes})

    def append_group(
        element: ET.Element,
        inherited_attributes: Mapping[str, str],
        inherited_transform: tuple[float, float, float, float],
    ) -> None:
        shape, namespace = _local_name_and_namespace(element.tag)
        if shape != "g" or namespace != root_namespace:
            raise SvgPrimitiveAdapterError("Les groupes doivent utiliser le namespace de la racine.")
        if any(name.startswith("{") for name in element.attrib):
            raise SvgPrimitiveAdapterError("Les attributs XML namespacés sont refusés.")
        group_attribute_names = set(element.attrib)
        if not group_attribute_names.issubset(
            {"fill", "stroke", "stroke-width", "style", "transform"}
        ):
            raise SvgPrimitiveAdapterError(
                "Un groupe SVG accepte uniquement fill, stroke, stroke-width, style et transform."
            )
        if not _xml_whitespace_only(element.text) or not _xml_whitespace_only(element.tail):
            raise SvgPrimitiveAdapterError("Les groupes ne peuvent contenir que des primitives, sans texte.")
        group_children = list(element)
        if not group_children:
            raise SvgPrimitiveAdapterError("Un groupe SVG doit contenir au moins une primitive.")

        presentation_attributes = {
            name: value
            for name, value in element.attrib.items()
            if name not in {"style", "transform"}
        }
        for name, value in presentation_attributes.items():
            if name in {"fill", "stroke"}:
                _parse_paint(name, value)
            else:
                _parse_length(value, name, positive=True)

        resolved_attributes = dict(inherited_attributes)
        resolved_attributes.update(presentation_attributes)
        if "style" in element.attrib:
            resolved_attributes.update(_parse_inline_style(element.attrib["style"], group=True))
        local_transform = (
            _parse_svg_transform(element.attrib["transform"])
            if "transform" in element.attrib
            else (1.0, 1.0, 0.0, 0.0)
        )
        resolved_transform = _combine_element_transforms(
            inherited_transform, local_transform
        )
        for group_child in group_children:
            child_name, child_namespace = _local_name_and_namespace(group_child.tag)
            if child_namespace != root_namespace:
                raise SvgPrimitiveAdapterError("Les éléments doivent utiliser le namespace de la racine.")
            if child_name == "g":
                append_group(group_child, resolved_attributes, resolved_transform)
            else:
                append_primitive(group_child, resolved_attributes, resolved_transform)

    for child in list(root):
        shape, namespace = _local_name_and_namespace(child.tag)
        if namespace != root_namespace:
            raise SvgPrimitiveAdapterError("Les éléments doivent utiliser le namespace de la racine.")
        if shape == "g":
            append_group(child, {}, (1.0, 1.0, 0.0, 0.0))
        else:
            append_primitive(child, {}, (1.0, 1.0, 0.0, 0.0))

    return {"width": width, "height": height, "elements": elements}


def _canonical_json_chunks(value: Any) -> tuple[bytes, ...]:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    if len(encoded) > _MAX_OUTPUT_BYTES:
        raise SvgPrimitiveAdapterError("La sortie JSON dépasse la limite de 8 Mio.")
    return tuple(encoded[index : index + _JSON_CHUNK_BYTES] for index in range(0, len(encoded), _JSON_CHUNK_BYTES)) or (b"",)


def _svg_to_primitives_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, tuple[bytes, ...]]:
    """Analyze one strict SVG into a new native-primitive JSON artifact."""

    del context
    if not isinstance(parameters, Mapping) or parameters:
        raise SvgPrimitiveAdapterError("Cette opération SVG n'accepte aucun paramètre.")
    value = _parse_svg(_read_bounded(_one_reader(inputs)))
    return {"scene": _canonical_json_chunks(value)}
