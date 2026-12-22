"""Fail the image build if the actual renderer cannot load its native libraries."""
from pathlib import Path
from tempfile import TemporaryDirectory
import struct
import subprocess
import zlib


def chunk(tag, data):
    return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))


def check():
    font = subprocess.check_output(['fc-match', '-f', '%{file}', 'DejaVu Sans'], text=True)
    with TemporaryDirectory() as folder:
        assets = Path(folder)
        for name in ('Anton-Regular.ttf', 'number.ttf'):
            (assets / name).symlink_to(font)
        # A synthetic one-pixel PNG keeps all private artwork out of the image.
        pixel = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0))
                 + chunk(b'IDAT', zlib.compress(b'\0\xff\xff\xff')) + chunk(b'IEND', b''))
        for name in ('logo.png', 'accent.png'):
            (assets / name).write_bytes(pixel)
        for kind in ('contractor', 'visitor', 'employee'):
            art = assets / 'logo.png' if kind == 'employee' else assets
            png = subprocess.check_output(
                ['java', '-Xmx192m', '-Djava.awt.headless=true', '-cp', '.', 'Badge', kind, str(art)],
                input=b'Sample Name\n#001\n', timeout=30)
            if not png.startswith(b'\x89PNG\r\n\x1a\n') or png[16:24] != struct.pack('>II', 640, 1006):
                raise RuntimeError('Invalid preview for ' + kind)


if __name__ == '__main__':
    check()
