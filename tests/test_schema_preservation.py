"""Guard the extracted SQL against accidental changes during module moves."""
import hashlib
import unittest

from pulse_schema.core_schema import SCHEMA_SQL as CORE_SQL
from pulse_schema.ultimate_schema import SCHEMA_SQL as ULTIMATE_SQL


class SchemaPreservationTests(unittest.TestCase):
    def test_existing_schema_statements_are_preserved(self):
        for sql, digest in (
            (CORE_SQL, "da96ea5bc9b28396686fdfed6d305eabd80a95f6d93cc48d937bc292692017df"),
            (ULTIMATE_SQL, "a3bc542e9536c751147ef625bbb71880c36d03b5ac7b42d2da4b97c2aca1b64c"),
        ):
            with self.subTest(digest=digest):
                self.assertEqual(hashlib.sha256(sql.encode("utf-8")).hexdigest(), digest)
