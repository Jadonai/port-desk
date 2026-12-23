"""Local, owner-declared access guidance. No credentials, commands or arbitrary notes."""
from __future__ import annotations
import hashlib,json,os,platform,socket,tempfile
from pathlib import Path
import portdesk as core

VERSION='R8'
ENVIRONMENTS={
 'unknown':'Not classified',
 'development':'Development',
 'rehearsal':'Private rehearsal / testing',
 'staging':'Staging',
 'production':'Production',
}
AUTH_METHODS={
 'unknown':'Not classified',
 'none':'No application sign-in expected',
 'account':'Application account',
 'operator':'Operator key / temporary code',
 'telegram':'Verified Telegram identity',
 'oauth':'External identity / SSO',
}
GUIDANCE={
 'unknown':'Confirm the application’s own access procedure with its owner. A tunnel is not an application login.',
 'none':'Open the preview only if you are authorized. An application may still require authentication; do not bypass it.',
 'account':'Use the application’s account sign-in. Keep passwords in your approved password manager, not in Port Desk.',
 'operator':'Retrieve the current key/code privately from the application’s authorized operator terminal or documented secret store; enter it in the application. Port Desk never requests or retains it.',
 'telegram':'Use the application’s verified Telegram sign-in flow. Port Desk does not create or verify Telegram identities.',
 'oauth':'Use the application’s own identity provider sign-in. Port Desk does not request, store or pass identity tokens.',
}
DEFAULT={'environment':'unknown','auth':'unknown'}

def machine_identity():
 # Local OS name, not the browser viewer's machine. No network lookup or machine-wide identifier.
 host=socket.gethostname()
 host=''.join(c for c in host if c.isascii() and (c.isalnum() or c in '-_.'))[:120] or '(unavailable)'
 return {'hostname':host,'platform':platform.system() or 'Unknown','version':VERSION}

def clean_values(values):
 if not isinstance(values,dict) or set(values)!=set(DEFAULT) or not isinstance(values['environment'],str) or not isinstance(values['auth'],str) or values['environment'] not in ENVIRONMENTS or values['auth'] not in AUTH_METHODS:
  raise core.Refused('Select an environment and an application sign-in method. No custom text, keys or passwords accepted.')
 return dict(environment=values['environment'],auth=values['auth'])

def mapping_key(desk,profile,local):
 local=core.port(local);p,m=desk.mapping(profile,local)
 # A label or endpoint change cannot silently carry over guidance to a different project.
 return hashlib.sha256(json.dumps([core.name(profile),p['host'],p['user'],p['ssh_port'],local,m['remote'],m['label']],ensure_ascii=True,separators=(',',':')).encode()).hexdigest()

def describe(values):
 vals=clean_values(values)
 return dict(vals,environmentLabel=ENVIRONMENTS[vals['environment']],authLabel=AUTH_METHODS[vals['auth']],instructions=GUIDANCE[vals['auth']],notice='Owner-declared guidance, not verified application authentication. A production classification does not authorize any action.')

class AccessStore:
 def __init__(self,path=None):
  self.path=Path(path) if path is not None else None;self.records={}
 def _load(self):
  if self.path is None:return dict(self.records)
  if not self.path.exists():return {}
  try:
   if self.path.is_symlink() or not self.path.is_file() or self.path.stat().st_size>65536:raise ValueError()
   raw=json.loads(self.path.read_text(encoding='utf-8'))
   if not isinstance(raw,dict) or set(raw)!={'version','records'} or raw['version']!=1 or not isinstance(raw['records'],dict) or len(raw['records'])>256:raise ValueError()
   records={}
   for key,value in raw['records'].items():
    if not isinstance(key,str) or len(key)!=64 or any(c not in '0123456789abcdef' for c in key):raise ValueError()
    records[key]=clean_values(value)
   return records
  except (OSError,ValueError,TypeError,core.Refused) as e:raise core.Refused('Access guidance file unavailable or invalid; leave it unchanged and inspect it locally.') from e
 def _save(self,records):
  if self.path is None:self.records=dict(records);return
  self.path.parent.mkdir(parents=True,exist_ok=True)
  if self.path.is_symlink():raise core.Refused('Access guidance must not be stored through a symbolic link.')
  fd,temp=tempfile.mkstemp(prefix='access-',suffix='.tmp',dir=self.path.parent)
  try:
   with os.fdopen(fd,'w',encoding='utf-8') as f:
    json.dump({'version':1,'records':records},f,sort_keys=True,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
   os.replace(temp,self.path)
  finally:
   if os.path.exists(temp):os.unlink(temp)
 def get(self,desk,profile,local):
  key=mapping_key(desk,profile,local)
  try:return describe(self._load().get(key,DEFAULT))
  except core.Refused as e:return dict(describe(DEFAULT),unavailable=True,notice=str(e))
 def set(self,desk,profile,local,values):
  key=mapping_key(desk,profile,local);value=clean_values(values);records=self._load()
  # Purge metadata for mappings no longer saved. Never revive an obsolete endpoint.
  live={mapping_key(desk,n,l) for n,p in desk.profiles.items() for l in p['forwards']}
  records={k:v for k,v in records.items() if k in live}
  if value==DEFAULT:records.pop(key,None)
  else:records[key]=value
  if len(records)>256:raise core.Refused('Access guidance limit reached.')
  self._save(records)
  return describe(value)
 def forget(self,key):
  # Forget a declaration only if our own saved mapping was successfully changed or removed.
  try:
   records=self._load()
   if records.pop(key,None) is not None:self._save(records)
   return True
  except (OSError,core.Refused):return False
