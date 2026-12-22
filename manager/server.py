import base64
import tempfile
from http.cookies import SimpleCookie
from auth import Stations, digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import re
import threading
import hashlib
import ssl
import subprocess
from access import Manager, Problem
from printing import Printer, OPS, PACK

ROOT = Path(__file__).parent
VERSION = re.search(r'^version: "([0-9]+[.][0-9]+[.][0-9]+)"$', (ROOT/'config.yaml').read_text(), re.M)[1]
INDEX = (ROOT/'index.html').read_text().replace('__VERSION__',VERSION).encode()


ARTWORK = Path('/data/badge-background.png')
ARTWORK_SHA256 = '93f7e1367977c321a5d6fb6fad731b610098cdbcc217d3c4d7e41da5c3a9bd74'


def install_artwork(raw):
    # Only this exact blank PNG may be provisioned. No employee uploads.
    if hashlib.sha256(raw).hexdigest()!=ARTWORK_SHA256:
        return False
    try:
        with tempfile.NamedTemporaryFile(dir=ARTWORK.parent) as f:
            f.write(raw)
            f.flush()
            ARTWORK.hardlink_to(f.name)
    except FileExistsError:
        return False
    return True


def employee_page(ingress=False):
    if ARTWORK.is_file():
        source = b'data:image/png;base64,'+base64.b64encode(ARTWORK.read_bytes())
        page=INDEX.replace(b'__BADGE_BACKGROUND__', source)
        if ingress and not PACK.exists():
            page=page.replace(b'<h2>Temporary badges</h2>',b'<h2>Temporary badges</h2><a href="artwork">Install badge artwork</a>')
        return page
    note = (b'<a href="artwork">Install the badge background</a>' if ingress else
            b'Background not installed. Open the app in Home Assistant to set it up.')
    return INDEX.replace(b'__BADGE_BACKGROUND__',b'').replace(
        b'Badge preview</h2>',b'Badge preview</h2><p>'+note+b'</p>')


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
        if getattr(self,'outgoing',None):
            self.send_header('Set-Cookie',self.outgoing)
            self.outgoing=None
        self.end_headers()
        self.wfile.write(body)

    def artwork_setup(self):
        # This isolated bootstrap page cannot request employee data or change access.
        return (self.client_address[0]=='172.30.32.2' and self.headers.get('X-Remote-User-Id')
                and (not ARTWORK.exists() or not PACK.exists()))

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
        path=self.path.split('?')[0]
        if (self.artwork_setup() and (path in ('/artwork','/artwork.js') or
                (path=='/' and self.headers['X-Remote-User-Id'] not in self.server.manager.cfg.get('operators',[])))):
            file,mime=('artwork.html','text/html') if path!='/artwork.js' else ('artwork.js','text/javascript')
            data=(ROOT/file).read_bytes()
            if ARTWORK.exists():
                data=data.replace(b'<section id="employeeArt">',b'<section id="employeeArt" hidden>')
            if PACK.exists():
                data=data.replace(b'<section id="kitPanel">',b'<section id="kitPanel" hidden>')
            return self.reply(200,data,mime)
        if not self.authorized():
            return
        if path not in ('/','/app.js'):
            return self.reply(404,{})
        file,mime=('index.html','text/html') if path=='/' else ('app.js','text/javascript')
        self.reply(200,employee_page(ingress=True) if path=='/' else (ROOT/file).read_bytes(),mime)

    def dispatch(self, op, data):
        if op not in OPS and op not in ('setup','search','start','poll','cancel','commit','terminate'):
            raise Problem('Unknown action.')
        return self.server.manager.request(self.actor,op,data)

    def do_POST(self):
        if self.path=='/kit' and self.artwork_setup():
            size=self.headers.get('Content-Length','')
            offset=self.headers.get('X-Offset','')
            if (self.headers.get('X-Access-Manager')!='1' or self.headers.get_content_type()!='application/octet-stream'
                    or not re.fullmatch('[0-9]{1,8}',offset) or not re.fullmatch('[0-9]{1,6}',size)
                    or not 0<int(size)<=786432):
                return self.reply(400,{})
            ok=self.server.manager.printer.install_chunk(int(offset),self.rfile.read(int(size)))
            return self.reply(200 if ok else 400,{})
        if self.path=='/artwork' and self.artwork_setup():
            size = self.headers.get('Content-Length','')
            if (self.headers.get('X-Access-Manager')!='1' or self.headers.get_content_type()!='image/png'
                    or not size.isdigit() or len(size)>6 or not 0<int(size)<=200000):
                return self.reply(400,{})
            return self.reply(200 if install_artwork(self.rfile.read(int(size))) else 400,{})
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
            if op not in OPS and op not in ('setup','search','start','poll','cancel','commit','terminate','issue','verify','pair','paired','alternatives','signin','stop','check','logout','reader'):
                raise Problem('Unknown action.')
            result=self.dispatch(op,payload)
            status,out=200,dict(data=result)
        except Locked:
            status,out=401,dict(error='Sign in again.')
        except Problem as e:
            status,out=409,dict(error=str(e))
        except Exception as e:
            print('Request error',type(e).__name__)
            status,out=500,dict(error='Unexpected response. Verify UniFi before retrying.')
        if op in ('commit','start','terminate','cancel'):
            print(self.log_date_time_string(),self.actor,op,status)
        self.reply(status,out)


