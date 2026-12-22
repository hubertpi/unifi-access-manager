from unittest.mock import patch
from pathlib import Path
import tempfile
import unittest
from test_manager import Fake, Manager, NFC, Problem, INACTIVE
from auth import Stations, digest, ROLE


class Reader(Fake):
    def __init__(self):
        super().__init__()
        self.groups['a']=ROLE
        self.members['a']={'1'}
        self.badge=dict(token='private-A',status='assigned',user_type='USER',user_id='1')

    def call(self,path,method='GET',body=None,**options):
        if path.startswith(NFC+'sessions/') and method=='GET':
            return dict(token='private-A')
        if path==NFC+'tokens/private-A':
            return self.badge
        return super().call(path,method,body,**options)


class Login(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.reader=Reader()
        self.m=Manager(dict(read_only=True,host='test'),self.reader)
        self.s=Stations(self.m,Path(self.tmp.name))
        self.d=self.pair('one')

    def issue(self, address):
        with patch('auth.secrets.randbelow',return_value=42), patch('builtins.print') as log:
            value,ref=self.s.issue('',address)
            self.assertIn('setup code 00042',log.call_args.args[0])
            self.assertIn(ref,log.call_args.args[0])
            return digest(value)

    def pair(self, address):
        device=self.issue(address)
        self.s.verify_code(device,'00042')
        return digest(self.s.pair(device,'desk'))

    def test_replace_missing_reader(self):
        new=dict(id='replacement',name='New desk',model='UA-G3',online=True)
        with patch.object(self.m,'readers',return_value=[new]):
            self.assertRaises(Problem,self.s.begin,self.d)
            self.assertRaises(Problem,self.s.alternatives,'unpaired')
            self.assertRaises(Problem,self.s.begin,'unpaired','replacement')
            self.assertRaises(Problem,self.s.begin,self.d,'offline')
            self.assertEqual(self.s.alternatives(self.d)[0]['id'],'replacement')
            self.s.begin(self.d,'replacement')
            self.s.cancel(self.d)
            self.assertEqual(self.s.devices[self.d],'desk')
            self.reader.members['a'].clear()
            self.assertRaises(Problem,self.s.poll,self.d,self.s.begin(self.d,'replacement'))
            self.assertEqual(self.s.devices[self.d],'desk')
            self.reader.members['a'].add('1')
            key=self.s.begin(self.d,'replacement')
            self.assertTrue(self.s.poll(self.d,key))
            self.assertEqual(Stations(self.m,Path(self.tmp.name)).devices,{self.d:'replacement'})

    def test_reserved_reader(self):
        new=dict(id='replacement',name='New desk',model='UA-G3',online=True)
        with patch.object(self.m,'readers',return_value=[new]):
            key=self.s.begin(self.d,'replacement')
            self.s.bind('other','replacement')
            self.assertRaises(Problem,self.s.poll,self.d,key)
            self.assertEqual(self.s.alternatives(self.d),[])
            self.assertRaises(Problem,self.s.begin,self.d,'replacement')
            self.assertEqual(self.s.devices[self.d],'desk')

    def test_bound_code(self):
        first=self.issue('first')
        with self.assertRaises(Problem):
            self.s.issue(first,'first')
        with self.assertRaises(Problem):
            self.s.verify_code('other','00042')
        with self.assertRaises(Problem):
            self.s.pair(first,'desk')
        self.assertEqual(self.s.state(first)['stage'],'verify')
        self.s.verify_code(first,'00042')
        with self.assertRaises(Problem):
            self.s.verify_code(first,'00042')
        self.assertEqual(self.s.state(first)['stage'],'reader')
        self.s.pair(first,'desk')
        with self.assertRaises(Problem):
            self.s.pair(first,'desk')

    def test_attempts_expiration(self):
        device=self.issue('two')
        for _ in range(5):
            with self.assertRaises(Problem):
                self.s.verify_code(device,'12345')
        self.assertEqual(self.s.state(device)['stage'],'request')
        device=self.issue('three')
        self.s.codes[device]['end']=0
        with self.assertRaises(Problem):
            self.s.verify_code(device,'00042')

    def login(self):
        return digest(self.s.poll(self.d,self.s.begin(self.d)))

    def test_pair(self):
        with self.assertRaises(Problem):
            self.s.pair(self.d,"desk")
        with self.assertRaises(Problem):
            self.s.request(self.d,'','setup',{})
        self.assertEqual(Stations(self.m,Path(self.tmp.name)).devices,{self.d:'desk'})
        session=self.login()
        self.pair('next')
        self.assertNotIn(session,self.s.users)
        with self.assertRaises(Problem):
            self.s.begin(self.d)

    def test_access(self):
        session=self.login()
        setup=self.s.request(self.d,session,'setup',{})
        self.assertEqual(setup['station'],'desk')
        self.assertNotIn('a',[r['id'] for r in setup['roles']])
        self.assertTrue(setup['readonly'])
        self.reader.members['a'].clear()
        with self.assertRaises(Problem):
            self.s.request(self.d,session,'search',{'query':'M'})
        self.assertFalse(self.s.users)

    def test_denied(self):
        for field,value in [('status','pending'),('user_type','VISITOR'),('user_id','2')]:
            old=self.reader.badge[field]
            self.reader.badge[field]=value
            with self.assertRaises(Problem):
                self.login()
            self.reader.badge[field]=old
        self.reader.groups['a']='Administrator'
        with self.assertRaises(Problem):
            self.login()
        self.reader.groups['a']=ROLE
        self.reader.people['1']['status']=INACTIVE
        with self.assertRaises(Problem):
            self.login()
        self.assertFalse(self.s.users)
        self.assertFalse(self.m.sessions)

    def test_busy_cancel_and_timeout(self):
        key=self.s.begin(self.d)
        with self.assertRaises(Problem):
            self.s.begin(self.d)
        self.s.cancel(self.d)
        with self.assertRaises(Problem):
            self.s.poll(self.d,key)
        session=self.login()
        self.s.users[session]['end']=0
        with self.assertRaises(Problem):
            self.s.request(self.d,session,'setup',{})

    def test_no_grant(self):
        self.m.cfg['read_only']=False
        session=self.login()
        with self.assertRaises(Problem):
            self.s.request(self.d,session,'start',dict(role='a',action='new'))
