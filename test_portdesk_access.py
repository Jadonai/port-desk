import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from portdesk import Refused,ProfileStore
from portdesk_access import AccessStore,clean_values,machine_identity
from portdesk_control import Controller
from test_portdesk import Harness

class AccessTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
  self.h=Harness(self.root/'logs');self.addCleanup(self.h.d.close)
  self.store=ProfileStore(self.root/'profiles.json');profiles=self.store.__enter__();self.addCleanup(self.store.__exit__,None,None,None)
  profiles.update(self.h.p);self.h.d.profiles=profiles
  self.c=Controller(self.h.d,self.store);self.c.add_port('workstation',8080,18080,'Example')
 def test_legacy_file_unchanged_and_default(self):
  path=self.root/'profiles.json';before=path.read_bytes()
  d=self.c.access_details('workstation',18080);self.assertEqual((d['environment'],d['auth']),('unknown','unknown'));self.assertEqual(path.read_bytes(),before)
  self.c.set_access('workstation',18080,'rehearsal','operator')
  self.assertEqual(path.read_bytes(),before);self.assertEqual(set(json.loads(path.read_bytes())),{'version','profiles'})
  after=Controller(self.h.d,self.store);self.assertEqual(after.access_details('workstation',18080)['auth'],'operator');self.assertIn('never requests or retains',after.access_details('workstation',18080)['instructions'])
  raw=(self.root/'profiles.access.json').read_text();self.assertNotIn('developer',raw);self.assertNotIn('workstation',raw);self.assertNotIn('Example',raw)
  self.assertEqual(self.h.procs,[])
 def test_no_arbitrary_guidance_or_secret_fields(self):
  for value in ('bad','https://example.invalid',{'password':'secret'},None):
   self.assertRaises(Refused,self.c.set_access,'workstation',18080,'production',value)
  self.assertRaises(Refused,clean_values,{'environment':'unknown','auth':'unknown','key':'secret'})
  self.assertFalse((self.root/'profiles.access.json').exists())
 def test_mapping_edit_resets_guidance(self):
  self.c.set_access('workstation',18080,'development','account')
  self.c.edit_port('workstation',18080,8081,18081,'Updated')
  self.assertEqual(self.c.access_details('workstation',18081)['environment'],'unknown')
  self.assertRaises(Refused,self.c.access_details,'workstation',18080)
  self.assertEqual(json.loads((self.root/'profiles.access.json').read_text())['records'],{})
 def test_exact_same_edit_retains_guidance(self):
  self.c.set_access('workstation',18080,'development','account')
  self.c.edit_port('workstation',18080,8080,18080,'Example')
  self.assertEqual(self.c.access_details('workstation',18080)['auth'],'account')
 def test_mapping_remove_does_not_revive_old_guidance(self):
  self.c.set_access('workstation',18080,'production','oauth')
  self.c.remove('workstation',18080);self.c.add_port('workstation',8080,18080,'Example')
  self.assertEqual(self.c.access_details('workstation',18080)['auth'],'unknown')
 def test_invalid_file_is_held_not_overwritten(self):
  p=self.root/'profiles.access.json';p.write_text('invalid')
  self.assertTrue(self.c.access_details('workstation',18080)['unavailable'])
  self.assertRaises(Refused,self.c.set_access,'workstation',18080,'rehearsal','account')
  self.assertEqual(p.read_text(),'invalid');self.assertEqual(self.c.rows()[0][4],'OFF')
 def test_machine_no_lookup(self):
  with patch('portdesk_access.socket.gethostname',return_value='example-machine'),patch('portdesk_access.platform.system',return_value='Linux'):
   self.assertEqual(machine_identity(),{'hostname':'example-machine','platform':'Linux','version':'R8'})
 def test_unknown_flags_do_not_write_arbitrary_values(self):
  self.c.set_access('workstation',18080,'staging','telegram')
  self.c.set_access('workstation',18080,'unknown','unknown')
  self.assertEqual(json.loads((self.root/'profiles.access.json').read_text())['records'],{})

if __name__=='__main__':unittest.main()
