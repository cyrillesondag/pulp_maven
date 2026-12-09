"""Version ordering, rebuild-suffix helpers and catalog query parsing (no Django models).

CI unit tests use ``pytest -p no:pulpcore``. Import this module, not ``catalog``:
``catalog`` pulls in Django models and fails collection with AppRegistryNotReady.
"""

import re
from functools import cmp_to_key
from itertools import zip_longest

# Trailing last-segment ".letters-..." is a rebuild/release qualifier (not hard-coded to "rhlw").
# 5.3.17.rhlw-00001 and 5.3.17.rhlw-00001-n0001 both strip to 5.3.17.
BUILD_SUFFIX_PATTERN = r"\.[a-zA-Z]+-[^.]+$"
BUILD_SUFFIX_RE = re.compile(BUILD_SUFFIX_PATTERN)

PACKAGE_INDEX_ORDERING_FIELDS = frozenset({"group_id", "artifact_id", "last_updated"})
DEFAULT_PACKAGE_INDEX_ORDERING = ("group_id", "artifact_id")


def strip_build_suffix(version):
    """Return ``version`` with a trailing rebuild suffix removed, else unchanged."""
    if not version:
        return version
    return BUILD_SUFFIX_RE.sub("", version)


def rebuild_release(version):
    """Return the rebuild qualifier without the leading dot, or an empty string."""
    if not version:
        return ""
    base = strip_build_suffix(version)
    if version == base:
        return ""
    if version.startswith(base + "."):
        return version[len(base) + 1 :]
    return ""


def version_sort_key(version):
    """Order Maven-like versions with numeric tokens compared as integers."""
    if not version:
        return ()
    key = []
    for token in re.split(r"([.-])", version):
        if token.isdigit():
            key.append((0, int(token)))
        else:
            key.append((1, token))
    return tuple(key)


# Maven version order, ported from org.apache.maven.artifact.versioning.ComparableVersion
# (maven-artifact 3.10.2), which implements
# https://maven.apache.org/pom.html#version-order-specification. Comparison is case
# insensitive. The spec lists "_" as a separator, but ComparableVersion treats it as a
# letter (1_0 > 1); this port follows ComparableVersion, as Maven itself does.
# A parsed version is a list whose items are ints (numbers),
# strs (qualifiers, already lowercased and de-aliased) or nested lists (the part after a
# "-" or a digit/letter transition).
_QUALIFIER_ORDER = ("alpha", "beta", "milestone", "rc", "snapshot", "", "sp")
_QUALIFIER_ALIASES = {"ga": "", "final": "", "release": "", "cr": "rc"}
_SHORT_QUALIFIERS = {"a": "alpha", "b": "beta", "m": "milestone"}
# Rank of "no qualifier" (a release): lower ranks are older, higher ranks newer.
_RELEASE_RANK = str(_QUALIFIER_ORDER.index(""))


def _qualifier(value, followed_by_digit):
    if followed_by_digit and len(value) == 1:
        # a1 = alpha-1, b1 = beta-1, m1 = milestone-1
        value = _SHORT_QUALIFIERS.get(value, value)
    return _QUALIFIER_ALIASES.get(value, value)


def _qualifier_rank(qualifier):
    """Return a string rank: known qualifiers in their order, then unknown ones in
    lexical order. Ranks compare as strings, as in ComparableVersion."""
    if qualifier in _QUALIFIER_ORDER:
        return str(_QUALIFIER_ORDER.index(qualifier))
    return f"{len(_QUALIFIER_ORDER)}-{qualifier}"


def _is_null(item):
    if isinstance(item, list):
        return not item
    if isinstance(item, str):
        return _qualifier_rank(item) == _RELEASE_RANK
    return item == 0


def _sign(left, right):
    return (left > right) - (left < right)


def _compare_items(left, right):
    """Compare two parsed items; ``right`` is None when the other version has no item here."""
    if isinstance(left, int):
        if right is None:
            return 0 if left == 0 else 1  # 1.0 == 1, 1.1 > 1
        if isinstance(right, int):
            return _sign(left, right)
        return 1  # 1.1 > 1-sp, 1.1 > 1-1
    if isinstance(left, str):
        if right is None:
            return _sign(_qualifier_rank(left), _RELEASE_RANK)  # 1-rc < 1 < 1-sp
        if isinstance(right, str):
            return _sign(_qualifier_rank(left), _qualifier_rank(right))
        return -1  # 1.any < 1.1, 1.any < 1-1
    if right is None:
        for item in left:
            result = _compare_items(item, None)
            if result:
                return result
        return 0
    if isinstance(right, int):
        return -1  # 1-1 < 1.0.x
    if isinstance(right, str):
        return 1  # 1-1 > 1-sp
    for left_item, right_item in zip_longest(left, right):
        if left_item is None:
            result = 0 if right_item is None else -_compare_items(right_item, left_item)
        else:
            result = _compare_items(left_item, right_item)
        if result:
            return result
    return 0


