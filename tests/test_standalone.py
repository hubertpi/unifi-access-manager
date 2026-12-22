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

    def test_pair_over_https(self):
        import json
        from unittest.mock import patch
        from auth import Stations
        from test_auth import Reader, Manager
        with tempfile.TemporaryDirectory() as tmp:
            with standalone(Path(tmp),('127.0.0.1',0)) as server:
                server.stations=Stations(Manager(dict(read_only=True,host='test'),Reader()),Path(tmp))
                threading.Thread(target=server.serve_forever,daemon=True).start()
                try:
                    ctx=ssl.create_default_context(cafile=str(Path(tmp)/'server.crt'))
                    ctx.check_hostname=False
                    host,port=server.server_address
                    cookies={}
                    def call(op,status=200,**params):
                        conn=http.client.HTTPSConnection(host,port,context=ctx,timeout=5)
                        headers={'Origin':f'https://{host}:{port}','Content-Type':'application/json',
                                 'X-Access-Manager':'1','Cookie':'; '.join(cookies.values())}
                        conn.request('POST','/api',json.dumps(dict(op=op,**params)),headers)
                        resp=conn.getresponse()
                        body=json.loads(resp.read())
                        self.assertEqual(resp.status,status,body)
                        cookie=resp.getheader('Set-Cookie')
                        if cookie:
                            self.assertIn('Secure; HttpOnly; SameSite=Strict',cookie)
                            cookies[cookie.split('=')[0]]=cookie.split(';')[0]
                        conn.close()
                        return body.get('data')
                    self.assertEqual(call('paired')['stage'],'request')
                    with patch('auth.secrets.randbelow',return_value=23),patch('builtins.print'):
                        result=call('issue')
                        self.assertEqual(set(result),{'ref','stage'})
                    call('setup',401)
                    self.assertEqual(call('verify',code='00023')['stage'],'reader')
                    call('pair',reader='desk')
                    call('setup',401)
                    self.assertEqual(call('alternatives'),[])
                    call('signin',409,replacement='offline')
                    scan=call('signin')
                    self.assertTrue(call('check',key=scan))
                    call('stop',key=scan)
                    call('setup',401)
                    self.assertTrue(call('check',key=call('signin')))
                    call('stop',key=scan)
                    self.assertEqual(call('setup')['station'],'desk')
                    call('logout')
                    call('setup',401)
                finally:
                    server.shutdown()
