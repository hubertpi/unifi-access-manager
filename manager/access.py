"""UniFi Access v1. Credentials never leave the server."""
import hashlib
import hmac
import http.client
import json
import re
import secrets
import ssl
import threading
import time
from urllib.parse import quote

NFC = 'credentials/nfc_cards/'
ACTIVE, INACTIVE = 'ACTIVE', 'DEACTIVATED'


def ukg_number(uid):
    """Only four-byte UIDs are verified for this clock format."""
    if not isinstance(uid, str):
        return None
    raw = re.sub(r'[: -]', '', uid.strip())
    if re.fullmatch('[0-9a-fA-F]{8}', raw):
        return str(int.from_bytes(bytes.fromhex(raw), 'little'))
    return None


class Problem(Exception):
    pass


def require(ok, message):
    if not ok:
        raise Problem(message)


def segment(value):
    require(isinstance(value, str) and value and value not in ('.', '..'), 'Invalid identifier.')
    return quote(value, safe='')


class Controller:
    def __init__(self, config):
        self.config = config

    def call(self, path, method='GET', body=None, *, envelope=False):
        cfg = self.config
        scan = (method=='POST' and path==NFC+'sessions' and body==dict(device_id=(body or {}).get('device_id'),reset_ua_card=False)) or (method=='DELETE' and path.startswith(NFC+'sessions/'))
        require(method == 'GET' or scan or cfg.get('read_only', True) is False, 'Read-only mode.')
        pin = cfg.get('certificate_sha256', '').replace(':', '').strip().lower()
        ctx = ssl.create_default_context()
        if pin:
            require(re.fullmatch('[0-9a-f]{64}', pin), 'Invalid certificate fingerprint.')
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        conn = http.client.HTTPSConnection(cfg['host'], cfg['port'], context=ctx, timeout=9)
        try:
            conn.connect()
            if pin:
                actual = hashlib.sha256(conn.sock.getpeercert(True)).hexdigest()
                require(hmac.compare_digest(actual, pin), 'CloudKey certificate fingerprint mismatch.')
            token = cfg.get('api_token', '').strip()
            require(token, 'Set the UniFi API token in the app configuration.')
            headers = {'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'}
            conn.request(method, '/api/v1/developer/' + path,
                         None if body is None else json.dumps(body), headers)
            response = conn.getresponse()
            result = json.loads(response.read(8_000_000))
            code = result.get('code')
            if method == 'GET' and path.startswith(NFC+'sessions/') and code == 'CODE_CREDS_NFC_READ_POLL_TOKEN_EMPTY':
                return {}
            if not 200 <= response.status < 300 or code != 'SUCCESS':
                label = code if re.fullmatch(r'CODE_[A-Z_0-9]{1,90}', str(code)) else 'Request rejected'
                raise Problem(f'UniFi HTTP {response.status} · {label}')
            return result if envelope else result.get('data')
        except ssl.SSLCertVerificationError:
            raise Problem('Verify the CloudKey certificate and configure its SHA-256 fingerprint.') from None
        except (OSError, ValueError, http.client.HTTPException, AttributeError):
            raise Problem('No valid response from UniFi. Check the controller before retrying.') from None
        finally:
            conn.close()


def cards(u):
    require('nfc_cards' in u, 'UniFi did not return badge data.')
    result = {}
    for c in u.get('nfc_cards') or []:
        key = str(c.get('id') or c.get('display_id') or '')
        require(key and c.get('token') and key not in result, 'Ambiguous badge data. Check UniFi.')
        result[key] = c['token']
    return result


def name(u):
    return u.get('full_name') or ' '.join([u.get('first_name') or '', u.get('last_name') or '']).strip()


def number(u):
    return str(u.get('employee_number') or '').strip()


def snapshot(u):
    # Opaque revision for stale selections. Only display IDs are returned to the UI.
    state = [u['id'], name(u), number(u), u['status'], sorted(cards(u).items())]
    return hashlib.sha256(json.dumps(state).encode()).hexdigest()


def public_user(u, numbers=None):
    badges = cards(u)
    return dict(id=u['id'], name=name(u), num=number(u), badges=list(badges), rev=snapshot(u),
                ukg={k:(numbers or {}).get(token) for k,token in badges.items()})