def _parse_item(is_digit, token):
    return int(token) if is_digit else _qualifier(token, False)


def _normalize(items):
    """Remove trailing null items (0, release qualifiers, empty lists)."""
    for index in range(len(items) - 1, -1, -1):
        if _is_null(items[index]):
            del items[index]
        elif not isinstance(items[index], list):
            break


def _parse_maven_version(version):
    version = version.lower()
    items = current = []
    stack = [current]

    def open_sublist():
        nonlocal current
        sublist = []
        current.append(sublist)
        current = sublist
        stack.append(sublist)

    is_digit = False
    start = 0
    for index, char in enumerate(version):
        if char in ".-":
            current.append(0 if index == start else _parse_item(is_digit, version[start:index]))
            start = index + 1
            if char == "-":
                open_sublist()
        elif char.isdecimal():
            if not is_digit and index > start:
                # 1.0.0.X1 < 1.0.0-X2: treat .X as -X for any string qualifier X
                if current:
                    open_sublist()
                current.append(_qualifier(version[start:index], True))
                start = index
                open_sublist()
            is_digit = True
        else:
            if is_digit and index > start:
                current.append(_parse_item(True, version[start:index]))
                start = index
                open_sublist()
            is_digit = False

    if len(version) > start:
        if not is_digit and current:
            open_sublist()
        current.append(_parse_item(is_digit, version[start:]))

    while stack:
        _normalize(stack.pop())
    return items


_MavenVersionKey = cmp_to_key(_compare_items)


def maven_version_key(version):
    """Sort key that orders versions as Maven does (``ComparableVersion``).

    Numbers compare as integers, qualifiers follow
    ``alpha < beta < milestone < rc < snapshot < (release) < sp < unknown``, and
    ``1.0.0`` equals ``1``. So ``1.9 < 1.10`` and ``2.0-rc1 < 2.0``.
    """
    return _MavenVersionKey(_parse_maven_version(version or ""))


def sort_maven_versions(versions):
    """Return ``versions`` in ascending Maven order.

    Maven sees some distinct strings as equal (``1.0`` and ``1.0.0``). The string itself
    breaks those ties, so the result does not depend on the input order (set iteration
    order changes between processes).
    """
    return sorted(versions, key=lambda version: (maven_version_key(version), version))


def parse_package_search(search):
    """Parse the catalog ``search`` query value.

    Returns ``None`` when the parameter should not filter. Otherwise:

    * ``("or", term)`` — no ``:``; ``group_id`` or ``artifact_id`` contains ``term``
    * ``("and", group_term, artifact_term)`` — split on ``:``. Empty terms mean that
      side is unconstrained. A third segment (Maven version) is ignored.

    ``:`` and whitespace-only values are a no-op. Parts are stripped.
    """
    if search is None:
        return None
    term = str(search).strip()
    if not term or term == ":":
        return None
    if ":" not in term:
        return ("or", term)
    parts = term.split(":", 2)
    group_term = parts[0].strip()
    artifact_term = parts[1].strip() if len(parts) > 1 else ""
    if not group_term and not artifact_term:
        return None
    return ("and", group_term, artifact_term)


def normalize_package_index_ordering(raw_values):
    """Turn ``ordering`` query values into ``order_by`` arguments.

    ``group_id`` without ``artifact_id`` implies the same-direction ``artifact_id``
    so package-name sort is ``ORDER BY group_id, artifact_id``. Unknown fields
    raise ``ValueError``.
    """
    fields = []
    for item in raw_values:
        if not item:
            continue
        for part in str(item).split(","):
            part = part.strip()
            if part:
                fields.append(part)

    if not fields:
        return list(DEFAULT_PACKAGE_INDEX_ORDERING)

    normalized = []
    seen = set()
    for field in fields:
        descending = field.startswith("-")
        name = field[1:] if descending else field
        if name not in PACKAGE_INDEX_ORDERING_FIELDS:
            raise ValueError(f"Unknown ordering field: '{name}'.")
        if name in seen:
            continue
        seen.add(name)
        normalized.append(f"-{name}" if descending else name)

    names = [term[1:] if term.startswith("-") else term for term in normalized]
    if "group_id" in names and "artifact_id" not in names:
        group_term = next(term for term in normalized if term.lstrip("-") == "group_id")
        artifact_term = "-artifact_id" if group_term.startswith("-") else "artifact_id"
        normalized.insert(normalized.index(group_term) + 1, artifact_term)

    have = {term.lstrip("-") for term in normalized}
    if "group_id" not in have:
        normalized.append("group_id")
    if "artifact_id" not in have:
        normalized.append("artifact_id")
    return normalized
