"""Build-time only. Integrate the verified Link-OS PC Card runtime."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

URL = 'https://www.zebra.com/content/dam/support-dam/en/developer-tools/unrestricted/0001/zebra-linkos-mpsdk-pccard-v3-01-263.zip'
DIGEST = 'bb75e0fff135c560bc23a2cf667361bf6a65a129034530f68f33edcb84cb818e'
ROOT = 'Link-OS_SDK/PCCard/v3.01.263/'

def integrate(data, dest):
    if sha256(data).hexdigest() != DIGEST:
        raise ValueError('Unexpected Zebra SDK archive')
    dest.mkdir(exist_ok=True)
    with ZipFile(BytesIO(data)) as archive:
        for item in archive.namelist():
            if (item.startswith(ROOT+'lib/') and item.endswith('.jar')) or item == ROOT+'documentation/Zebra_Development_Tool_License_Agreement.pdf':
                (dest / Path(item).name).write_bytes(archive.read(item))

if __name__ == '__main__':
    with urlopen(URL, timeout=120) as response:
        integrate(response.read(45312602), Path('lib'))
