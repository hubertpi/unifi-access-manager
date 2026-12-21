from pathlib import Path
import sys
import tempfile
import http.client
import ssl
import threading
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'manager'))
from server import standalone, VERSION


class Direct(unittest.TestCase):
    def test_locked(self):
        with tempfile.TemporaryDirectory() as tmp:
            with standalone(Path(tmp),('127.0.0.1',0)) as server:
                threading.Thread(target=server.serve_forever,daemon=True).start()
                try:
                    ctx=ssl.create_default_context(cafile=str(Path(tmp)/'server.crt'))
                    ctx.check_hostname=False
                    for verb,path,status in [('GET','/',200),('GET','/app.js',403),('POST','/api',403),('GET','/api',403)]:
                        conn=http.client.HTTPSConnection(*server.server_address,context=ctx,timeout=5)
                        conn.request(verb,path,headers={'X-Remote-User-Id':'test'})
                        resp=conn.getresponse()
                        self.assertEqual(resp.status,status)
                        body=resp.read().decode()
                        self.assertNotIn('api_token',body)
                        if status==200:
                            self.assertIn(VERSION,body)
                            self.assertIn('Workstation locked',body)
                        conn.close()
                finally:
                    server.shutdown()
