"""Shared controller: no GUI dependency, ideal for headless hosts."""
from __future__ import annotations
import copy,re,shutil,subprocess
from pathlib import Path
import portdesk as core
from portdesk_registry import inspect_port,annotate,local_inventory
from portdesk_access import AccessStore,mapping_key

def parse_linux_ss(raw,local):
    # ss is already filtered to the requested local port. For a listener
    # whose PID cannot be verified, return unknown rather than owning it.
    owners=set()
    for line in raw.splitlines():
        fields=line.split()
        if len(fields)<5 or fields[0] != 'LISTEN':continue
        endpoint=fields[3];host,sep,p=endpoint.rpartition(':')
        if not sep or p!=str(local):continue
        if host.strip('[]') not in ('127.0.0.1','0.0.0.0','::','::1','*'):continue
        ids={int(x) for x in re.findall(r'\bpid=(\d+)\b',line) if int(x)>0}
        if not ids:return None
        owners.update(ids)
    return owners

def linux_owner(local):
    ss=shutil.which('ss')
    if not ss:return None
    try:
        p=subprocess.run([ss,'-H','-ltnp','sport', '=',f':{core.port(local)}'],capture_output=True,text=True,timeout=5,check=True)
    except (OSError,subprocess.SubprocessError):return None
    return parse_linux_ss(p.stdout,local)

class Controller:
    def __init__(self, desk, store, access=None):
        self.desk, self.store = desk, store
        path=getattr(store,'path',None)
        self.access=access if access is not None else AccessStore(Path(path).with_suffix('.access.json') if path is not None else None)
    def access_details(self,n,p):return self.access.get(self.desk,n,p)
    def set_access(self,n,p,environment,auth):
        self.access.set(self.desk,n,p,{'environment':environment,'auth':auth});return 'Access guidance saved. No credentials stored.' 
    @property
    def profiles(self): return self.desk.profiles
    def _saved(self, fn):
        old=copy.deepcopy(self.profiles)
        try: result=fn(); self.store.save(self.profiles); return result
        except Exception:
            self.profiles.clear();self.profiles.update(old);raise
    def add_profile(self,n,h,u,p): return self._saved(lambda:self.desk.profile_add(n,h,u,p))
    def key(self,n,k): return self._saved(lambda:self.desk.key(n,k))
    def add_port(self,n,remote,local,label,start=False):
        self._saved(lambda:self.desk.add(n,local,remote,label))
        if start:
            try:return self.desk.start(n,local)
            except core.Refused as exc: return f'Mapping saved, OFF. {exc}'
        return 'Mapping saved (OFF).'
    def turn_on(self,n,p): return self.desk.start(n,p)
    def turn_off(self,n,p): self.desk.stop(n,p);return 'Tunnel stopped. Remote service unchanged.'
    def toggle(self,n,p):
        p=core.port(p); current=self.desk.managed.get((n,p))
        return self.turn_off(n,p) if current and current[0].poll() is None else self.turn_on(n,p)
    def remove(self,n,p):
        key=mapping_key(self.desk,n,p);self._saved(lambda:self.desk.remove(n,p));ok=self.access.forget(key);return 'Mapping removed; external listeners untouched.'+('' if ok else ' Access guidance could not be removed; inspect the sidecar locally.')
    def check_port(self,local):return inspect_port(self.desk,local)
    def registry(self):return annotate(local_inventory(),self.desk)
    def edit_port(self,n,current,remote,local,label):
        current=core.port(current);local=core.port(local);self.desk.mapping(n,current);before=mapping_key(self.desk,n,current)
        owned=self.desk.managed.get((n,current))
        if owned and owned[0].poll() is None:raise core.Refused('Turn OFF this owned tunnel before editing.')
        if owned:self.desk.stop(n,current)
        def change():
            profile=self.desk.profile(n);del profile['forwards'][str(current)]
            self.desk.add(n,local,remote,label)
        self._saved(change);after=mapping_key(self.desk,n,local);ok=before==after or self.access.forget(before);return 'Mapping edited and saved (not started). Any external listener was left untouched.'+('' if ok else ' Previous access guidance could not be removed; inspect the sidecar locally.')
    def delete_profile(self,n):
        if self.desk.profile(n)['forwards']: raise core.Refused('Remove the profile’s port mappings first.')
        self._saved(lambda:self.profiles.pop(n));return 'Empty profile deleted.'
    def open_url(self,n,p,path): return self.desk.open(n,p,path)
    def rows(self):
        rows=[]
        for n,p in sorted(self.profiles.items()):
            for local,m in sorted(p['forwards'].items(),key=lambda x:int(x[0])):
                port=int(local); status=self.desk.status(port,n)
                if status.startswith('MANAGED LISTENING'): state='ON'
                elif status.startswith('MANAGED PROCESS'):state='CHECK'
                elif status.startswith('EXTERNAL') or 'OCCUPIED' in status:state='OCCUPIED'
                else:state='OFF'
                rows.append((n,port,m['remote'],m['label'] or f'Port {m["remote"]}',state,status))
        return rows
    def close(self):return self.desk.close()

