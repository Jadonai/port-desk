import hashlib,json,tempfile,unittest
from pathlib import Path
from project_launcher import load_recipes,Projects,ProjectHold
from test_portdesk import FakeProcess
class ProjectTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.repo=self.root/'repo';self.repo.mkdir();(self.repo/'verify.cjs').write_text('');(self.repo/'rehearse-test.cjs').write_text('');self.commit='f'*40;self.port=11081;self.recipe={'schema':1,'projects':[{'id':'test','label':'Fixture','root':str(self.repo),'commit':self.commit,'port':self.port,'checks':[{'argv':['verify.cjs'],'markers':['GATE PASS']}],'launch':['rehearse-test.cjs'],'ready_markers':['STATIC=http://127.0.0.1:11081','LIVE_WRITE=NO']}]};self.known=set();self.calls=[];self.procs=[];self.time=0.;self.dirty=False;self.wrong=False;self.fail=False;self.ready=True;self.race=False;self.r=self.write();self.projects=Projects(self.r,self.root/'logs',listener=lambda p:self.known,runner=self.runner,launch=self.launch,clock=lambda:self.time,sleep=self.sleep,node='/test/node',git='/test/git',health=lambda:None);self.addCleanup(self.projects.close)
 def write(self):
  p=self.root/'recipe.json';p.write_text(json.dumps(self.recipe));return load_recipes(p,hashlib.sha256(p.read_bytes()).hexdigest(),base_home=self.root)
 def runner(self,a,cwd,t):
  self.calls.append(a)
  if 'rev-parse' in a:return ('a'*40 if self.wrong else self.commit)+'\n'
  if 'status' in a:return ' M file' if self.dirty else ''
  return 'INVALID' if self.fail else 'GATE PASS'
 def launch(self,a,cwd,log):
  self.calls.append(a);p=FakeProcess(1234);self.procs.append(p);self.known={888} if self.race else {1234};
  if self.ready:log.write(b'STATIC=http://127.0.0.1:11081\nLIVE_WRITE=NO\n')
  return p
 def sleep(self,t):self.time+=t
 def test_no_autostart(self):self.assertEqual(self.projects.status()[0]['status'],'OFF');self.assertEqual(self.calls,[])
 def test_fixed_recipe_launch(self):
  self.assertIn('Verified rehearsal',self.projects.start('test'));self.assertEqual(self.projects.status()[0]['status'],'ON');self.assertIn(['/test/node','verify.cjs'],self.calls);self.assertIn(['/test/node','rehearse-test.cjs'],self.calls);self.assertFalse(any('pull' in a for a in self.calls));self.projects.stop('test');self.assertEqual(self.procs[0].terminated,1)
 def test_external_preserved(self):
  self.known={999};self.assertRaises(ProjectHold,self.projects.start,'test');self.assertRaises(ProjectHold,self.projects.stop,'test');self.assertEqual(self.known,{999});self.assertEqual(self.procs,[])
 def test_unknown_owner_hold(self):self.known=None;self.assertRaises(ProjectHold,self.projects.start,'test');self.assertEqual(self.procs,[])
 def test_commit_mismatch_hold(self):self.wrong=True;self.assertRaises(ProjectHold,self.projects.start,'test');self.assertEqual(self.procs,[])
 def test_dirty_hold(self):self.dirty=True;self.assertRaises(ProjectHold,self.projects.start,'test');self.assertEqual(self.procs,[])
 def test_failed_gate_hold(self):self.fail=True;self.assertRaises(ProjectHold,self.projects.start,'test');self.assertEqual(self.procs,[])
 def test_wrong_listener_stops_only_child(self):self.race=True;self.assertRaises(ProjectHold,self.projects.start,'test');self.assertEqual(self.procs[0].terminated,1);self.assertEqual(self.known,{888})
 def test_missing_ready_stops_own_child(self):self.ready=False;self.assertRaises(ProjectHold,self.projects.start,'test');self.assertEqual(self.procs[0].terminated,1)
 def test_digest_changed(self):self.assertRaises(ProjectHold,load_recipes,self.root/'recipe.json','0'*64,self.root)
 def test_command_injection_refused(self):self.recipe['projects'][0]['launch']=['-e','process.exit(0)'];self.assertRaises(ProjectHold,self.write)
 def test_bad_pin_refused(self):self.recipe['projects'][0]['commit']='unverified';self.assertRaises(ProjectHold,self.write)
 def test_wrong_root_refused(self):self.recipe['projects'][0]['root']='/etc';self.assertRaises(ProjectHold,self.write)
 def test_missing_loopback_marker(self):self.recipe['projects'][0]['ready_markers']=['READY'];self.assertRaises(ProjectHold,self.write)
 def test_duplicate_port_refused(self):self.recipe['projects'].append(dict(self.recipe['projects'][0],id='second'));self.assertRaises(ProjectHold,self.write)
if __name__=='__main__':unittest.main()
