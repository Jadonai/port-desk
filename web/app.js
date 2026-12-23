'use strict';
const $=id=>document.getElementById(id);
let token='',busy=false,selected=null,editing=null,knownProfiles=[];
async function req(path,body){const options={headers:{}};if(token)options.headers.Authorization='Bearer '+token;if(body!==undefined){options.method='POST';options.headers['Content-Type']='application/json';options.body=JSON.stringify(body)}const r=await fetch(path,options),d=await r.json();if(!r.ok)throw Error(d.error||'Request failed');return d}
function closeDetails(){selected=null;$('detail-section').hidden=true;$('live').checked=false;$('snapshot').textContent='';$('access-guide').textContent='';$('remote-result').textContent='Remote application not inspected.';$('environment').value='unknown';$('auth').value='unknown';}
function closeEdit(){editing=null;$('edit-section').hidden=true;$('edit-label').value='';}
function closeRegistry(){$('registry-section').hidden=true;$('registry-rows').replaceChildren();}
function signout(){token='';$('dash').hidden=true;$('login').hidden=false;$('code').value='';$('rows').replaceChildren();$('projects').replaceChildren();$('profile').replaceChildren();$('machine').textContent='Managed machine';$('preview').textContent='';$('check-result').textContent='';$('newprofile').reset();$('add').reset();knownProfiles=[];closeDetails();closeEdit();closeRegistry();}
function button(label,fn,disabled=false,secondary=false){const b=document.createElement('button');b.textContent=label;b.disabled=disabled;if(secondary)b.className='secondary';b.addEventListener('click',fn);return b}
function cell(tr,text){const td=document.createElement('td');td.textContent=String(text);tr.append(td);return td}
function sameRow(a,b){return a&&b&&a.profile===b.profile&&a.local===b.local&&a.remote===b.remote&&a.label===b.label;}
function render(state){
 const m=state.machine;$('machine').textContent=m?'Managing '+m.hostname+' ('+m.platform+') • '+m.version:'Managed machine';
 $('alloff').disabled=!state.ownedCount;knownProfiles=state.profiles;
 const ps=state.projects||[];$('project-section').hidden=!ps.length;$('projects').replaceChildren();
 for(const p of ps){const tr=document.createElement('tr');cell(tr,p.label);cell(tr,p.port);cell(tr,p.commit);cell(tr,p.status);const action=cell(tr,'');action.append(button(p.status==='ON'||p.status==='CHECK'?'Stop my preview':'Start verified preview',()=>{const act=p.status==='ON'||p.status==='CHECK'?'project_stop':'project_start';if(confirm((act==='project_start'?'Run the locally approved rehearsal verification and launch ':'Stop only the manager-owned rehearsal ')+p.label+'? No code update or public deployment.'))perform({action:act,project:p.id,confirm:true})},!['ON','OFF','CHECK'].includes(p.status)));$('projects').append(tr)}
 const keep=$('profile').value;$('profile').replaceChildren();for(const p of state.profiles){const o=document.createElement('option');o.value=p.name;o.textContent=p.name+' ('+p.user+'@'+p.host+':'+p.port+')';$('profile').append(o)}
 if([...$('profile').options].some(x=>x.value===keep))$('profile').value=keep;
 $('empty-profiles').hidden=state.profiles.length>0;$('add-button').disabled=!state.profiles.length;
 if(selected&&!state.rows.some(r=>sameRow(selected,r)))closeDetails();
 if(editing&&!state.rows.some(r=>sameRow(editing,r)))closeEdit();
 $('rows').replaceChildren();for(const r of state.rows){const tr=document.createElement('tr');cell(tr,r.label);cell(tr,r.profile);cell(tr,r.local);cell(tr,r.remote);const power=cell(tr,'');power.append(button(r.power==='ON'||r.power==='CHECK'?'Turn OFF':'Turn ON',()=>perform({action:r.power==='ON'||r.power==='CHECK'?'off':'on',profile:r.profile,local:r.local}),r.power==='OCCUPIED'));const td=cell(tr,'');
 td.append(button('Preview info',()=>perform({action:'preview',profile:r.profile,local:r.local,path:'/'}),r.power!=='ON',true));
 td.append(button('Details / access',()=>{if(busy)return;closeDetails();selected=r;$('detail-section').hidden=false;$('detail-title').textContent=r.label+' | '+r.profile+' | '+r.local+' → '+r.remote;refreshDetails(true)},false,true));
 td.append(button('Edit',()=>{if(busy)return;editing=r;$('edit-section').hidden=false;$('edit-title').textContent='Edit '+r.label;$('edit-remote').value=r.remote;$('edit-local').value=r.local;$('edit-label').value=r.label},!['OFF','OCCUPIED'].includes(r.power),true));
 td.append(button('Remove',()=>{if(confirm('Remove this saved mapping? Only this dashboard’s tunnel can be stopped.'))perform({action:'remove',profile:r.profile,local:r.local,confirm:true})},false,true));const note=document.createElement('div');note.textContent=r.status;td.append(note);$('rows').append(tr)}
}
function renderDetails(d){const lines=['Observed: '+d.time,d.status,''];for(const x of d.listeners||[])lines.push('PID '+x.pids+' | '+x.scope+' | '+x.status);if(d.listeners===null)lines.push('Listener observation unavailable.');else if(!d.listeners.length)lines.push('No listener observed.');const c=d.counts;lines.push('',c?'Established: '+c.established+' | Pending: '+c.pending+' | Other: '+c.other:'Connection counts unavailable.','',...d.warnings,'','Local socket metadata only, not an attack detector.');$('snapshot').textContent=lines.join('\n');}
function renderAccess(a,initial){$('access-guide').textContent=a.environmentLabel+' • '+a.authLabel+'\n'+a.instructions+'\n'+a.notice;$('access-save').disabled=!!a.unavailable;if(initial){$('environment').value=a.environment;$('auth').value=a.auth;}}
function renderRegistry(rows){$('registry-rows').replaceChildren();for(const x of rows){const tr=document.createElement('tr');for(const k of ['port','status','scope','pids','label'])cell(tr,x[k]);$('registry-rows').append(tr)}$('registry-section').hidden=false}
function refreshDetails(initial=false){if(selected)perform({action:'details',profile:selected.profile,local:selected.local},initial)}
async function perform(action,initial=false){if(busy||!token)return;busy=true;$('status').textContent='Working…';const detailRow=selected;
try{const d=await req('/api/action',action);if(d.state)render(d.state);if(d.preview)$('preview').textContent='Host-local preview: '+d.preview+'\nIf viewing from another device, forward that host port separately in your local Port Desk. This dashboard never proxies development servers.';
 if(d.details&&sameRow(detailRow,selected)){renderDetails(d.details);renderAccess(d.access,initial)}
 if(action.action==='set_access'&&d.access&&sameRow(detailRow,selected))renderAccess(d.access,true);
 if(d.remoteDetails&&sameRow(detailRow,selected))$('remote-result').textContent=d.remoteDetails;
 if(d.portCheck)$('check-result').textContent=d.portCheck;if(d.registry)renderRegistry(d.registry);
 if(action.action==='edit_port')closeEdit();if(action.action==='logout')signout();$('status').textContent=d.message||'Ready.';
}catch(e){$('status').textContent=e.message;if(e.message==='Sign in to Port Desk.')signout()}finally{busy=false}}
$('loginform').addEventListener('submit',async e=>{e.preventDefault();if(busy)return;busy=true;try{const d=await req('/api/login',{code:$('code').value});token=d.token;$('code').value='';const state=await req('/api/status');render(state);$('login').hidden=true;$('dash').hidden=false;$('status').textContent='Signed in.'}catch(e){$('status').textContent=e.message;signout()}finally{busy=false}});
$('add').addEventListener('submit',e=>{e.preventDefault();perform({action:'add_port',profile:$('profile').value,remote:$('remote').value,local:$('local').value||$('remote').value,label:$('label').value,start:$('start').checked})});
$('newprofile').addEventListener('submit',e=>{e.preventDefault();perform({action:'add_profile',name:$('name').value,host:$('host').value,user:$('user').value,sshPort:$('sshport').value,confirm:$('confirm').checked})});
$('refresh').addEventListener('click',()=>perform({action:'refresh'}));$('out').addEventListener('click',()=>perform({action:'logout'}));
$('alloff').addEventListener('click',()=>{if(confirm('Stop all SSH tunnels owned by this Port Desk instance? Remote services and saved mappings stay unchanged.'))perform({action:'all_off',confirm:true})});
$('registry').addEventListener('click',()=>perform({action:'registry'}));$('registry-close').addEventListener('click',closeRegistry);
$('detail-refresh').addEventListener('click',()=>refreshDetails(false));$('detail-close').addEventListener('click',closeDetails);
$('remote-once').addEventListener('click',()=>{if(!selected)return;const p=knownProfiles.find(x=>x.name===selected.profile);if(p&&confirm('Inspect only Linux remote listener '+p.user+'@'+p.host+':'+p.port+' port '+selected.remote+'? No process command lines, file contents, secrets or changes.'))perform({action:'remote_details',profile:selected.profile,local:selected.local,confirm:true})});
$('access').addEventListener('submit',e=>{e.preventDefault();if(selected)perform({action:'set_access',profile:selected.profile,local:selected.local,environment:$('environment').value,auth:$('auth').value})});
$('check-form').addEventListener('submit',e=>{e.preventDefault();perform({action:'check_port',local:$('check-local').value})});
$('edit').addEventListener('submit',e=>{e.preventDefault();if(editing)perform({action:'edit_port',profile:editing.profile,current:editing.local,remote:$('edit-remote').value,local:$('edit-local').value,label:$('edit-label').value})});$('edit-cancel').addEventListener('click',closeEdit);
setInterval(()=>{if(token&&selected&&$('live').checked)refreshDetails(false)},12000);
