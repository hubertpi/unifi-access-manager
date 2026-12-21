import copy
import threading
import time
from unittest.mock import patch
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'manager'))
from access import ukg_number, Manager, Problem, public_user, ACTIVE, INACTIVE, NFC


class Fake:
    def __init__(self):
        self.people={}
        self.groups={'shop':'Shop','hr':'HR','visitor':'Visitor','c':'Corporate (Off Site)','x':'Contractor'}
        self.members={k:set() for k in self.groups}
        self.inventory=set()
        self.taps=0
        self.fail=None
        self.log=[]
        self.add('Morgan','Reed','1001')
        self.add('Jamie','Ellis','1003')
        self.people['1']['nfc_cards']=[{'id':'A','token':'private-A'}]
        self.inventory.add('private-A')
        self.people['2']['status']=INACTIVE
        self.members['shop'].update(['1','2'])

    def add(self,first,last,num=''):
        uid=str(len(self.people)+1)
        self.people[uid]=dict(id=uid,first_name=first,last_name=last,employee_number=num,
                              nfc_cards=[],status=ACTIVE)
        return self.people[uid]

    def call(self,path,method='GET',body=None,envelope=False):
        self.log.append((method,path))
        if (method,path)==self.fail:
            self.fail=None
            raise Problem('Simulated failure')
        parts=path.split('/')
        if path.startswith('devices?'):
            return [[dict(id='desk',name='Test desk',type='UA-G3',is_online=True),
                     dict(id='hub',type='UA-Hub-Door-Mini')]]
        if path=='user_groups':
            return [dict(id=k,name=v) for k,v in self.groups.items()]
        if parts[0]=='user_groups':
            group=self.members[parts[1]]
            if method=='GET':
                return [self.people[k] for k in group]
            if parts[-1]=='delete':
                group.remove(body[0])
            else:
                group.add(body[0])
            return
        if path.startswith('users?'):
            return dict(data=copy.deepcopy(list(self.people.values())),pagination={'total':len(self.people)})
        if path=='users' and method=='POST':
            return self.add(body['first_name'],body['last_name'],body.get('employee_number',''))
        if parts[0]=='users':
            u=self.people[parts[1]]
            if method=='GET':
                return u
            if method=='DELETE':
                assert u['status']==INACTIVE
                del self.people[u['id']]
            elif parts[-1]=='delete':
                u['nfc_cards']=[c for c in u['nfc_cards'] if c['token']!=body['token']]
            elif parts[-1]=='nfc_cards':
                assert body['force_add'] is False
                if any(c['token']==body['token'] for x in self.people.values() for c in x['nfc_cards']):
                    raise Problem('Assigned')
                u['nfc_cards'].append(dict(id=body['token'][-1],token=body['token']))
            else:
                u.update(body)
            return
        if path.startswith(NFC+'sessions'):
            if method=='POST':
                assert not body['reset_ua_card']
                self.taps+=1
                return {'session_id':'sid'+str(self.taps)}
            if method=='GET':
                token='private-'+str(self.taps)
                self.inventory.add(token)
                return dict(token=token,card_id=str(self.taps))
            return
        if path.startswith(NFC+'tokens/'):
            token=parts[-1]
            if method=='GET':
                return dict(token=token,status='pending',nfc_id='01:02:03:04')
            self.inventory.remove(token)
            return
        raise AssertionError((method,path))