class Standalone(Handler):
    timeout = 10

    def artwork_setup(self):
        return False

    def identity(self):
        cookies = SimpleCookie(self.headers.get('Cookie',''))
        def key(name):
            return digest(cookies[name].value if name in cookies else '')
        return key('__Host-station'), key('__Host-login')

    def cookie(self, name, value, age):
        self.outgoing = f'__Host-{name}={value}; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age={age}'

    def do_GET(self):
        path = self.path.split('?')[0]
        if path=='/login.js':
            return self.reply(200,(ROOT/'login.js').read_bytes(),'text/javascript')
        if hasattr(self.server,'stations'):
            stations = self.server.stations
            device,session = self.identity()
            with stations.m.lock:
                stations.expire()
                if stations.users.get(session,{}).get('device')==device:
                    if path=='/app.js':
                        return self.reply(200,(ROOT/'app.js').read_bytes(),'text/javascript')
                    if path=='/':
                        return self.reply(200,employee_page(),'text/html')
        if path!='/':
            return self.reply(403,dict(error='Workstation locked.'))
        content = (ROOT/'standalone.html').read_text().replace('__VERSION__', VERSION)
        self.reply(200,content.encode(),'text/html')

    def authorized(self):
        if (not hasattr(self.server,'stations') or self.headers.get('Origin')!='https://'+self.headers.get('Host','')
                or self.headers.get('Sec-Fetch-Site','same-origin')!='same-origin'):
            self.reply(403,dict(error='Workstation locked.'))
            return False
        self.actor='locked'
        return True

    def dispatch(self, op, data):
        s = self.server.stations
        device,session = self.identity()
        with s.m.lock:
            s.expire()
            if op=='paired':
                return s.state(device)
            if op=='issue':
                value,ref=s.issue(device,self.client_address[0])
                self.cookie('station',value,300)
                return dict(stage='verify',ref=ref)
            if op=='verify':
                s.verify_code(device,data.get('code'))
                return s.state(device)
            if op=='pair':
                self.cookie('station',s.pair(device,data['reader']),31536000)
                return True
            if op=='alternatives':
                return s.alternatives(device)
            if op=='signin':
                return s.begin(device,data.get('replacement'))
            if op=='stop':
                if data.get('key') and s.pending.get(device)==data['key']:
                    s.cancel(device)
                # A check may have created a login just before Cancel arrived.
                for sid,user in list(s.users.items()):
                    if user['device']==device and user['scan']==data.get('key'):
                        s.revoke(sid)
                return True
            if op=='check':
                value = s.poll(device,data['key'])
                if value:
                    self.cookie('login',value,300)
                return bool(value)
            if op=='logout':
                s.revoke(session)
                self.cookie('login','',0)
                return True
            user = s.users.get(session)
            if not user or user['device']!=device:
                raise Locked()
            self.actor=user['actor']
            try:
                return s.request(device,session,op,data)
            except Exception:
                if session not in s.users:
                    raise Locked() from None
                raise


class Locked(Exception):
    pass


class SecureServer(ThreadingHTTPServer):
    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(10)
        return self.context.wrap_socket(sock, server_side=True, do_handshake_on_connect=False), addr


def standalone(folder, address=('0.0.0.0',8443)):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    key, cert = folder/'server.key', folder/'server.crt'
    if not (key.is_file() and cert.is_file()):
        subprocess.run(['openssl','req','-x509','-newkey','rsa:3072','-nodes',
                        '-keyout',str(key),'-out',str(cert),'-days','365',
                        '-subj','/CN=UniFi Access Manager',
                        '-addext','subjectAltName=DNS:homeassistant.local',
                        '-addext','extendedKeyUsage=serverAuth'],
                       check=True,stderr=subprocess.DEVNULL)
        key.chmod(0o600)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(cert,key)
    server = SecureServer(address,Standalone)
    server.context = ctx
    fingerprint = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest()
    print('Standalone HTTPS certificate SHA-256',fingerprint)
    return server


def serve():
    manager=Manager(json.loads(Path('/data/options.json').read_text()))
    manager.printer=Printer(manager,ARTWORK)
    server=ThreadingHTTPServer(('0.0.0.0',8099),Handler)
    server.manager=manager
    direct=standalone(Path('/data/standalone'))
    direct.stations=Stations(manager,Path('/data/standalone'))
    threading.Thread(target=manager.printer.check_previews,daemon=True).start()
    threading.Thread(target=manager.directory_worker,daemon=True).start()
    threading.Thread(target=direct.serve_forever, daemon=True).start()
    print('Standalone HTTPS ready on port 8443. Workstation locked.')
    def cleanup():
        while True:
            threading.Event().wait(5)
            with manager.lock:
                manager.expire()
                manager.printer.expire()
                direct.stations.expire()
    threading.Thread(target=cleanup,daemon=True).start()
    print('UniFi Access Manager', VERSION, 'ready on Ingress.')
    server.serve_forever()


if __name__=='__main__':
    serve()
