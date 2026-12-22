"""Workstation pairing is independent of employee authentication."""
import hashlib
import json
import secrets
import time
from access import ACTIVE, NFC, Problem, cards, require, segment

ROLE = 'Access Manager'
DENIED = 'Access denied. Check badge, active status and Access Manager membership.'


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class Stations:
    # Call under the manager lock so reader reservation and sign-in are atomic.
    def __init__(self, manager, folder):
        self.m = manager
        self.file = folder / 'stations.json'
        self.devices = json.loads(self.file.read_text()) if self.file.exists() else {}
        self.codes = {}
        self.requests = {}
        self.users = {}
        self.pending = {}

    def reader(self, reader):
        require(any(r['id']==reader and r['online'] is True for r in self.m.readers()),
                'Select an online desk reader.')

    def issue(self, device, address):
        self.expire()
        require(device not in self.devices, 'Already paired.')
        now = time.monotonic()
        require(address not in self.requests and len(self.requests)<20 and len(self.codes)<40,
                'Please wait a minute before requesting another code.')
        self.requests[address] = now+60
        self.codes.pop(device,None)
        value = secrets.token_urlsafe(32)
        ref = secrets.token_hex(3).upper()
        code = f'{secrets.randbelow(100000):05d}'
        self.codes[digest(value)] = dict(ref=ref, expected=digest(code), end=now+300, tries=5)
        print(f'Workstation {ref} ({address}) setup code {code} · expires in 5 minutes', flush=True)
        return value,ref

    def state(self, device):
        self.expire()
        if device in self.devices:
            return dict(stage='login')
        entry = self.codes.get(device)
        if not entry:
            return dict(stage='request')
        if 'expected' in entry:
            return dict(stage='verify',ref=entry['ref'])
        return dict(stage='reader',readers=[dict(id=r['id'],name=r['name'],model=r['model'])
                    for r in self.m.readers() if r['online']])

    def verify_code(self, device, code):
        self.expire()
        entry = self.codes.get(device)
        require(entry and 'expected' in entry, 'Request a new setup code.')
        entry['tries'] -= 1
        if not isinstance(code,str) or not secrets.compare_digest(entry['expected'],digest(code)):
            if not entry['tries']:
                del self.codes[device]
                raise Problem('Too many attempts. Request a new setup code.')
            raise Problem('Incorrect setup code.')
        del entry['expected']

    def bind(self, device, reader):
        self.reader(reader)
        devices = {k:v for k,v in self.devices.items() if v != reader and k != device}
        devices[device] = reader
        tmp = self.file.with_suffix('.tmp')
        tmp.write_text(json.dumps(devices))
        tmp.chmod(0o600)
        tmp.replace(self.file)
        self.devices = devices
        self.expire()

    def pair(self, device, reader):
        self.expire()
        entry = self.codes.get(device)
        require(entry and 'expected' not in entry, 'Verify a setup code first.')
        value = secrets.token_urlsafe(32)
        self.bind(digest(value),reader)
        del self.codes[device]
        return value

    def revoke(self, session):
        if session in self.users:
            actor = self.users.pop(session)['actor']
            for key,j in list(self.m.sessions.items()):
                if j['actor']==actor:
                    self.m.close(key)

    def cancel(self, device):
        key = self.pending.pop(device,None)
        if key in self.m.sessions:
            self.m.close(key)

    def expire(self):
        now = time.monotonic()
        self.codes = {k:v for k,v in self.codes.items() if v['end']>now}
        self.requests = {k:v for k,v in self.requests.items() if v>now}
        for session,u in list(self.users.items()):
            if u['end'] <= time.monotonic() or u['device'] not in self.devices:
                self.revoke(session)
        for device,key in list(self.pending.items()):
            if device not in self.devices or key not in self.m.sessions:
                self.cancel(device)

    def alternatives(self, device):
        require(device in self.devices, 'Pair this browser first.')
        return [dict(id=r['id'],name=r['name'],model=r['model'])
                for r in self.m.readers() if r['online'] is True
                and r['id'] not in self.devices.values()]

    def begin(self, device, replacement=None):
        require(device in self.devices, 'Pair this browser first.')
        self.m.expire()
        self.expire()
        require(device not in self.pending, 'Sign-in already in progress.')
        reader = self.devices[device]
        if replacement is not None:
            require(any(r['id']==replacement for r in self.alternatives(device)),
                    'Choose an available replacement reader.')
            reader = replacement
        else:
            require(any(r['id']==reader and r['online'] is True for r in self.m.readers()),
                    'Your desk reader is offline or missing. Retry or choose Change desk reader.')
        require(all(j['reader']!=reader for j in self.m.sessions.values()), 'Reader busy. Try again shortly.')
        sid = self.m.api(NFC+'sessions','POST',dict(device_id=reader, reset_ua_card=False))['session_id']
        key = secrets.token_urlsafe(24)
        self.m.sessions[key] = dict(actor=None, reader=reader, original=self.devices[device], sid=sid, until=time.monotonic()+30)
        self.pending[device] = key
        return key

    def verify(self, token, expected=None):
        badge = self.m.api(NFC+'tokens/'+segment(token)) or {}
        uid = badge.get('user_id')
        require(uid and badge.get('status')=='assigned' and badge.get('user_type')=='USER'
                and badge.get('token')==token and (badge.get('user') or {}).get('id',uid)==uid
                and (expected is None or expected==uid), DENIED)
        user = self.m.get(uid)
        require(user.get('status')==ACTIVE and token in cards(user).values(), DENIED)
        ids = [g['id'] for g in self.m.api('user_groups') if g['name']==ROLE]
        require(len(ids)==1, DENIED)
        members = self.m.api('user_groups/'+segment(ids[0])+'/users') or []
        require(any(m['id']==uid for m in members), DENIED)
        return uid, ids[0]

    def poll(self, device, key):
        self.m.expire()
        require(device in self.devices and key and self.pending.get(device)==key
                and key in self.m.sessions, 'Scan expired. Try again.')
        job = self.m.sessions[key]
        try:
            info = self.m.api(NFC+'sessions/'+segment(job['sid'])) or {}
            require(time.monotonic()<job['until'], 'Scan expired.')
            if not info.get('token'):
                return None
            uid,_ = self.verify(info['token'])
            require(self.devices.get(device)==job['original'], 'Reader changed. Sign in again.')
            if job['reader'] != job['original']:
                require(job['reader'] not in self.devices.values(), 'Reader already paired.')
                self.bind(device,job['reader'])
        except Exception:
            self.cancel(device)
            raise
        self.cancel(device)
        for session,u in list(self.users.items()):
            if u['device']==device:
                self.revoke(session)
        value = secrets.token_urlsafe(32)
        self.users[digest(value)] = dict(scan=key, uid=uid, token=info['token'], device=device,
            actor='badge/'+uid+'/'+secrets.token_hex(8), end=time.monotonic()+300)
        return value

    def request(self, device, session, op, data):
        self.expire()
        u = self.users.get(session)
        require(u and u['device']==device, 'Sign in again.')
        try:
            _,gid = self.verify(u['token'],u['uid'])
        except Exception:
            self.revoke(session)
            raise
        if op=='reader':
            self.bind(device,data['reader'])
            return True
        if op=='start':
            data['reader'] = self.devices[device]
        if op in ('start','commit'):
            details = data
            if op=='commit':
                job = self.m.sessions.get(data['job'])
                require(job and job['actor']==u['actor'], 'Scan expired.')
                details = job['data']
            require(details.get('role')!=gid, 'Manage Access Manager membership in UniFi.')
        result = self.m.request(u['actor'],op,data)
        if op=='setup':
            result['station'] = self.devices[device]
            result['roles'] = [r for r in result['roles'] if r['id']!=gid]
        return result