class Flows(unittest.TestCase):
    def setUp(self):
        self.fake=Fake()
        self.m=Manager({'host':'test','read_only':False},self.fake)
        self.m.refresh_directory()
        self.new=dict(first='Jess',last='Test',num='',action='new',role='shop')
    def runop(self,op,**d):
        return self.m.request('one',op,d)
    def ref(self,uid='1'):
        u=public_user(self.fake.people[uid])
        return dict(id=uid,rev=u['rev'])
    def stage(self,d):
        job=self.runop('start',reader='desk',**d)
        self.assertEqual(self.runop('poll',job=job),dict(display=str(self.fake.taps),ukg='67305985'))
        return job
    def commit(self,d):
        return self.runop('commit',job=self.stage(d))
    def test_background_search(self):
        started, release = threading.Event(), threading.Event()
        original = self.m.fetch_directory
        def slow_fetch():
            rows = original()
            started.set()
            release.wait(3)
            return rows
        with patch.object(self.m,'fetch_directory',slow_fetch):
            worker = threading.Thread(target=self.m.refresh_directory)
            worker.start()
            try:
                self.assertTrue(started.wait(1))
                self.assertTrue(self.runop('search',query='Morgan'))
                self.runop('terminate',**self.ref(),confirm=True)
                self.assertFalse(release.is_set())
                self.assertTrue(worker.is_alive())
            finally:
                release.set()
                worker.join(4)
        self.assertFalse(self.runop('search',query='Morgan'))
        self.assertTrue(self.runop('search',query='Morgan',rehire=True))

    def test_preserve_directory(self):
        self.fake.fail=('GET','users?page_num=1&page_size=50')
        self.assertRaises(Problem,self.m.refresh_directory)
        self.fake.log.clear()
        with patch('access.time.monotonic',return_value=10**10):
            self.assertTrue(self.runop('search',query='Morgan'))
        self.assertEqual(self.fake.log,[])

    def test_worker_schedule(self):
        class Stop(Exception):
            pass
        self.fake.add('External','Change')
        with patch.object(self.m.refresh_needed,'wait',side_effect=Stop) as wait:
            self.assertRaises(Stop,self.m.directory_worker)
            self.assertAlmostEqual(wait.call_args.args[0],300,delta=1)
        self.assertTrue(self.runop('search',query='External'))

    def test_number_cache(self):
        self.assertIsNone(self.runop('search',query='Morgan')[0]['ukg']['A'])
        self.m.fill_numbers(time.monotonic()+30)
        self.fake.log.clear()
        row=self.runop('search',query='Morgan')[0]
        self.assertEqual(row['ukg']['A'],'67305985')
        self.assertNotIn('private',str(row))
        self.assertEqual(self.fake.log,[])
        self.m.refresh_directory()
        self.m.fill_numbers(time.monotonic()+30)
        self.assertFalse(any('tokens/' in url for _,url in self.fake.log))

    def test_immediate_edits(self):
        self.commit(self.new)
        self.assertEqual(self.runop('search',query='Jess')[0]['ukg'],{'1':'67305985'})
        self.fake.log.clear()
        self.commit(dict(self.ref(),action='replace',old='A'))
        self.assertEqual(self.runop('search',query='Morgan')[0]['ukg'],{'2':'67305985'})
        self.commit(dict(self.ref('2'),action='rehire',role='hr'))
        self.assertTrue(self.runop('search',query='Jamie'))
        self.assertFalse(self.runop('search',query='Jamie',rehire=True))
        self.assertFalse(any(url.startswith('users?') for _,url in self.fake.log))

    def test_clock_format(self):
        self.assertEqual(ukg_number('FFFFFFFF'),'4294967295')
        self.assertEqual(ukg_number('01-00-00-00'),'1')
        for bad in [None,'','123456','12345678901234','G0000000',12345678]:
            self.assertIsNone(ukg_number(bad))

    def test_scan_without_uid(self):
        self.fake.fail=('GET',NFC+'tokens/private-1')
        job=self.runop('start',reader='desk',**self.new)
        self.assertEqual(self.runop('poll',job=job),dict(display='1',ukg=None))

    def test_setup(self):
        info=self.runop('setup')
        self.assertEqual([r['id'] for r in info['roles']],['shop','hr','c'])
        self.assertEqual(len(info['readers']),1)
    def test_search(self):
        self.assertEqual(self.runop('search',query=''),[])
        self.assertEqual(len(self.runop('search',query='100')),1)
        self.assertEqual(self.runop('search',query='jam',rehire=True)[0]['id'],'2')
        self.assertNotIn('private',str(self.runop('search',query='Morgan')))
    def test_new(self):
        job=self.stage(self.new)
        self.assertEqual(len(self.fake.people),2)
        self.runop('commit',job=job)
        self.assertIn('3',self.fake.members['shop'])
        self.assertRaises(Problem,self.runop,'commit',job=job)
    def test_replace(self):
        self.commit(dict(self.ref(),action='replace',old='A'))
        self.assertEqual(self.fake.inventory,{'private-1'})
    def test_termination(self):
        self.runop('terminate',**self.ref(),confirm=True)
        self.assertFalse(self.fake.inventory)
        self.assertEqual(self.fake.people['1']['status'],INACTIVE)
    def test_rehire(self):
        self.commit(dict(self.ref('2'),action='rehire',role='hr'))
        self.assertEqual(self.fake.people['2']['status'],ACTIVE)
        self.assertNotIn('2',self.fake.members['shop'])
        self.assertIn('2',self.fake.members['hr'])
    def test_cancel_and_lock(self):
        job=self.stage(self.new)
        self.assertRaises(Problem,self.runop,'start',reader='desk',**self.new)
        self.assertRaises(Problem,self.m.request,'other','cancel',dict(job=job))
        self.runop('cancel',job=job)
        self.assertEqual(len(self.fake.people),2)
    def test_rollback(self):
        self.fake.fail=('POST','user_groups/shop/users')
        self.assertRaises(Problem,self.commit,self.new)
        self.assertEqual(len(self.fake.people),2)
    def test_failed_rehire(self):
        self.fake.fail=('PUT','users/2/nfc_cards')
        self.assertRaises(Problem,self.commit,dict(self.ref('2'),action='rehire',role='hr'))
        self.assertIn('2',self.fake.members['shop'])
        self.assertEqual(self.fake.people['2']['status'],INACTIVE)
    def test_failed_replacement(self):
        self.fake.fail=('PUT','users/1/nfc_cards')
        self.assertRaises(Problem,self.commit,dict(self.ref(),action='replace',old='A'))
        self.assertEqual(self.fake.people['1']['nfc_cards'][0]['id'],'A')
    def test_readonly(self):
        self.m.cfg['read_only']=True
        self.assertRaises(Problem,self.stage,self.new)
        self.assertRaises(Problem,self.runop,'terminate',**self.ref(),confirm=True)
    def test_stale(self):
        ref=self.ref()
        self.fake.people['1']['nfc_cards']=[]
        self.assertRaises(Problem,self.runop,'terminate',**ref,confirm=True)
    def test_exclusions(self):
        for bad in [dict(role='visitor'),dict(role='x'),dict(num='1003')]:
            self.assertRaises(Problem,self.stage,self.new|bad)
    def test_timeout(self):
        job=self.stage(self.new)
        self.m.sessions[job]['until']=0
        self.assertRaises(Problem,self.runop,'commit',job=job)
        self.assertEqual(len(self.fake.people),2)
    def test_cleanup_warning(self):
        self.fake.fail=('DELETE',NFC+'tokens/private-A')
        with self.assertRaisesRegex(Problem,'deactivated'):
            self.runop('terminate',**self.ref(),confirm=True)


if __name__=='__main__':
    unittest.main()
