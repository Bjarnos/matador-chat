import unittest

from generator.typescript import OUTPUT, files, write_type


class TypeScript(unittest.TestCase):
    def test_files_are_up_to_date(self):
        for name, text in files().items():
            with self.subTest(name):
                self.assertEqual((OUTPUT / name).read_text(), text, "run python -m generator.typescript")

    def test_types(self):
        number = {"type": "string", "description": "A number."}
        null = {"type": "null"}
        for schema, expected in (
            ({}, "unknown"),
            ({"$ref": "#/components/schemas/User"}, "User"),
            ({"type": "string", "enum": ["a", "b"]}, '"a" | "b"'),
            ({"type": "array", "items": {"anyOf": [{"type": "integer"}, null]}}, "(number | null)[]"),
            ({"type": "object", "properties": {}}, "Record<string, unknown>"),
            ({"type": "object", "properties": {"id": number, "x": {}}, "required": ["id"]},
             "{\n  /** A number. */\n  id: string;\n  x?: unknown;\n}"),
        ):
            with self.subTest(expected):
                self.assertEqual(write_type(schema), expected)
        self.assertEqual(write_type(number, sending=True), "string | bigint")


if __name__ == "__main__":
    unittest.main()
