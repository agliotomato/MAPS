import base64
from copy import deepcopy
from datetime import datetime, timezone
import gzip
import hashlib
import unittest

from scripts.collect_remaining_vintages import archive_identity


class ArchiveIdentityTest(unittest.TestCase):
    def test_encoded_payload_and_fail_closed_identity(self):
        cutoff = datetime(2025, 11, 3, tzinfo=timezone.utc)
        for raw in (b'<html>release</html>', gzip.compress(b'<html>release</html>')):
            capture = dict(timestamp='20251030010000', original='https://example.org/release',
                           digest=base64.b32encode(hashlib.sha1(raw).digest()).decode())
            record = dict(status=200, final_url='https://web.archive.org/web/20251030010000id_/https://example.org/release',
                          headers={'Memento-Datetime': 'Thu, 30 Oct 2025 01:00:00 GMT'})
            self.assertEqual(archive_identity(record, capture, cutoff, raw), b'<html>release</html>')
            for field, value in [('status', 302), ('final_url', 'https://example.org/release')]:
                wrong = dict(record, **{field: value})
                with self.assertRaises(ValueError):
                    archive_identity(wrong, capture, cutoff, raw)
            wrong = deepcopy(record)
            wrong['headers']['Memento-Datetime'] = 'Fri, 31 Oct 2025 01:00:00 GMT'
            with self.assertRaises(ValueError):
                archive_identity(wrong, capture, cutoff, raw)
            with self.assertRaises(ValueError):
                archive_identity(record, capture, cutoff, raw + b'x')
            with self.assertRaises(ValueError):
                archive_identity(record, capture, datetime(2025, 10, 30, 1, tzinfo=timezone.utc), raw)


if __name__ == '__main__':
    unittest.main()
