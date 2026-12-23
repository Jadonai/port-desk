import unittest,tempfile,json,copy
from pathlib import Path
from portdesk import Refused,ProfileStore
from portdesk_gui import Controller,parse_linux_ss
from test_portdesk import Harness
class DummyStore:
 def __init__(self):self.saved=[];self.fail=False
 def save(self,data):
  if self.fail:raise OSError('save blocked')
  self.saved.append(copy.deepcopy(data))
class ControllerTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.h=Harness(self.tmp.name);self.addCleanup(self.h.d.close);self.s=DummyStore();self.c=Controller(self.h.d,self.s)
 def test_add_save_not_connect(self):
  self.c.add_port('workstation',11080,21080,'Example project',False);self.assertEqual(len(self.h.procs),0);self.assertEqual(self.c.rows()[0][4],'OFF');self.assertEqual(self.s.saved[-1]['workstation']['forwards']['21080']['remote'],11080)
 def test_add_and_start(self):
  self.c.add_port('workstation',11080,21080,'Example project',True);self.assertEqual(self.c.rows()[0][4],'ON');self.assertEqual(self.c.open_url('workstation',21080,'/'),'http://127.0.0.1:21080/');self.assertIn('127.0.0.1:21080:127.0.0.1:11080',self.h.args[0]);self.assertEqual(len(self.s.saved),1)
 def test_toggle_one_only(self):
  self.c.add_port('workstation',11080,21080,'A',True);self.c.add_port('workstation',11085,21085,'B',True);self.c.toggle('workstation',21080);self.assertEqual(self.h.procs[0].terminated,1);self.assertEqual(self.h.procs[1].terminated,0);self.assertEqual(len(self.c.profiles['workstation']['forwards']),2)
 def test_conflict_saved_off(self):
  self.h.known[21080]={999};r=self.c.add_port('workstation',11080,21080,'A',True);self.assertIn('Mapping saved, OFF',r);self.assertEqual(self.c.rows()[0][4],'OCCUPIED');self.assertEqual(self.h.procs,[]);self.assertRaises(Refused,self.c.turn_off,'workstation',21080)
 def test_remove_external_mapping_confirms_no_kill(self):
  self.c.add_port('workstation',11080,21080,'A');self.h.known[21080]={999};self.c.remove('workstation',21080);self.assertEqual(self.h.known[21080],{999});self.assertEqual(self.h.procs,[])
 def test_close_only_own(self):
  self.c.add_port('workstation',11080,21080,'A',True);self.c.add_port('workstation',11085,21085,'B');self.h.known[21085]={888};self.assertEqual(self.c.close(),[]);self.assertEqual(self.h.procs[0].terminated,1);self.assertEqual(self.h.known[21085],{888})
 def test_save_error_rolls_back_without_start(self):
  self.s.fail=True;self.assertRaises(OSError,self.c.add_port,'workstation',11080,21080,'A',True);self.assertEqual(self.c.profiles['workstation']['forwards'],{});self.assertEqual(self.h.procs,[])
 def test_profile_persistence_r1_compatibility(self):
  p=Path(self.tmp.name)/'profiles.json';s=ProfileStore(p)
  with s as prof:
   prof.update(self.h.p);s.save(prof)
  with ProfileStore(p) as prof:self.assertEqual(prof,self.h.p);self.assertEqual(self.h.procs,[])
 def test_remove_nonempty_profile_refused(self):
  self.c.add_port('workstation',11080,21080,'A');self.assertRaises(Refused,self.c.delete_profile,'workstation');self.assertIn('workstation',self.c.profiles)
 def test_browser_open_refuses_unowned_and_external_urls(self):
  self.c.add_port('workstation',11080,21080,'A');self.assertRaises(Refused,self.c.open_url,'workstation',21080,'/');self.c.turn_on('workstation',21080);self.assertRaises(Refused,self.c.open_url,'workstation',21080,'//other.example/')
class LinuxOwnerTests(unittest.TestCase):
 def test_named_owner(self):
  self.assertEqual(parse_linux_ss('LISTEN 0 128 127.0.0.1:21085 0.0.0.0:* users:(("ssh",pid=1234,fd=4))',21085),{1234})
 def test_unowned_listener_unknown(self):
  self.assertIsNone(parse_linux_ss('LISTEN 0 128 0.0.0.0:21085 0.0.0.0:*',21085))
 def test_multiple_owners(self):
  self.assertEqual(parse_linux_ss('LISTEN 0 128 [::1]:21085 [::]:* users:(("ssh",pid=1234,fd=4),("ssh",pid=4321,fd=5))',21085),{1234,4321})
 def test_excludes_other_ports(self):
  self.assertEqual(parse_linux_ss('LISTEN 0 128 127.0.0.1:29300 0.0.0.0:* users:(("ssh",pid=1234,fd=4))',21085),set())
 def test_empty(self):self.assertEqual(parse_linux_ss('',21085),set())
if __name__=='__main__':unittest.main()
