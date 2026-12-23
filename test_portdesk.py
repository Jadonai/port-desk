import unittest,tempfile,subprocess
from pathlib import Path
from portdesk import *
class FakeProcess:
 def __init__(self,pid=5454):self.pid=pid;self.returncode=None;self.terminated=0;self.killed=0
 def poll(self):return self.returncode
 def terminate(self):self.terminated+=1;self.returncode=0
 def wait(self,timeout):return self.returncode
 def kill(self):self.killed+=1;self.returncode=1
class Harness:
 def __init__(self,tmp):
  self.known={};self.procs=[];self.args=[];self.available=True;self.t=0;self.probe_calls=[];self.owner_calls=[];self.force=None
  self.p={"workstation":dict(host="workstation.example.test",user="developer",ssh_port=22,key=None,forwards={})}
  self.d=Desk(self.p,'ssh.exe',tmp,owner=self.owner,probe=self.probe,launch=self.launch,clock=lambda:self.t,sleep=self.sleep)
 def owner(self,p):self.owner_calls.append(p);return self.known.get(p,set())
 def probe(self,p):self.probe_calls.append(p);return self.available
 def sleep(self,v):self.t+=v
 def launch(self,a,log):
  self.args.append(a);proc=FakeProcess(5454+len(self.procs));self.procs.append(proc)
  local=int(a[a.index('-L')+1].split(':')[1]);self.known[local]={proc.pid} if self.force is None else self.force
  return proc
class Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.h=Harness(self.tmp.name);self.d=self.h.d;self.addCleanup(self.d.close)
 def add(self,p=4173,remote=4173):self.d.add('workstation',p,remote,'demo')
 def test_no_autoconnect(self):
  self.add();self.assertEqual(self.h.procs,[]);self.assertEqual(self.h.owner_calls,[]);self.assertEqual(self.h.probe_calls,[])
 def test_exact_forward_and_defaults(self):
  self.add(4173,8080);msg=self.d.start('workstation',4173);a=self.h.args[0]
  self.assertIn('127.0.0.1:4173:127.0.0.1:8080',a);self.assertIn('StrictHostKeyChecking=yes',a);self.assertIn('BatchMode=yes',a);self.assertIn('PasswordAuthentication=no',a);self.assertEqual(a[a.index('-F')+1],'none');self.assertEqual(a[-1],'developer@workstation.example.test');self.assertNotIn('-R',a);self.assertNotIn('-D',a);self.assertIn('upstream service not tested',msg)
 def test_existing_listener_not_stopped(self):
  self.add();self.h.known[4173]={99};self.assertIn('EXTERNAL LISTENER',self.d.status(4173));self.assertRaises(Refused,self.d.start,'workstation',4173);self.assertRaises(Refused,self.d.stop,'workstation',4173);self.d.remove('workstation',4173);self.assertEqual(self.h.known[4173],{99});self.assertEqual(self.h.procs,[])
 def test_bind_failure(self):
  self.add();self.h.available=False;self.assertRaises(Refused,self.d.start,'workstation',4173);self.assertEqual(self.h.procs,[])
 def test_owner_unavailable(self):
  self.add();self.h.known[4173]=None;self.assertRaises(Refused,self.d.start,'workstation',4173);self.assertEqual(self.h.procs,[])
 def test_race_external(self):
  self.add();self.h.force={300};self.assertRaises(Refused,self.d.start,'workstation',4173);self.assertEqual(self.h.procs[0].terminated,1);self.assertEqual(self.h.known[4173],{300});self.assertEqual(self.d.managed,{})
 def test_timeout_kills_only_owned(self):
  self.add();self.h.force=set();self.assertRaises(Refused,self.d.start,'workstation',4173);self.assertEqual(self.h.procs[0].terminated,1);self.assertEqual(self.d.managed,{})
 def test_separate_children(self):
  self.add();self.add(4174,9000);self.d.start('workstation',4173);self.d.start('workstation',4174);self.d.remove('workstation',4173);self.assertEqual(self.h.procs[0].terminated,1);self.assertEqual(self.h.procs[1].terminated,0);self.assertIn(('workstation',4174),self.d.managed)
 def test_exited_child_no_kill(self):
  self.add();self.d.start('workstation',4173);p=self.h.procs[0];p.returncode=255;self.h.known[4173]={900};self.d.stop('workstation',4173);self.assertEqual(p.terminated,0);self.assertEqual(p.killed,0);self.assertEqual(self.h.known[4173],{900})
 def test_unknown_and_malformed_host(self):
  self.assertRaises(Refused,self.d.start,'unknown',4173)
  for host in ['-oProxyCommand=x','*.example.com','http://a','user@host','a b','a..b']:
   with self.subTest(host=host):self.assertRaises(Refused,self.d.profile_add,'new',host,'test',22)
  self.assertRaises(Refused,self.d.profile_add,'new','a','-oBad',22)
 def test_duplicate_bad_port(self):
  self.add();self.d.profile_add('other','other.example','test',22)
  self.assertRaises(Refused,self.d.add,'other',4173,80)
  for p in [0,99,65536,'-1','1:foo','1e3']:self.assertRaises(Refused,self.d.add,'workstation',p,8080)
 def test_open_local_only(self):
  self.add();self.assertRaises(Refused,self.d.open,'workstation',4173);self.d.start('workstation',4173)
  self.assertEqual(self.d.open('workstation',4173,'/test'),'http://127.0.0.1:4173/test')
  for path in ['https://example.com','//evil','/\\evil']:self.assertRaises(Refused,self.d.open,'workstation',4173,path)
 def test_profile_store(self):
  p=Path(self.tmp.name)/'profiles.json';s=ProfileStore(p)
  with s as profiles:
   profiles['workstation']=self.h.p['workstation'];s.save(profiles)
   self.assertRaises(Refused,ProfileStore(p).__enter__)
  with ProfileStore(p) as profiles:self.assertEqual(profiles,self.h.p)
 def test_netstat(self):
  sample='TCP 0.0.0.0:4173 0.0.0.0:0 LISTENING 112\nTCP 127.0.0.1:4173 127.0.0.1:1234 ESTABLISHED 999\nTCP [::1]:4173 [::]:0 LISTENING 123\nTCP 127.0.0.1:4174 0.0.0.0:0 LISTENING 30'
  self.assertEqual(parse_netstat(sample,4173),{112,123})
 def test_quit_only_owned(self):
  self.add();self.add(4174,4174);self.d.start('workstation',4173);self.h.known[4174]={123};self.assertEqual(self.d.close(),[]);self.assertEqual(self.h.procs[0].terminated,1);self.assertEqual(self.h.known[4174],{123})
if __name__=='__main__':unittest.main(verbosity=2)
