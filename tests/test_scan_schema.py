"""The scan payload contract (docs/scan.schema.json), checked against the bundled example (demo/shared/data.js) and
any current-version scan in the local cache. The checker is a small stdlib subset of JSON Schema, so CI needs no
extra dependency. No network, no keys, no weights."""
import json
import math
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "docs" / "scan.schema.json"
EXAMPLE = ROOT / "demo" / "shared" / "data.js"

_TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v),
    "boolean": lambda v: isinstance(v, bool),
    "null": lambda v: v is None,
}


def check(value, schema, path="$"):
    """Return a list of 'path: problem' strings; empty when `value` fits `schema`."""
    errors = []
    types = schema.get("type")
    if types is not None:
        types = [types] if isinstance(types, str) else types
        if not any(_TYPES[t](value) for t in types):
            return [f"{path}: expected {'/'.join(types)}, got {type(value).__name__}"]
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {value!r} not in {schema['enum']}")
    if isinstance(value, str) and "pattern" in schema and not re.search(schema["pattern"], value):
        errors.append(f"{path}: {value!r} does not match {schema['pattern']}")
    if _TYPES["number"](value):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: {value} < {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: {value} > {schema['maximum']}")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for k in schema.get("required", []):
            if k not in value:
                errors.append(f"{path}: missing {k!r}")
        for k, v in value.items():
            if k in props:
                errors += check(v, props[k], f"{path}.{k}")
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}: unexpected {k!r}")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{path}: fewer than {schema['minItems']} items")
        if "items" in schema:
            for i, v in enumerate(value):
                errors += check(v, schema["items"], f"{path}[{i}]")
    return errors


def load_example():
    text = EXAMPLE.read_text(encoding="utf-8")
    return json.loads(text[text.index("{"):text.rindex("}") + 1])


class CheckerTest(unittest.TestCase):
    def test_checker_catches_problems(self):
        schema = {"type": "object", "required": ["a"], "additionalProperties": False,
                  "properties": {"a": {"type": "integer", "minimum": 0}, "b": {"type": ["string", "null"], "pattern": "^x"}}}
        self.assertEqual(check({"a": 1, "b": None}, schema), [])
        self.assertEqual(check({"a": 1, "b": "xy"}, schema), [])
        self.assertTrue(check({}, schema))
        self.assertTrue(check({"a": -1}, schema))
        self.assertTrue(check({"a": True}, schema))
        self.assertTrue(check({"a": 1, "b": "y"}, schema))
        self.assertTrue(check({"a": 1, "c": 2}, schema))
        self.assertTrue(check({"a": float("nan")}, {"properties": {"a": {"type": "number"}}}))


class ScanSchemaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads(SCHEMA.read_text(encoding="utf-8"))

    def test_schema_is_well_formed(self):
        self.assertEqual(self.schema["type"], "object")
        site = self.schema["properties"]["sites"]["items"]
        for k in site["required"]:
            self.assertIn(k, site["properties"])
        self.assertNotIn("name", site["properties"])   # the server never sends a place name with a site

    def test_bundled_example_fits(self):
        data = load_example()
        self.assertEqual(check(data, self.schema), [])
        self.assertTrue(data["sites"])

    def test_example_counts_match_its_sites(self):
        data = load_example()
        by_kind, by_group = {}, {}
        for s in data["sites"]:
            by_kind[s["kind"]] = by_kind.get(s["kind"], 0) + 1
            by_group[s["group"]] = by_group.get(s["group"], 0) + 1
        self.assertEqual(data["counts"], by_kind)
        self.assertEqual(data["groups"], by_group)
        ids = [s["id"] for s in data["sites"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_cached_scans_of_the_current_version_fit(self):
        try:
            text = (ROOT / "api" / "server.py").read_text(encoding="utf-8")
            version = int(re.search(r"^DATA_V = (\d+)", text, re.M).group(1))
        except (OSError, AttributeError):
            self.skipTest("api/server.py has no DATA_V")
        checked = 0
        for f in sorted((ROOT / "api" / "cache").glob("*/demo.json")):
            data = json.loads(f.read_text(encoding="utf-8"))
            if data.get("v") != version:
                continue   # an older version is scanned again on request, never served as is
            with self.subTest(scan=f.parent.name):
                self.assertEqual(check(data, self.schema), [])
            checked += 1
        if not checked:
            self.skipTest("no current-version scan in api/cache/")


if __name__ == "__main__":
    unittest.main()
