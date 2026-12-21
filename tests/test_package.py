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

    def test_shared_background(self):
        import base64
        import hashlib
        import tempfile
        from unittest.mock import patch
        import server
        raw=b'test blank background'
        with tempfile.TemporaryDirectory() as folder, patch.object(server,'ARTWORK',Path(folder)/'badge.png'), patch.object(server,'ARTWORK_SHA256',hashlib.sha256(raw).hexdigest()):
            self.assertFalse(server.install_artwork(b'wrong background'))
            self.assertIn(b'Background not installed',server.employee_page())
            self.assertTrue(server.install_artwork(raw))
            self.assertFalse(server.install_artwork(raw))
            page=server.employee_page()
            self.assertIn(b'data:image/png;base64,'+base64.b64encode(raw),page)
            self.assertNotIn(b'__BADGE_BACKGROUND__',page)
            self.assertNotIn(b'layoutFile',page)
            self.assertLess(page.index(b'id="badgeBackground"'),page.index(b'id="person"'))
            self.assertIn(b'id="printed"',page)
            self.assertNotIn('uam.layout',(ROOT/'app.js').read_text())
            self.assertFalse(server.Standalone.artwork_setup(None))
