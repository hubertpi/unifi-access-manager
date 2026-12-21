from pathlib import Path
import sys
import unittest
import struct
ROOT = Path(__file__).resolve().parents[1]/'manager'
sys.path.insert(0,str(ROOT))
from server import INDEX, VERSION

class Packaging(unittest.TestCase):
    def test_version(self):
        self.assertIn('## '+VERSION,(ROOT/'CHANGELOG.md').read_text().splitlines())
        self.assertNotIn(b'__VERSION__',INDEX)
        self.assertEqual(INDEX.count(('v'+VERSION).encode()),2)
        self.assertIn('config.yaml',(ROOT/'Dockerfile').read_text())
    def test_store_graphics(self):
        for name,size in [('icon',(128,128)),('logo',(250,100))]:
            raw=(ROOT/(name+'.png')).read_bytes()
            self.assertEqual(raw[:8],b'\x89PNG\r\n\x1a\n')
            self.assertEqual(struct.unpack('>II',raw[16:24]),size)
