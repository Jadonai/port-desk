"""Local listening socket inventory, not network scanning. Exact selected remote checks remain in discovery."""
from __future__ import annotations
import os,re,shutil,subprocess,sys
from pathlib import Path
import portdesk as core

def windows_listeners(raw):
 rows=[]
 for line in raw.splitlines():
  f=line.split()
  if len(f)!=5 or f[0].upper()!='TCP' or f[3].upper()!='LISTENING':continue
  addr,sep,p=f[1].rpartition(':')
  try:n=core.port(p);pid=int(f[4]);assert pid>0
  except (ValueError,AssertionError,core.Refused):continue
  if not sep:continue
  addr=addr.strip('[]');scope='loopback' if addr in ('127.0.0.1','::1') else 'non-loopback'
  rows.append({'port':n,'pid':pid,'scope':scope})
 return rows

def linux_listeners(raw):
 rows=[]
 for line in raw.splitlines():
  f=line.split()
  if len(f)<5 or f[0]!='LISTEN':continue
  addr,sep,p=f[3].rpartition(':')
  if not sep:continue
  try:n=core.port(p)
  except core.Refused:continue
  scope='loopback' if addr.strip('[]') in ('127.0.0.1','::1') else 'non-loopback'
  pids={int(x) for x in re.findall(r'\bpid=(\d+)\b',line) if int(x)>0}
  rows.extend({'port':n,'pid':pid,'scope':scope} for pid in (sorted(pids) if pids else [None]))
 return rows

def local_inventory():
 if os.name=='nt':
  exe=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'netstat.exe'; argv=[str(exe),'-a','-n','-o','-p','TCP']; parser=windows_listeners; kwargs={'creationflags':getattr(subprocess,'CREATE_NO_WINDOW',0)}
 elif sys.platform.startswith('linux'):
  exe=shutil.which('ss');
  if not exe:raise core.Refused('The local socket inventory tool ss is unavailable.')
  argv=[exe,'-H','-ltnp'];parser=linux_listeners;kwargs={}
 else:raise core.Refused('Local listener inventory is available on Windows and Linux.')
 try:r=subprocess.run(argv,capture_output=True,text=True,timeout=8,check=True,shell=False,**kwargs)
 except (OSError,subprocess.SubprocessError) as e:raise core.Refused('Unable to read local listeners. No port can be assumed free.') from e
 if len(r.stdout)>1024*1024:raise core.Refused('Local socket table unexpectedly large.')
 return parser(r.stdout)

def annotate(rows,desk):
 # Only public local TCP port metadata; never show process arguments, foreign peers, or external connections.
 saved={int(l):(n,m) for n,p in desk.profiles.items() for l,m in p['forwards'].items()}; grouped={}
 for x in rows:
  p=x['port']; item=grouped.setdefault(p,{'port':p,'pids':set(),'scope':set()});item['scope'].add(x['scope']);item['pids'].add(x['pid'])
 for p,item in sorted(grouped.items()):
  n,m=saved.get(p,('',{}));own=desk.managed.get((n,p));pid=own[0].pid if own and own[0].poll() is None else None
  item['status']='MANAGED' if pid is not None and item['pids']=={pid} and item['scope']=={'loopback'} else 'EXTERNAL / UNKNOWN'
  item['label']=m.get('label') or ('Saved mapping' if n else '');item['pids']=' / '.join(str(x) if x is not None else '?' for x in sorted(item['pids'],key=lambda a:a or 0));item['scope']=' / '.join(sorted(item['scope']))
 return [grouped[p] for p in sorted(grouped)]

def inspect_port(desk,local):
 local=core.port(local);saved=[(n,m) for n,p in desk.profiles.items() for l,m in p['forwards'].items() if int(l)==local];status=desk.status(local,saved[0][0] if saved else None)
 text=f'Local port {local}: {status}'
 if saved:text+=f'\nAlready saved: {saved[0][0]} → {saved[0][1]["remote"]} ({saved[0][1]["label"] or "unnamed"}).'
 else:text+='\nNot assigned to a saved mapping.'
 if local<1024:text+='\nUse a nonprivileged local port (1024 or higher).'
 text+='\nAvailability can change; Start rechecks before opening a tunnel. No process was stopped.'
 return text
