from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import re
import threading
from access import Manager, Problem

ROOT = Path(__file__).parent
VERSION = re.search(r'^version: "([0-9]+[.][0-9]+[.][0-9]+)"$', (ROOT/'config.yaml').read_text(), re.M)[1]
INDEX = (ROOT/'index.html').read_text().replace('__VERSION__',VERSION).encode()


class Handler(BaseHTTPRequestHandler):
    timeout = 20
    def log_message(self, *args):
        pass

    def reply(self, status, body, kind='application/json'):
        if isinstance(body,dict):
            body=json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Type',kind+'; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src data:; connect-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def authorized(self):
        if self.client_address[0]!='172.30.32.2':
            self.reply(403,dict(error='Use Home Assistant Ingress.'))
            return False
        self.actor=self.headers.get('X-Remote-User-Id','')
        if not self.actor or self.actor not in self.server.manager.cfg.get('operators',[]):
            self.reply(403,'Add your Home Assistant user ID to operators in the app configuration. Your ID is '.encode()+self.actor.encode(),'text/plain')
            return False
        return True

    def do_GET(self):
        if not self.authorized():
            return
        path=self.path.split('?')[0]
        if path not in ('/','/app.js'):
            return self.reply(404,{})
        file,mime=('index.html','text/html') if path=='/' else ('app.js','text/javascript')
        self.reply(200,INDEX if path=='/' else (ROOT/file).read_bytes(),mime)

    def do_POST(self):
        if not self.authorized():
            return
        if (self.path!='/api' or self.headers.get('X-Access-Manager')!='1'
                or self.headers.get_content_type()!='application/json'):
            return self.reply(403,{})
        op='invalid'
        try:
            size=int(self.headers['Content-Length'])
            if not 0<size<=8192:
                return self.reply(413,{})
            payload=json.loads(self.rfile.read(size))
            op=payload.pop('op')
            if op not in ('setup','search','start','poll','cancel','commit','terminate'):
                raise Problem('Unknown action.')
            result=self.server.manager.request(self.actor,op,payload)
            status,out=200,dict(data=result)
        except Problem as e:
            status,out=409,dict(error=str(e))
        except Exception as e:
            print('Request error',type(e).__name__)
            status,out=500,dict(error='Unexpected response. Verify UniFi before retrying.')
        if op in ('commit','start','terminate','cancel'):
            print(self.log_date_time_string(),self.actor,op,status)
        self.reply(status,out)


def serve():
    manager=Manager(json.loads(Path('/data/options.json').read_text()))
    server=ThreadingHTTPServer(('0.0.0.0',8099),Handler)
    server.manager=manager
    def cleanup():
        while True:
            threading.Event().wait(5)
            manager.expire()
    threading.Thread(target=cleanup,daemon=True).start()
    print('UniFi Access Manager', VERSION, 'ready on Ingress.')
    server.serve_forever()


if __name__=='__main__':
    serve()