class Manager:
    def __init__(self, config, client=None):
        self.cfg = config
        self.api = (client or Controller(config)).call
        self.sessions = {}
        self.lock = threading.RLock()
        self.people = None
        self.ukg = {}
        self.directory_version = 0
        self.refresh_needed = threading.Event()
        self.group_until = 0

    def readers(self):
        rows = self.api('devices?refresh=true')
        choices = {}
        for batch in rows:
            for d in (batch if isinstance(batch, list) else [batch]):
                if d['type'].upper() not in ('UA-G3', 'UA-G3-PRO', 'UA-ULTRA'):
                    continue
                if d.get('is_adopted') is False:
                    continue
                allowed = self.cfg.get('reader_ids')
                if allowed and d['id'] not in allowed:
                    continue
                choices[d['id']] = dict(id=d['id'], name=d.get('alias') or d['name'],
                    model=d['type'], online=d.get('is_online', d.get('is_connected')))
        return list(choices.values())

    def groups(self, fresh=False):
        if fresh or self.group_until <= time.monotonic():
            result = {}
            for g in self.api('user_groups'):
                gid = g['id']
                members = self.api('user_groups/'+segment(gid)+'/users')
                result[gid] = (g['name'], {m['id'] for m in members or []})
            self.group_cache = result
            self.group_until = time.monotonic()+45
        return self.group_cache

    def roles(self):
        rows = [dict(id=k, name=n, count=len(m)) for k,(n,m) in self.groups().items()
                if n.strip().casefold() not in ('contractor','visitor','access manager')]
        return sorted(rows, key=lambda x:(x['name'].casefold()=='corporate (off site)',
                                           -x['count'], x['name'].casefold()))

    def fetch_directory(self):
        rows = {}
        for page in range(1, 501):
            result = self.api(f'users?page_num={page}&page_size=50', envelope=True)
            batch = result['data']
            require(isinstance(batch,list), 'Incomplete UniFi employee list.')
            info = result.get('pagination') or {}
            before = len(rows)
            for u in batch:
                rows[u['id']] = u
            total = info.get('total')
            if total is not None and len(rows) >= int(total):
                break
            if total is None and len(batch) < 50:
                break
            require(len(rows)>before, 'Incomplete UniFi employee list.')
        else:
            raise Problem('Too many pages of employees.')
        return rows

    def refresh_directory(self):
        # Do network I/O outside the request lock. A concurrent write wins.
        with self.lock:
            version = self.directory_version
        rows = self.fetch_directory()
        tokens = {c['token']:c.get('nfc_id') for u in rows.values()
                  for c in u.get('nfc_cards') or [] if c.get('token')}
        with self.lock:
            if version != self.directory_version:
                return False
            initial = self.people is None
            self.people = rows
            self.ukg = {t:n for t,n in self.ukg.items() if t in tokens}
            for token,uid in tokens.items():
                if uid:
                    self.ukg[token] = ukg_number(uid)
        if initial:
            print('Employee directory ready. Background refresh every 5 minutes.',flush=True)
        return True

    def fill_numbers(self, deadline):
        # Some controller versions only return nfc_id on an individual card.
        with self.lock:
            version = self.directory_version
            missing = {c['token'] for u in self.directory() for c in u.get('nfc_cards') or []
                       if c.get('token') and c['token'] not in self.ukg}
        for token in missing:
            if time.monotonic() >= deadline or self.refresh_needed.is_set():
                break
            try:
                detail = self.api(NFC+'tokens/'+segment(token)) or {}
            except Problem:
                continue
            with self.lock:
                if self.directory_version != version:
                    break
                if detail.get('token',token)==token and detail.get('nfc_id'):
                    self.ukg[token] = ukg_number(detail['nfc_id'])

    def directory_worker(self):
        while True:
            self.refresh_needed.clear()
            started = time.monotonic()
            try:
                if not self.refresh_directory():
                    continue
                self.fill_numbers(started+295)
                delay = max(1, 300 - (time.monotonic() - started))
            except Exception as exc:
                print('Employee directory refresh failed. Retrying in 30 seconds.',type(exc).__name__,flush=True)
                delay = 30
            self.refresh_needed.wait(delay)

    def directory(self, fresh=False):
        # Signup still checks for duplicates against UniFi before writing.
        if fresh:
            return self.fetch_directory().values()
        require(self.people is not None,'Employee directory is loading. Try again shortly.')
        return self.people.values()

    def sync_employee(self, uid, scan=None):
        # Called under the request lock, including after partial writes.
        self.group_until = 0
        self.directory_version += 1
        if self.people is None or not uid:
            self.refresh_needed.set()
            return
        try:
            person = self.get(uid)
            self.people[uid] = person
            for card in person.get('nfc_cards') or []:
                if card.get('nfc_id'):
                    self.ukg[card['token']] = ukg_number(card['nfc_id'])
                elif scan and scan.get('ukg') and scan['token']==card.get('token'):
                    self.ukg[scan['token']] = scan['ukg']
        except Exception:
            # Never leave a stale badge or active status visible after a write.
            self.people.pop(uid,None)
            self.refresh_needed.set()
            print('Employee update unconfirmed. Refreshing directory.',flush=True)

    def get(self, uid):
        u = self.api('users/'+segment(uid))
        require(u and u['id']==uid, 'Employee not found.')
        return u

    def stock(self,kind):
        require(kind in ('contractor','visitor'),'Select Contractor or Visitor.')
        ids = [g['id'] for g in self.api('user_groups') if g['name'].strip().lower()==kind]
        require(len(ids)==1,'Check the corresponding UniFi role.')
        rows = self.api('user_groups/'+segment(ids[0])+'/users') or []
        result = []
        for row in rows:
            code = (row.get('last_name') or '').strip()
            if re.fullmatch(r'#[0-9]{1,6}',code):
                result.append(dict(id=row['id'],code=code))
        require(len({r['code'] for r in result})==len(result),'Duplicate temporary badge numbers. Check UniFi.')
        return sorted(result,key=lambda r:int(r['code'][1:]))

    def temporary(self,kind,uid):
        match = next((r for r in self.stock(kind) if r['id']==uid),None)
        require(match,'Temporary badge changed. Select it again.')
        u = self.get(uid)
        require(u['status'] in (ACTIVE,INACTIVE) and (u.get('last_name') or '').strip()==match['code'],
                'Temporary badge status or number changed. Select it again.')
        return u

    def test_temporary(self, token):
        detail=self.api(NFC+'tokens/'+segment(token)) or {}
        owner=detail.get('user_id') or (detail.get('user') or {}).get('id')
        if not owner:
            require(detail.get('token')==token and detail.get('status')!='assigned',
                    'Could not verify this card in UniFi.')
            return 'Unassigned card.'
        require(detail.get('status')=='assigned' and detail.get('token')==token,
                'Could not verify this assignment in UniFi.')
        for kind in ('contractor','visitor'):
            slot=next((row for row in self.stock(kind) if row['id']==owner),None)
            if slot:
                person=self.get(owner)
                require(token in cards(person).values() and person['status'] in (ACTIVE,INACTIVE)
                        and person.get('last_name','').strip()==slot['code'],
                        'Badge changed. Scan again.')
                state='Active' if person['status']==ACTIVE else 'Inactive'
                return f"{kind.title()} {slot['code']} · {state}"
        return 'This card is assigned outside the numbered Contractor and Visitor lists.'

    def check(self, d):
        u = self.get(d['id'])
        expected = INACTIVE if d['action']=='rehire' else ACTIVE
        require(u['status']==expected and snapshot(u)==d['rev'],
                'Employee changed. Search again before continuing.')
        return u

    def set_role(self, uid, gid, remove=False):
        path = 'user_groups/'+segment(gid)+'/users'+('/delete' if remove else '')
        self.api(path, 'POST', [uid])

    def status(self, uid, status):
        self.api('users/'+segment(uid), 'PUT', {'status':status})
        require(self.get(uid)['status']==status, 'Status change unconfirmed.')

    def assign(self, uid, token):
        self.api('users/'+segment(uid)+'/nfc_cards', 'PUT', {'token':token, 'force_add':False})
        require(token in cards(self.get(uid)).values(), 'Badge assignment unconfirmed.')

    def detach(self, uid, token):
        self.api('users/'+segment(uid)+'/nfc_cards/delete', 'PUT', {'token':token})
        require(token not in cards(self.get(uid)).values(), 'Unassignment unconfirmed.')

    def retire(self, uid, token):
        require(token in cards(self.get(uid)).values(), 'Badge changed.')
        self.detach(uid, token)
        path = NFC+'tokens/'+segment(token)
        item = self.api(path)
        require(item and item.get('token')==token and not item.get('user_id')
                and not (item.get('user') or {}).get('id') and item.get('status')!='assigned',
                'Badge ownership unclear. Inventory deletion stopped.')
        self.api(path, 'DELETE')

    def terminate(self, d):
        u = self.check(d)
        require(d.get('confirm') is True, 'Confirm termination.')
        self.status(u['id'], INACTIVE)
        try:
            for token in cards(u).values():
                self.retire(u['id'], token)
            require(not cards(self.get(u['id'])), 'Badges remain.')
        except Problem as e:
            raise Problem('Employee deactivated. Check badge cleanup in UniFi. '+str(e)) from None
        return 'Employee deactivated. All listed NFC badges removed.'

    def validate(self, d, fresh=False):
        action = d['action']
        require(action in ('new','replace','rehire','assignTemporary'), 'Unknown workflow.')
        if action in ('new','rehire'):
            if fresh:
                self.group_until = 0
            require(any(g['id']==d['role'] for g in self.roles()), 'Select an available role.')
        if action=='new':
            for k,limit in [('first',50),('last',50),('num',24)]:
                require(isinstance(d[k],str) and len(d[k])<=limit, 'Invalid employee details.')
                d[k] = d[k].strip()
            require(d['first'] and d['last'], 'First and last name required.')
            for u in self.directory(fresh):
                if d['num']:
                    require(number(u).casefold()!=d['num'].casefold(), 'Employee number already exists. Check rehire.')
                elif name(u).casefold()==(d['first']+' '+d['last']).casefold():
                    raise Problem('Name already exists. Search for the employee or enter a unique number.')
            return
        if action=='assignTemporary' or (action=='replace' and 'kind' in d):
            u=self.temporary(d.get('kind'),d['id'])
            require(snapshot(u)==d['rev'],'Temporary badge changed. Select it again.')
        else:
            u=self.check(d)
        if action=='replace':
            require(d['old'] in cards(u), 'Select the badge to replace.')
        elif action=='assignTemporary':
            require(not cards(u), 'This number already has a badge. Select it again.')
        else:
            require(not cards(u), 'Resolve remaining badges in UniFi before rehire.')
        return u

    def apply(self, d, token):
        action = d['action']
        u = self.validate(d, True)
        if action=='new':
            body = {'first_name':d['first'], 'last_name':d['last']}
            if d['num']:
                body['employee_number'] = d['num']
            created = self.api('users','POST',body)
            uid = created['id']
            d['id'] = uid
            try:
                self.assign(uid,token)
                self.set_role(uid,d['role'])
            except Problem as e:
                try:
                    self.status(uid,INACTIVE)
                    current = cards(self.get(uid))
                    require(set(current.values()) <= {token}, 'Unexpected credentials.')
                    if token in current.values():
                        self.detach(uid,token)
                    self.api('users/'+segment(uid),'DELETE')
                    d.pop('id',None)
                except Problem:
                    raise Problem('Setup incomplete. Check new employee and badge in UniFi immediately.') from None
                raise Problem('Employee rolled back. Check unassigned card inventory. '+str(e)) from None
            return 'Employee created with badge and role.'
        uid = u['id']
        if action=='assignTemporary':
            self.assign(uid,token)
            return 'Badge assigned to '+d['kind'].title()+' '+u['last_name'].strip()+'.'
        if action=='replace':
            old = cards(u)[d['old']]
            require(token not in cards(u).values(), 'Scan a different badge.')
            self.assign(uid,token)
            try:
                self.retire(uid,old)
            except Problem as e:
                raise Problem('New badge assigned. Check old badge immediately. '+str(e)) from None
            return 'Replacement assigned and previous badge deleted.'
        previous = {key for key,(_,members) in self.groups().items() if uid in members}
        wanted = {d['role']}
        try:
            for key in previous-wanted:
                self.set_role(uid,key,True)
            for key in wanted-previous:
                self.set_role(uid,key)
            self.assign(uid,token)
            current = {key for key,(_,members) in self.groups(True).items() if uid in members}
            require(current==wanted, 'Role verification failed.')
        except Problem as e:
            try:
                require(self.get(uid)['status']==INACTIVE, 'Status changed.')
                if token in cards(self.get(uid)).values():
                    self.detach(uid,token)
                actual = {k for k,(_,m) in self.groups(True).items() if uid in m}
                for key in (actual-previous)&wanted:
                    self.set_role(uid,key,True)
                for key in previous-actual:
                    self.set_role(uid,key)
            except Problem:
                raise Problem('Rehire interrupted. Verify status, badge and roles manually.') from None
            raise Problem('Rehire stopped while inactive. '+str(e)) from None
        self.status(uid,ACTIVE)
        return 'Employee reactivated with new badge and selected role.'

    def close(self, key):
        job = self.sessions.pop(key)
        if job.get('sid'):
            try:
                self.api(NFC+'sessions/'+segment(job['sid']), 'DELETE')
            except Problem:
                print('Enrollment session cleanup not confirmed.',flush=True)

    def expire(self):
        with self.lock:
            for k,j in list(self.sessions.items()):
                if time.monotonic()>=j['until']:
                    self.close(k)

    def request(self, actor, op, data):
        with self.lock:
            return self._request(actor,op,data)

    def _request(self, actor, op, d):
        if op=='stock':
            return self.stock(d['kind'])
        if op=='stockInfo':
            u=self.temporary(d['kind'],d['id'])
            return dict(public_user(u,self.ukg),active=u['status']==ACTIVE,
                        name=d['kind'].title()+' '+u['last_name'].strip(),num='',kind=d['kind'])
        if op in ('proof','print','printStatus'):
            return self.printer.request(actor,op,d)
        if op=='setup':
            return dict(readonly=self.cfg['read_only'],readers=self.readers(),roles=self.roles(),
                        site=self.cfg['host'])
        if op=='search':
            q = d['query'].strip().casefold()
            if not q:
                return []
            status = INACTIVE if d.get('rehire') else ACTIVE
            temporary = {uid for role,ids in getattr(self,'group_cache',{}).values()
                         if role.strip().lower() in ('visitor','contractor') for uid in ids}
            return [public_user(u,self.ukg) for u in self.directory()
                    if u['id'] not in temporary and u.get('status')==status and (q in name(u).casefold() or q in number(u).casefold())][:30]
        testing = (op=='start' and d.get('action')=='testTemporary') or (
            op in ('poll','cancel') and self.sessions.get(d.get('job'),{}).get('data',{}).get('action')=='testTemporary')
        require(testing or self.cfg.get('read_only',True) is False,'Read-only mode. Enable writes in app configuration.')
        self.expire()
        if op=='terminate':
            try:
                return self.terminate(dict(d,action='terminate'))
            finally:
                self.sync_employee(d.get('id'))
        if op=='start':
            if not testing:
                self.validate(d)
            reader=d['reader']
            require(any(r['id']==reader and r['online'] is True for r in self.readers()),
                    'Select an online workstation reader in Settings.')
            require(not any(j['reader']==reader for j in self.sessions.values()),'Reader is busy.')
            sid=self.api(NFC+'sessions','POST',dict(device_id=reader,reset_ua_card=False))['session_id']
            key=secrets.token_urlsafe(24)
            self.sessions[key]=dict(actor=actor,sid=sid,until=time.monotonic()+60,
                                    reader=reader,data=dict(d))
            return key
        key=d['job']
        j=self.sessions.get(key)
        require(j and j['actor']==actor,'Scan expired or canceled. Start again.')
        if op=='cancel':
            self.close(key)
            return True
        if op=='poll':
            if 'token' not in j:
                info=self.api(NFC+'sessions/'+segment(j['sid'])) or {}
                if not info.get('token'):
                    return None
                token = info['token']
                if testing:
                    try:
                        return dict(testResult=self.test_temporary(token))
                    finally:
                        self.close(key)
                try:
                    detail = self.api(NFC+'tokens/'+segment(token)) or {}
                except Problem:
                    detail = {}
                uid = detail.get('nfc_id') or info.get('nfc_id')
                display = detail.get('display_id') or info.get('card_id') or info.get('id')
                j.update(token=token, display=str(display or ''), ukg=ukg_number(uid),
                         until=time.monotonic()+90)
            return dict(display=j['display'], ukg=j['ukg'])
        require(op=='commit' and j.get('token'),'Scan a badge first.')
        details = j['data']
        if details['action']=='new':
            details.pop('id',None)
        try:
            message=self.apply(details,j['token'])
            return dict(message=message,id=details['id']) if d.get('receipt') else message
        finally:
            self.sync_employee(details.get('id'),j)
            self.close(key)
