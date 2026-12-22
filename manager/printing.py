"""Single-card printing. No printer address, image or job parameters come from the browser."""
import base64
import hashlib
import io
import ipaddress
import re
import secrets
import subprocess
import tempfile
import threading
import time
import zipfile
from pathlib import Path
from access import ACTIVE, Problem, name, number, require

ROOT = Path(__file__).parent
PACK = Path('/data/badge-artwork.zip')
PACK_SHA = 'c7034acf5244212b75dda576b444f66aec163a97974f42e94d9b2e3b31c9c156'
JAVA = ['java','-Xmx192m','-Djava.awt.headless=true']
TEMP = ('contractor','visitor')
OPS = ('stock','stockInfo','proof','print','printStatus')


def load_pack(path, dest):
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest()==PACK_SHA,'Incorrect badge artwork.')
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        archive.extractall(dest)


def printer_ip(value):
    try:
        ip = ipaddress.IPv4Address(value)
    except ValueError:
        return None
    return str(ip) if any(ip in ipaddress.ip_network(net) for net in
                          ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')) else None


class Printer:
    def __init__(self,manager,artwork,pack=PACK):
        self.m = manager
        self.artwork = artwork
        self.ip = printer_ip(manager.cfg.get('printer_ip',''))
        self.install_lock = threading.Lock()
        self.upload = bytearray()
        self.folder = tempfile.TemporaryDirectory(prefix='zc100-')
        self.assets = Path(self.folder.name)
        self.package_error = 'Install the temporary badge artwork through Home Assistant.'
        if pack.is_file():
            try:
                load_pack(pack,self.assets)
                self.package_error = ''
            except Exception as exc:
                print('Artwork unavailable.',type(exc).__name__,flush=True)
                self.package_error = 'Check the temporary badge artwork and restart.'
        self.proofs = {}
        self.jobs = {}
        self.lock = threading.Lock()
        self.busy = False

    def install_chunk(self, offset, raw):
        # Only install the pinned package. The standalone port has no installer.
        with self.install_lock:
            if PACK.exists():
                return False
            if offset==0:
                self.upload.clear()
            if offset!=len(self.upload) or offset+len(raw)>105755:
                return False
            self.upload.extend(raw)
            if len(self.upload)<105755:
                return True
            try:
                if hashlib.sha256(self.upload).hexdigest()!=PACK_SHA:
                    return False
                with tempfile.NamedTemporaryFile(dir=PACK.parent) as tmp:
                    tmp.write(self.upload)
                    tmp.flush()
                    load_pack(Path(tmp.name),self.assets)
                    PACK.hardlink_to(tmp.name)
                self.package_error=''
                print('Temporary artwork ready.',flush=True)
                return True
            except Exception as exc:
                print('Artwork installation failed.',type(exc).__name__,flush=True)
                return False
            finally:
                self.upload.clear()

    def issue(self):
        if self.m.cfg.get('read_only',True):
            return 'Read-only mode. Printing disabled.'
        return ('' if self.ip else 'Set the ZC100 LAN IP in Home Assistant and restart.')

    def label(self,kind,uid):
        if kind in TEMP:
            return kind.upper(),self.m.temporary(kind,uid)['last_name'].strip()
        require(kind=='employee','Invalid badge type.')
        user = self.m.get(uid)
        require(user.get('status')==ACTIVE and name(user).strip(),'Select an active employee.')
        # Temporary credentials have their own designs, never the employee design.
        require(not any(uid in members and role.strip().lower() in TEMP
                        for role,members in self.m.groups().values()),'Use temporary badges in Settings.')
        return name(user),number(user)

    def render(self,kind,labels):
        employee = kind=='employee'
        if employee:
            require(self.artwork.is_file(),'Install the employee badge background in HA.')
        else:
            require(not self.package_error,self.package_error)
        require(all(len(v)<=160 and v.isprintable() for v in labels),'Check badge text.')
        try:
            result = subprocess.run(JAVA+['-cp',str(ROOT),'Badge',kind,str(self.artwork if employee else self.assets)],
                                    input=('\n'.join(labels)+'\n').encode(),capture_output=True,timeout=12,check=True)
        except (OSError,subprocess.SubprocessError) as exc:
            # Log only the failure class. Java output can contain badge details.
            reason = type(exc).__name__
            if isinstance(exc,subprocess.CalledProcessError):
                err = exc.stderr or b''
                causes = re.findall(rb'(?:Caused by: |Exception in thread "main" )([a-zA-Z0-9_.$]+)',err)
                reason = 'exit '+str(exc.returncode)
                if b'fontconfig' in err.lower():
                    reason += ' fontconfig'
                elif causes:
                    reason += ' '+causes[-1].decode('ascii')
            print('Badge preview failed',kind,reason,flush=True)
            raise Problem('Preview unavailable. Check the add-on log for the renderer error.') from None
        require(result.stdout.startswith(b'\x89PNG'),'Invalid print preview.')
        return result.stdout

    def check_previews(self):
        if self.package_error:
            return
        for kind in TEMP:
            try:
                self.render(kind,(kind.upper(),'#001'))
            except Problem:
                print('Preview self-test failed',kind,flush=True)
            else:
                print('Preview self-test passed',kind,flush=True)

    def expire(self):
        with self.lock:
            for entries in (self.proofs,self.jobs):
                for key,entry in list(entries.items()):
                    if time.monotonic()>=entry['end']:
                        del entries[key]

    def request(self,actor,op,d):
        self.expire()
        if op=='proof':
            kind,uid = d.get('kind'),d.get('id')
            labels = self.label(kind,uid)
            png = self.render(kind,labels)
            key = secrets.token_urlsafe(24)
            with self.lock:
                self.proofs[actor] = dict(key=key,kind=kind,uid=uid,labels=labels,png=png,end=time.monotonic()+120)
            return dict(key=key,image='data:image/png;base64,'+base64.b64encode(png).decode(),issue=self.issue())
        if op=='printStatus':
            with self.lock:
                job = self.jobs.get(d.get('job'))
                require(job and job['actor']==actor,'Job expired. Check the printer before retrying.')
                return dict(done=job['done'],message=job['message'])
        require(op=='print' and d.get('confirm') is True,'Confirm one card.')
        require(not self.issue(),self.issue())
        proof = self.proofs.get(actor)
        require(proof and proof['key']==d.get('key'),'Preview expired. Preview again.')
        require(self.label(proof['kind'],proof['uid'])==proof['labels'],'Badge changed. Preview again.')
        with self.lock:
            require(not self.busy,'Printer busy. Wait for the current card.')
            require(self.proofs.get(actor) is proof and proof['end']>time.monotonic(),'Preview expired.')
            del self.proofs[actor]
            key = secrets.token_urlsafe(24)
            self.jobs[key] = dict(actor=actor,done=False,message='Sending one card…',end=time.monotonic()+300)
            self.busy = True
        threading.Thread(target=self.send,args=(key,proof['png']),daemon=True).start()
        return dict(job=key)

    def send(self,key,png):
        message='Print status unknown. Check the printer before retrying.'
        try:
            proc = subprocess.run(JAVA+['-cp',str(ROOT)+':'+str(ROOT/'lib'/'*'),'Zebra',self.ip],
                                  input=png,capture_output=True,timeout=105)
            lines=proc.stdout.decode(errors='replace').splitlines()
            if 'PRINTED' in lines:
                message='Badge printed.'
            elif 'WRONG_MODEL' in lines:
                message='The device is not a ZC100. No card sent.'
            elif 'SENDING' not in lines:
                message='Cannot start printing. Check the printer IP, ribbon and connection.'
            elif any(line.startswith('STOPPED ') for line in lines):
                message='Print stopped. Check the printer before retrying.'
        except (OSError,subprocess.SubprocessError):
            pass
        finally:
            with self.lock:
                self.busy=False
                if key in self.jobs:
                    self.jobs[key].update(done=True,message=message)
