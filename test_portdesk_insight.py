import unittest
from portdesk_insight import parse_sockets,summarize
class InsightTests(unittest.TestCase):
 def test_linux_counts_only_selected(self):
  d=parse_sockets('ESTAB 0 0 127.0.0.1:11081 127.0.0.1:50000\nESTAB 0 0 127.0.0.1:11082 10.0.0.1:123\nSYN-RECV 0 0 0.0.0.0:11081 10.0.0.1:125',11081)
  self.assertEqual(d,{'established':1,'pending':1,'other':0,'non_loopback_peers':1})
 def test_windows_counts_no_listener(self):
  d=parse_sockets(' TCP 127.0.0.1:11081 0.0.0.0:0 LISTENING 33\n TCP 127.0.0.1:11081 127.0.0.1:1000 ESTABLISHED 33',11081,True)
  self.assertEqual(d['established'],1);self.assertEqual(d['non_loopback_peers'],0)
 def test_unusual_binding_and_external_alert(self):
  w=summarize('EXTERNAL LISTENER',[{'scope':'non-loopback'}],{'non_loopback_peers':1})
  self.assertEqual(len(w),3);self.assertIn('not proof',w[-1])
 def test_missing_visibility(self):self.assertIn('unavailable',summarize('OFF',[],None)[0])
 def test_no_claim_of_safety(self):self.assertIn('not an attack detector',summarize('OFF',[],{'non_loopback_peers':0})[0])
if __name__=='__main__':unittest.main()
