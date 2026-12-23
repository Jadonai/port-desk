import json,subprocess,unittest
from types import SimpleNamespace
from portdesk_discovery import terminal_command,discovery_command,discover,parse_result,DISCOVERY_SCRIPT
from portdesk import Refused
class Tests(unittest.TestCase):
 def setUp(self):self.profile={'host':'dev.example','user':'dev','ssh_port':22,'key':None,'forwards':{}};self.port=11081
 def test_terminal_exact_target_and_no_remote_command(self):
  a=terminal_command('ssh',self.profile);self.assertEqual(a[-2:],['-tt','dev@dev.example']);self.assertIn('StrictHostKeyChecking=yes',a);self.assertIn('ClearAllForwardings=yes',a);self.assertNotIn('-L',a);self.assertNotIn('-R',a);self.assertNotIn('-D',a);self.assertIn('ForwardAgent=no',a)
 def test_discovery_fixed_readonly_shell(self):
  a=discovery_command('ssh',self.profile,self.port);self.assertEqual(a[-3:-1],['-T','dev@dev.example']);self.assertTrue(a[-1].endswith(' 11081'));self.assertIn('python3 -c ',a[-1]);self.assertIn('"/cwd"',DISCOVERY_SCRIPT);self.assertNotIn('/cmdline',DISCOVERY_SCRIPT);self.assertNotIn('/environ',DISCOVERY_SCRIPT);self.assertNotIn('os.kill',DISCOVERY_SCRIPT)
 def test_bad_port_refused(self):self.assertRaises(Refused,discovery_command,'ssh',self.profile,'22; whoami')
 def test_host_option_refused(self):self.profile['host']='-oProxyCommand=bad';self.assertRaises(Refused,terminal_command,'ssh',self.profile)
 def test_valid_result(self):
  d={'port':11081,'state':'FOUND','processes':[{'pid':123,'directory':'/home/dev/project','program':'node','binding':'loopback'}]};s=parse_result(json.dumps(d),11081);self.assertIn('/home/dev/project',s);self.assertIn('PID 123',s)
 def test_unknown_owner_data_not_disclosed(self):
  r={'port':11081,'state':'HOLD — different process owner','processes':[]};s=parse_result(json.dumps(r),11081);self.assertIn('HOLD',s);self.assertNotIn('directory:',s)
 def test_mismatched_port_denied(self):self.assertRaises(Refused,parse_result,json.dumps({'port':12345,'state':'AVAILABLE','processes':[]}),11081)
 def test_injected_ansi_denied(self):
  r={'port':11081,'state':'FOUND','processes':[{'pid':123,'directory':'/home/dev/\x1b[31m','program':'node','binding':'loopback'}]};self.assertRaises(Refused,parse_result,json.dumps(r),11081)
 def test_fake_transport_only(self):
  called=[]
  def run(a,**kw):called.append((a,kw));return SimpleNamespace(returncode=0,stdout=json.dumps({'port':11081,'state':'AVAILABLE','processes':[]}))
  self.assertIn('AVAILABLE',discover('ssh',self.profile,11081,run));self.assertEqual(len(called),1);self.assertFalse(called[0][1]['shell'])
 def test_transport_failure_refuses(self):
  self.assertRaises(Refused,discover,'ssh',self.profile,11081,lambda *a,**kw:SimpleNamespace(returncode=1,stdout='failed'))
if __name__=='__main__':unittest.main()
