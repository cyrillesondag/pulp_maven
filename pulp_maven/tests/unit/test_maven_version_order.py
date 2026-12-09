"""Maven version order, checked against cases from Maven's own ComparableVersionTest."""

from itertools import combinations, permutations

import pytest

from pulp_maven.app.versions import maven_version_key, sort_maven_versions

# Each list is in ascending order (ComparableVersionTest, maven-artifact 3.10.2).
VERSIONS_QUALIFIER = [
    "1-alpha2snapshot",
    "1-alpha2",
    "1-alpha-123",
    "1-beta-2",
    "1-beta123",
    "1-m2",
    "1-m11",
    "1-rc",
    "1-cr2",
    "1-rc123",
    "1-SNAPSHOT",
    "1",
    "1-sp",
    "1-sp2",
    "1-sp123",
    "1-abc",
    "1-def",
    "1-pom-1",
    "1-1-snapshot",
    "1-1",
    "1-2",
    "1-123",
]

VERSIONS_NUMBER = [
    "2.0",
    "2.0.a",
    "2-1",
    "2.0.2",
    "2.0.123",
    "2.1.0",
    "2.1-a",
    "2.1b",
    "2.1-c",
    "2.1-1",
    "2.1.0.1",
    "2.2",
    "2.123",
    "11.a2",
    "11.a11",
    "11.b2",
    "11.b11",
    "11.m2",
    "11.m11",
    "11",
    "11.a",
    "11b",
    "11c",
    "11m",
]


@pytest.mark.parametrize("versions", [VERSIONS_QUALIFIER, VERSIONS_NUMBER])
def test_maven_version_key_orders_lists(versions):
    for low, high in combinations(versions, 2):
        assert maven_version_key(low) < maven_version_key(high), f"{low} < {high}"
        assert maven_version_key(high) > maven_version_key(low), f"{high} > {low}"


@pytest.mark.parametrize(
    "low,high",
    [
        ("1", "2"),
        ("1.5", "2"),
        ("1", "2.5"),
        ("1.0", "1.1"),
        ("1.0.1", "1.1"),
        ("1.1", "1.2.0"),
        ("1.9", "1.10"),
        ("1.9.0", "1.10.0"),
        ("1.0-alpha-1", "1.0"),
        ("1.0-alpha-1", "1.0-beta-1"),
        ("1.0-beta-1", "1.0-SNAPSHOT"),
        ("1.0-SNAPSHOT", "1.0"),
        ("1.0-alpha-1-SNAPSHOT", "1.0-alpha-1"),
        ("2.0-RC1", "2.0"),
        ("1.0", "1.0-1"),
        ("1.0.0", "1.0-1"),
        ("2.0-1", "2.0.1"),
        ("2.0.1-klm", "2.0.1-lmn"),
        ("2.0.1", "2.0.1-xyz"),
        ("2.0.1-xyz", "2.0.1-123"),
        # MNG-5568
        ("6.1.0rc3", "6.1.0"),
        ("6.1.0rc3", "6.1H.5-beta"),
        ("6.1.0", "6.1H.5-beta"),
        # MNG-6572: numbers longer than int and long
        ("20190126.230843", "1234567890.12345"),
        ("1234567890.12345", "123456789012345.1H.5-beta"),
        ("123456789012345.1H.5-beta", "12345678901234567890.1H.5-beta"),
        # MNG-6964
        ("1-0.alpha", "1"),
        ("1-0.alpha", "1-0.beta"),
        # MNG-7644
        ("1.0.0.RC1", "1.0.0-RC2"),
        # MNG-7594
        ("1-0-1", "1-1"),
        ("1-0-0-1", "1-0-1"),
    ],
)
def test_maven_version_key_orders_pairs(low, high):
    assert maven_version_key(low) < maven_version_key(high)
    assert maven_version_key(high) > maven_version_key(low)


@pytest.mark.parametrize(
    "left,right",
    [
        ("1", "1.0.0"),
        ("1.0", "1.0-0"),
        ("1a", "1.0.0-a"),
        ("1.0x", "1-x"),
        ("1ga", "1"),
        ("1release", "1"),
        ("1final", "1"),
        ("1.0.Final", "1.0"),
        ("1cr", "1rc"),
        ("1a1", "1-alpha-1"),
        ("1b2", "1-beta-2"),
        ("1m3", "1-milestone-3"),
        ("1RELeaSE", "1"),
        ("1m3", "1MILESTONE3"),
        ("2-abc", "2.0.0.abc"),
        ("1-0-1", "1--1"),
        ("0000000000000000001", "1"),
        ("0000000000000000000", "0"),
        ("1-abcdefghijklmnopqrstuvwxyz", "1-ABCDEFGHIJKLMNOPQRSTUVWXYZ"),
    ],
)
def test_maven_version_key_equal(left, right):
    assert maven_version_key(left) == maven_version_key(right)


def test_maven_version_key_sorts_metadata_versions():
    versions = ["1.10.0", "2.0-RC1", "1.2.0", "2.0", "1.9.0", "2.0-SNAPSHOT"]
    assert sorted(versions, key=maven_version_key) == [
        "1.2.0",
        "1.9.0",
        "1.10.0",
        "2.0-RC1",
        "2.0-SNAPSHOT",
        "2.0",
    ]


def test_maven_version_key_empty_and_none():
    assert maven_version_key("") == maven_version_key(None)
    assert maven_version_key("") < maven_version_key("0.1")


def test_sort_maven_versions_orders_versions():
    versions = {"1.10.0", "2.0-RC1", "1.2.0", "2.0", "1.9.0", "2.0-SNAPSHOT"}
    assert sort_maven_versions(versions) == [
        "1.2.0",
        "1.9.0",
        "1.10.0",
        "2.0-RC1",
        "2.0-SNAPSHOT",
        "2.0",
    ]


def test_sort_maven_versions_does_not_depend_on_input_order():
    # 1.0, 1.0.0 and 1.0.Final are equal for Maven; the string breaks the tie.
    expected = ["0.9", "1.0", "1.0.0", "1.0.Final", "1.1"]
    for versions in permutations(expected):
        assert sort_maven_versions(versions) == expected
