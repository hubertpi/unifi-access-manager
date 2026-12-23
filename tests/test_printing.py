import subprocess
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from test_manager import Fake, Manager, INACTIVE, ACTIVE, Problem, NFC
from printing import Printer, printer_ip


class TemporaryCards(unittest.TestCase):
    def setUp(self):
        self.api = Fake()
        self.m = Manager(dict(host='test',read_only=False,printer_ip='192.168.1.50'),self.api)
        self.api.members['shop'].clear()
        self.api.members['x'].add('1')
        self.api.people['1'].update(last_name='#001',status=INACTIVE)
        self.m.refresh_directory()
        self.m.groups()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        path=Path(self.tmp.name)/'missing'
        self.p=self.m.printer=Printer(self.m,path,path)
        self.addCleanup(self.p.folder.cleanup)

    def api_call(self,op,**data):
        return self.m.request('test',op,data)

    def scan(self,kind='contractor'):
        info=self.api_call('stockInfo',kind=kind,id='1')
        self.assertNotIn('private',str(info))
        key=self.api_call('start',id='1',rev=info['rev'],kind=kind,old='A',action='replace',reader='desk')
        self.api_call('poll',job=key)
        return key

    def test_inactive_replacement(self):
        self.assertEqual(self.api_call('stock',kind='contractor'),[dict(id='1',code='#001')])
        self.assertEqual(self.api_call('search',query='#001',rehire=True),[])
        result=self.api_call('commit',job=self.scan(),receipt=True)
        self.assertEqual(result['id'],'1')
        self.assertEqual(self.api.people['1']['status'],INACTIVE)
        self.assertEqual(self.api.inventory,{'private-1'})
        self.assertEqual(self.p.label('contractor','1'),('CONTRACTOR','#001'))
        self.assertEqual(self.api.members['x'],{'1'})

    def test_active_visitor(self):
        self.api.members['x'].clear()
        self.api.members['visitor'].add('1')
        self.api.people['1']['status']=ACTIVE
        self.api_call('commit',job=self.scan('visitor'))
        self.assertEqual(self.api.people['1']['status'],ACTIVE)
        self.assertEqual(self.api.inventory,{'private-1'})

    def test_badge_scan_reports_live_status_read_only(self):
        self.m.cfg['read_only']=True
        for kind,group,state,label in [('contractor','x',INACTIVE,'Inactive'),('visitor','visitor',ACTIVE,'Active')]:
            self.api.members[group].add('1')
            self.api.people['1'].update(full_name=kind.title()+' #001',status=state)
            key=self.api_call('start',action='testBadge',reader='desk')
            original=self.m.api
            def api(path,*args,**kwargs):
                if path.startswith(NFC+'sessions/') and not args:
                    return dict(token='private-A')
                if path==NFC+'tokens/private-A':
                    return dict(token='private-A',user_id='1',status='assigned')
                return original(path,*args,**kwargs)
            with patch.object(self.m,'api',side_effect=api):
                self.assertEqual(self.api_call('poll',job=key)['testResult'],kind.title()+' #001 · '+label)
            self.assertNotIn(key,self.m.sessions)
            self.assertRaises(Problem,self.api_call,'commit',job=key)
            self.api.members[group].remove('1')

    def test_employee_badge_reports_owner_and_scanned_ukg(self):
        self.api.people['1'].update(full_name='Alex Morgan',status=ACTIVE)
        with patch.object(self.m,'api',wraps=self.m.api) as api:
            original=api._mock_wraps
            def read(path,*args,**kwargs):
                if path==NFC+'tokens/private-A':
                    return dict(token='private-A',user_id='1',status='assigned')
                return original(path,*args,**kwargs)
            api.side_effect=read
            result=self.m.test_badge('private-A','01:02:03:04')
            self.assertEqual(result,dict(testResult='Alex Morgan · Active',ukg='67305985'))
            self.assertIsNone(self.m.test_badge('private-A','01020304050607')['ukg'])

    def test_unassigned_badge_has_no_owner_status(self):
        with patch.object(self.m,'api',return_value=dict(token='unused',status='unassigned')):
            self.assertEqual(self.m.test_badge('unused','01000000'),dict(testResult='Unassigned card.',ukg='1'))

    def test_first_card_for_temporary_number(self):
        self.api.people['1']['nfc_cards']=[]
        for kind,group,status in [('contractor','x',INACTIVE),('visitor','visitor',ACTIVE)]:
            with self.subTest(kind=kind):
                self.api.people['1'].update(nfc_cards=[],status=status)
                self.api.members[group].add('1')
                info=self.api_call('stockInfo',kind=kind,id='1')
                fields=dict(action='assignTemporary',id='1',kind=kind,rev=info['rev'],reader='desk')
                key=self.api_call('start',**fields)
                self.api_call('poll',job=key)
                self.api_call('commit',job=key)
                updated=self.api_call('stockInfo',kind=kind,id='1')
                self.assertTrue(updated['badges'])
                self.assertEqual(updated['active'],status==ACTIVE)
                self.assertRaises(Problem,self.api_call,'start',**dict(fields,rev=updated['rev']))
                self.api.members[group].remove('1')

    def test_role_changed(self):
        key=self.scan()
        self.api.members['x'].clear()
        self.assertRaises(Problem,self.api_call,'commit',job=key)
        self.assertIn('private-A',self.api.inventory)

    def test_cancel(self):
        self.api_call('cancel',job=self.scan())
        self.assertEqual(self.api.people['1']['nfc_cards'][0]['id'],'A')

    def test_assignment_failed(self):
        key=self.scan()
        self.api.fail=('PUT','users/1/nfc_cards')
        self.assertRaises(Problem,self.api_call,'commit',job=key)
        self.assertIn('private-A',self.api.inventory)
        self.assertEqual(self.api.people['1']['nfc_cards'][0]['id'],'A')

    def test_readonly_and_unknown(self):
        self.m.cfg['read_only']=True
        self.assertRaises(Problem,self.scan)
        self.assertRaises(Problem,self.api_call,'stock',kind='shop')
        self.assertRaises(Problem,self.api_call,'print',key='x',confirm=True)
        self.assertFalse(self.p.jobs)
        self.assertIsNone(printer_ip(''))
        self.assertIsNone(printer_ip('127.0.0.1'))

    def test_preview_check(self):
        self.p.package_error=''
        failure=subprocess.CalledProcessError(1,'java',stderr=b'Fontconfig error private-A')
        with patch('printing.subprocess.run',side_effect=[failure,subprocess.CompletedProcess([],0,b'\x89PNG')]) as run, patch('builtins.print') as log:
            self.p.check_previews()
        self.assertEqual(run.call_count,2)
        self.assertIn('fontconfig',str(log.call_args_list))
        self.assertIn('passed',str(log.call_args_list))
        self.assertNotIn('private-A',str(log.call_args_list))
        self.assertFalse(self.p.jobs)

    def proof(self):
        self.p.package_error=''
        with patch.object(self.p,'render',return_value=b'image'):
            return self.api_call('proof',kind='contractor',id='1')['key']

    def test_print_authority(self):
        key=self.proof()
        self.assertRaises(Problem,self.m.request,'other','print',dict(key=key,confirm=True))
        self.assertRaises(Problem,self.api_call,'print',key=key)
        self.api.people['1']['last_name']='#002'
        self.assertRaises(Problem,self.api_call,'print',key=key,confirm=True)
        self.assertFalse(self.p.jobs)

    def test_one_card(self):
        key=self.proof()
        with patch('printing.threading.Thread') as thread:
            job=self.api_call('print',key=key,confirm=True)['job']
            thread.return_value.start.assert_called_once()
        self.assertRaises(Problem,self.m.request,'other','printStatus',dict(job=job))
        def messages():
            yield 'SENDING'
            yield 'ACCEPTED 1'
            yield 'ALARM 7038 Engine: Print entrance card jam'
            status=self.api_call('printStatus',job=job)
            self.assertFalse(status['done'])
            self.assertIn('7038 Engine: Print entrance card jam',status['message'])
            yield 'STATE printing / parsed'
            self.assertNotIn('7038',self.api_call('printStatus',job=job)['message'])
            yield 'PRINTED'
        with patch('printing.subprocess.Popen') as popen:
            popen.return_value.__enter__.return_value.stdout=messages()
            self.p.send(job,b'image')
        self.assertEqual(self.api_call('printStatus',job=job)['message'],'Badge printed.')
        self.assertRaises(Problem,self.api_call,'print',key=key,confirm=True)

    def test_failed_scan(self):
        info=self.api_call('stockInfo',kind='contractor',id='1')
        key=self.api_call('start',id='1',rev=info['rev'],kind='contractor',old='A',action='replace',reader='desk')
        self.api.fail=('GET',NFC+'sessions/sid1')
        self.assertRaises(Problem,self.api_call,'poll',job=key)
        self.assertRaises(Problem,self.api_call,'commit',job=key)
        self.assertEqual(self.api.inventory,{'private-A'})
