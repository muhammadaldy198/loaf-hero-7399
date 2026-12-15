# SPDX-License-Identifier: MIT
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
MAIN = os.path.join(HERE, 'main.py')


def render(out_dir):
    env = dict(os.environ, MAKEFUN_OUTPUT_DIR=out_dir)
    subprocess.run([sys.executable, MAIN], env=env, check=True, timeout=120)
    with open(os.path.join(out_dir, 'entry.png'), 'rb') as fh:
        return fh.read()


def decode_rgb(png):
    pos = 8
    idat = b''
    while pos < len(png):
        ln, = struct.unpack('>I', png[pos:pos + 4])
        typ = png[pos + 4:pos + 8]
        if typ == b'IDAT':
            idat += png[pos + 8:pos + 8 + ln]
        pos += 12 + ln
    return zlib.decompress(idat)


class EntryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            cls.png = render(a)
            cls.png2 = render(b)

    def test_signature_and_ihdr(self):
        self.assertEqual(self.png[:8], b'\x89PNG\r\n\x1a\n')
        self.assertEqual(self.png[12:16], b'IHDR')
        w, h, depth, ctype = struct.unpack('>IIBB', self.png[16:26])
        self.assertEqual((w, h, depth, ctype), (1024, 1024, 8, 2))

    def test_size_limit(self):
        self.assertLessEqual(len(self.png), 1024 * 1024)

    def test_deterministic(self):
        self.assertEqual(self.png, self.png2)

    def test_not_blank(self):
        raw = decode_rgb(self.png)
        stride = 1 + 3 * 1024
        self.assertEqual(len(raw), stride * 1024)
        # Sub-filtered rows: undo filter for a sample of rows and measure variance
        vals = []
        for y in range(0, 1024, 32):
            row = bytearray(raw[y * stride + 1:(y + 1) * stride])
            self.assertEqual(raw[y * stride], 1)
            for j in range(3, len(row)):
                row[j] = (row[j] + row[j - 3]) & 0xFF
            vals.extend(row[::7])
        mean = sum(vals) / len(vals)
        var = sum((v - mean) ** 2 for v in vals) / len(vals)
        self.assertGreater(var, 200.0)
        self.assertGreater(len(set(vals)), 100)


if __name__ == '__main__':
    unittest.main()
