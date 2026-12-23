import unittest,tempfile
from portdesk_registry import windows_listeners,linux_listeners,annotate,inspect_port
from portdesk_control import Controller
from portdesk import Refused
from test_portdesk import Harness
from test_portdesk_gui import DummyStore
class RegistryTests(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.h=Harness(self.tmp.name);self.addCleanup(self.h.d.close);self.s=DummyStore();self.c=Controller(self.h.d,self.s)
 def test_windows_listening_only(self):
  s='TCP 127.0.0.1:11083 0.0.0.0:0 LISTENING 45\nTCP 127.0.0.1:9999 127.0.0.1:4444 ESTABLISHED 11\nTCP 0.0.0.0:3000 0.0.0.0:0 LISTENING 8';r=windows_listeners(s);self.assertEqual([x['port'] for x in r],[11083,3000]);self.assertEqual(r[0]['scope'],'loopback');self.assertEqual(r[1]['scope'],'non-loopback')
 def test_linux_unknown_listener(self):
  r=linux_listeners('LISTEN 0 128 127.0.0.1:11083 0.0.0.0:* users:(("node",pid=45,fd=3))\nLISTEN 0 128 [::]:443 [::]:*');self.assertEqual(r[0]['pid'],45);self.assertIsNone(r[1]['pid']);self.assertEqual(r[1]['scope'],'non-loopback')
 def test_check_saved_and_external(self):
  self.c.add_port('workstation',11083,11083,'Demo');self.h.known[11083]={22};s=inspect_port(self.h.d,11083);self.assertIn('EXTERNAL LISTENER',s);self.assertIn('Already saved',s);self.assertEqual(self.h.procs,[])
 def test_check_available_no_action(self):self.assertIn('LOCAL AVAILABLE',inspect_port(self.h.d,11084));self.assertEqual(self.h.procs,[])
 def test_registry_owned_external_distinct(self):
  self.c.add_port('workstation',11083,11083,'Demo',True);r=annotate([{'port':11083,'pid':self.h.procs[0].pid,'scope':'loopback'},{'port':11084,'pid':99,'scope':'loopback'}],self.h.d);self.assertEqual(r[0]['status'],'MANAGED');self.assertEqual(r[1]['status'],'EXTERNAL / UNKNOWN');self.assertEqual(r[0]['label'],'Demo')
 def test_nonloopback_not_managed(self):
  self.c.add_port('workstation',11083,11083,'Demo',True);r=annotate([{'port':11083,'pid':self.h.procs[0].pid,'scope':'non-loopback'}],self.h.d);self.assertEqual(r[0]['status'],'EXTERNAL / UNKNOWN')
 def test_edit_off_mapping(self):
  self.c.add_port('workstation',11081,21081,'Old');self.c.edit_port('workstation',21081,11081,11081,'App');self.assertNotIn('21081',self.c.profiles['workstation']['forwards']);self.assertEqual(self.c.profiles['workstation']['forwards']['11081']['label'],'App');self.assertEqual(self.h.procs,[])
 def test_edit_on_refused(self):
  self.c.add_port('workstation',11081,21081,'Old',True);self.assertRaises(Refused,self.c.edit_port,'workstation',21081,11081,11081,'App');self.assertEqual(self.h.procs[0].terminated,0)
 def test_edit_duplicate_restore(self):
  self.c.add_port('workstation',11081,21081,'Old');self.c.add_port('workstation',11083,11083,'Other');self.assertRaises(Refused,self.c.edit_port,'workstation',21081,11081,11083,'App');self.assertIn('21081',self.c.profiles['workstation']['forwards']);self.assertIn('11083',self.c.profiles['workstation']['forwards'])
 def test_edit_external_mapping_keeps_process(self):
  self.c.add_port('workstation',11081,21081,'Old');self.h.known[21081]={999};self.c.edit_port('workstation',21081,11081,11081,'App');self.assertEqual(self.h.known[21081],{999});self.assertEqual(self.h.procs,[])
if __name__=='__main__':unittest.main()
