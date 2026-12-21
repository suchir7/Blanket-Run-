import { type FormEvent, useCallback, useEffect, useMemo, useState } from 'react'
import { api, ApiError, type Account, type Lot, type RequestItem, type Task } from './api'
import { clearCognitoSession, cognitoEnabled, signInCognito, signUpCognito } from './cognito'
import { Activity, ArrowDownRight, ArrowRight, ArrowUpRight, BadgeCheck, Bell, Boxes, Check, ChevronDown, CircleAlert, Clock3, HeartHandshake, Layers3, LogOut, MapPin, Menu, PackageCheck, Plus, RefreshCw, ShieldCheck, Snowflake, Sparkles, Truck, Users, X } from 'lucide-react'
type Summary={blankets:number;jackets:number;available:number;reserved:number;urgent:number;activeRequests:number;availableTasks:number;claimedTasks:number;inTransit:number;conflicts:number}
const money=(n:number)=>new Intl.NumberFormat('en-IN').format(n)
const date=(v:string)=>v?new Date(v+'T00:00:00').toLocaleDateString('en-IN',{day:'numeric',month:'short'}):'No deadline'
export default function App(){
 const [account,setAccount]=useState<Account|null>(null),[authLoading,setAuthLoading]=useState(true),[authError,setAuthError]=useState(''),[workspace,setWorkspace]=useState('Overview'),[summary,setSummary]=useState<Summary|null>(null),[lots,setLots]=useState<Lot[]>([]),[pendingLots,setPendingLots]=useState<Lot[]>([]),[requests,setRequests]=useState<RequestItem[]>([]),[available,setAvailable]=useState<Task[]>([]),[mine,setMine]=useState<Task[]>([]),[board,setBoard]=useState<Task[]>([]),[pendingDeliveries,setPendingDeliveries]=useState<Task[]>([]),[accessRequests,setAccessRequests]=useState<Account[]>([]),[events,setEvents]=useState<any[]>([]),[loading,setLoading]=useState(true),[error,setError]=useState(''),[toast,setToast]=useState(''),[modal,setModal]=useState<'donation'|'request'|'edit'|null>(null),[editing,setEditing]=useState<RequestItem|null>(null),[busy,setBusy]=useState(''),[mobile,setMobile]=useState(false)
 useEffect(()=>{
  let active=true
  api<{user:Account}>('/auth/me').then(result=>{if(active)setAccount(result.user)}).catch(error=>{
   if(active&&!(error instanceof ApiError&&error.status===401))setAuthError(error instanceof Error?error.message:'Could not check account session')
  }).finally(()=>{if(active)setAuthLoading(false)})
  return()=>{active=false}
 },[])
 useEffect(()=>{
  const unauthenticated=()=>setAccount(null)
  window.addEventListener('blanket:unauthorized',unauthenticated)
  return()=>window.removeEventListener('blanket:unauthorized',unauthenticated)
 },[])
 useEffect(()=>{
  if(account)setWorkspace(account.role==='volunteer'?'My route':account.role==='shelter'?'My requests':'Overview')
 },[account?.id,account?.role])
 const load=useCallback(async()=>{
  if(!account)return
  setLoading(true);setError('')
  try{
   const coordinator=account.role==='coordinator', volunteer=account.role==='volunteer', shelter=account.role==='shelter'
   const [s,l,pl,r,a,m,b,p,e,approvals]=await Promise.all([
    coordinator?api<Summary>('/dashboard/summary'):Promise.resolve(null),
    coordinator?api<Lot[]>('/inventory'):Promise.resolve([]),
    coordinator?api<Lot[]>('/inventory/pending'):Promise.resolve([]),
    volunteer?Promise.resolve([]):api<RequestItem[]>('/requests'),
    volunteer?api<Task[]>('/pickups/available'):Promise.resolve([]),
    volunteer?api<Task[]>('/pickups/mine'):Promise.resolve([]),
    coordinator?api<Task[]>('/pickups/board'):Promise.resolve([]),
    shelter?api<Task[]>('/deliveries/pending'):Promise.resolve([]),
    coordinator?api<any[]>('/events'):Promise.resolve([]),
    coordinator?api<Account[]>('/admin/access-requests'):Promise.resolve([])
   ])
   setSummary(s);setLots(l);setPendingLots(pl);setRequests(r);setAvailable(a);setMine(m);setBoard(b);setPendingDeliveries(p);setEvents(e);setAccessRequests(approvals)
  }catch(e){setError(e instanceof ApiError&&e.status===429?'The API is temporarily rate-limited. Please wait a few seconds, then retry.':e instanceof Error?e.message:'Could not connect to Blanket Run API')}finally{setLoading(false)}
 },[account])
 useEffect(()=>{if(account)load()},[account,load]); useEffect(()=>{if(toast){const t=setTimeout(()=>setToast(''),3400);return()=>clearTimeout(t)}},[toast])
 const action=async(name:string,fn:()=>Promise<unknown>)=>{setBusy(name);try{await fn();setToast('Saved successfully');await load();return true}catch(e){setToast(e instanceof Error?e.message:'Action failed');return false}finally{setBusy('')}}
 const nav=account?.role==='volunteer'?[['My route','truck'],['Available pickups','box']]:account?.role==='shelter'?[['My requests','heart'],['Overview','overview']]:[['Overview','overview'],['Inventory','box'],['Shelter needs','heart'],['Volunteer pickups','truck'],['Activity log','activity'],['Access requests','users']]
 const activeTasks=account?.role==='volunteer'?(workspace==='My route'?mine:available):board
 const filteredRequests=useMemo(()=>requests,[requests])
 const logout=async()=>{
  if(cognitoEnabled){clearCognitoSession();setAccount(null);setAccessRequests([]);return}
  try{await api('/auth/logout',{method:'POST',body:JSON.stringify({})});setAccount(null);setAccessRequests([])}
  catch(e){setToast(e instanceof Error?e.message:'Could not sign out')}
 }
 if(authLoading)return <main className="auth-loading"><Snowflake size={22}/><span>Checking your account…</span></main>
 if(!account)return <AuthExperience serviceError={authError} onAuthenticated={next=>{setAuthError('');setAccount(next)}}/>
 return <div className="app-shell">
  <aside className={`sidebar ${mobile?'open':''}`}>
   <a className="brand" href="#overview" onClick={e=>{e.preventDefault();setWorkspace('Overview');setMobile(false)}}><span className="brand-mark"><Snowflake size={23}/></span><span><b>blanket run</b><small>WINTER RELIEF, IN MOTION</small></span></a>
   <button className="sidebar-close" type="button" aria-label="Close navigation menu" onClick={()=>setMobile(false)}><X size={17}/></button>
   <div className="season-card"><div className="season-icon"><Snowflake size={18}/></div><div><strong>Winter response</strong><span>Season 2026 · Active</span></div><span className="live-dot"/></div>
   <p className="nav-label">WORKSPACE</p>
   <nav>{nav.map(([label,icon])=><button key={label} className={`nav-item ${workspace===label?'selected':''}`} onClick={()=>{setWorkspace(label);setMobile(false)}}>{icon==='overview'?<Layers3 size={17}/>:icon==='box'?<Boxes size={17}/>:icon==='heart'?<HeartHandshake size={17}/>:icon==='truck'?<Truck size={17}/>:icon==='users'?<Users size={17}/>:<Activity size={17}/>}<span>{label}</span>{label==='Access requests'&&accessRequests.length>0?<em>{accessRequests.length}</em>:null}</button>)}</nav>
   <div className="sidebar-bottom"><div className="trust-row"><ShieldCheck size={17}/><span>Verified supply network</span><span className="tiny-check"><Check size={11}/></span></div><div className="user-card"><div className="avatar">{account.name.split(' ').slice(0,2).map(x=>x[0]).join('')}</div><div className="user-info"><b>{account.name}</b><span>{account.role}</span></div><ChevronDown size={15}/></div></div>
  </aside>
 <main className="main" id="overview"><header className="topbar"><button className="mobile-menu" aria-label="Open navigation menu" aria-expanded={mobile} onClick={()=>setMobile(!mobile)}><Menu/></button><div className="breadcrumb">Operations <span>/</span> <b>{workspace}</b></div><div className="top-actions"><button className="icon-btn" title="Refresh data" onClick={load}><RefreshCw size={17}/></button><button className="icon-btn notification" title="Notifications"><Bell size={17}/><i/></button><div className="top-divider"/><span className="signed-in-user">{account.name} · {account.role}</span><button className="signout-btn" aria-label="Sign out" onClick={logout}><LogOut size={14}/><span>Sign out</span></button></div></header>
 {error?<div className="error-banner"><CircleAlert/><div><b>{error.includes('rate-limited')?'Service temporarily busy':"Can't reach the Blanket Run API"}</b><span>{error}{cognitoEnabled?'':' — start `python app.py` in the backend folder.'}</span></div><button onClick={load}><RefreshCw size={15}/> Retry</button></div>:null}
 {loading&&(account.role!=='coordinator'||!summary)?<div className="content"><div className="loading-card">Loading workspace…</div></div>:account.role==='volunteer'?<VolunteerWorkspace workspace={workspace} setWorkspace={setWorkspace} tasks={activeTasks} loading={loading} busy={busy} action={action}/>:account.role==='shelter'?<ShelterWorkspace account={account} workspace={workspace} requests={filteredRequests.filter(r=>r.shelter===account.name)} pending={pendingDeliveries} loading={loading} busy={busy} action={action} setModal={setModal} setEditing={setEditing}/>:<Coordinator account={account} workspace={workspace} setWorkspace={setWorkspace} summary={summary} lots={lots} pendingLots={pendingLots} requests={filteredRequests} tasks={activeTasks} events={events} accessRequests={accessRequests} loading={loading} setModal={setModal} busy={busy} action={action}/>}
 <footer><span>Blanket Run <b>·</b> Get warmth where it's needed.</span><span>{cognitoEnabled?'AWS staging · Synthetic data only':'Authenticated local API · Seeded inventory data'}</span></footer></main>
 {modal&& (modal==='edit'?<RequestEditModal request={editing} onClose={()=>{setModal(null);setEditing(null)}} onSaved={async()=>{setModal(null);setEditing(null);setToast('Request updated');await load()}}/>:<Modal account={account} kind={modal} request={editing} onClose={()=>{setModal(null);setEditing(null)}} onSaved={async()=>{setModal(null);setEditing(null);setToast('Your update is in the system');await load()}}/>)}{toast&&<div className="toast"><span><Check size={16}/></span>{toast}<button onClick={()=>setToast('')}><X size={14}/></button></div>}</div>
}
function AuthExperience({serviceError,onAuthenticated}:{serviceError:string;onAuthenticated:(account:Account)=>void}){
 const [mode,setMode]=useState<'signin'|'signup'>('signin')
 const [accountType,setAccountType]=useState<'volunteer'|'shelter'>('volunteer')
 const [notice,setNotice]=useState(''),[error,setError]=useState(''),[saving,setSaving]=useState(false)
 const submitting=async(event:FormEvent<HTMLFormElement>)=>{
  event.preventDefault()
  const form=event.currentTarget
  const values=new FormData(form)
  if(mode==='signup'&&values.get('password')!==values.get('confirmPassword')){
   form.reset()
   setError('Passwords do not match. Please try again.')
   return
  }
  setSaving(true);setError('');setNotice('')
  try{
   const email=String(values.get('email')||'')
   const password=String(values.get('password')||'')
   let result:{user:Account;message?:string}
   if(cognitoEnabled){
    if(mode==='signin'){
     await signInCognito(email,password)
     result=await api<{user:Account}>('/auth/me')
    }else{
     await signUpCognito(String(values.get('name')||''),email,password)
     result=await api<{user:Account;message?:string}>('/auth/signup',{
      method:'POST',
      body:JSON.stringify({accountType})
     })
    }
   }else{
    result=await api<{user:Account;message?:string}>(mode==='signin'?'/auth/signin':'/auth/signup',{
     method:'POST',
     body:JSON.stringify(mode==='signin'
      ?{email,password}
      :{accountType,name:values.get('name'),email,password})
    })
   }
   if(result.user.status==='pending_approval'){
    if(cognitoEnabled)clearCognitoSession()
    setMode('signin')
    setNotice(result.message||'Shelter access is pending coordinator approval.')
   }else onAuthenticated(result.user)
  }catch(error){
   if(error instanceof ApiError&&error.status===403&&error.message.toLowerCase().includes('approval')){
    setNotice(error.message)
    setError('')
   }else setError(error instanceof Error?error.message:'Could not authenticate')
  }
  finally{form.reset();setSaving(false)}
 }
 return <main className="auth-page">
  <section className="auth-story">
   <a className="auth-brand" href="#home"><span className="brand-mark"><Snowflake size={23}/></span><span><b>blanket run</b><small>WINTER RELIEF, IN MOTION</small></span></a>
   <div className="auth-story-copy">
    <span className="auth-kicker"><i/> A clearer path from giving to warmth</span>
    <h1>Every verified item<br/>finds its way <em>home.</em></h1>
    <p>One trusted place for community partners to coordinate winter supplies, shelter needs, and volunteer deliveries.</p>
    <div className="auth-values">
     <div><span className="auth-value-icon"><PackageCheck size={17}/></span><span><b>Verified supplies</b><small>Track stock from donation to pickup.</small></span></div>
     <div><span className="auth-value-icon"><HeartHandshake size={17}/></span><span><b>Connected partners</b><small>Match shelter needs with nearby help.</small></span></div>
     <div><span className="auth-value-icon"><Truck size={17}/></span><span><b>Visible handoffs</b><small>Keep each delivery accountable.</small></span></div>
    </div>
   </div>
   <small className="auth-story-footer">Built for practical, community-led winter response.</small>
  </section>
  <section className="auth-panel" aria-labelledby="auth-heading">
   <div className="auth-panel-head"><span className="auth-status"><i/> {cognitoEnabled?'AWS COGNITO STAGING':'LOCAL ACCOUNT SERVICE'}</span><span className="auth-region">DELHI NCR</span></div>
   <div className="auth-card">
    <div className="auth-card-heading"><div className="auth-emblem"><ShieldCheck size={19}/></div><h2 id="auth-heading">{mode==='signin'?'Welcome back':'Join the response'}</h2><p>{mode==='signin'?'Sign in to continue coordinating winter relief.':'Choose how you would like to help your community.'}</p></div>
    <div className="auth-tabs" role="group" aria-label="Account access">
     <button type="button" aria-pressed={mode==='signin'} className={mode==='signin'?'active':''} onClick={()=>{setMode('signin');setNotice('');setError('')}}>Sign in</button>
     <button type="button" aria-pressed={mode==='signup'} className={mode==='signup'?'active':''} onClick={()=>{setMode('signup');setNotice('');setError('')}}>Create account</button>
    </div>
    {mode==='signup'&&<label className="auth-field">I am joining as
     <select value={accountType} onChange={event=>setAccountType(event.target.value as 'volunteer'|'shelter')}>
      <option value="volunteer">Volunteer</option>
      <option value="shelter">Shelter partner · approval required</option>
     </select>
    </label>}
    <form className="auth-form" onSubmit={submitting}>
     {mode==='signup'&&<label className="auth-field">{accountType==='volunteer'?'Your name':'Shelter name'}
      <input name="name" autoComplete="name" required placeholder={accountType==='volunteer'?'Your full name':'Organization name'}/>
     </label>}
     <label className="auth-field">Email address
       <input name="email" type="email" autoComplete="email" maxLength={254} required placeholder="you@example.org"/>
     </label>
     {mode==='signup'&&accountType==='shelter'&&<p className="auth-approval"><ShieldCheck size={15}/> Shelter accounts are reviewed before access is granted. Coordinator access is managed separately.</p>}
     <label className="auth-field">Password
       <input name="password" type="password" autoComplete={mode==='signin'?'current-password':'new-password'} minLength={12} maxLength={128} required placeholder={mode==='signin'?'Enter your password':'At least 12 characters'}/>
     </label>
     {mode==='signup'&&<label className="auth-field">Confirm password
       <input name="confirmPassword" type="password" autoComplete="new-password" minLength={12} maxLength={128} required placeholder="Re-enter your password"/>
     </label>}
      <button className="auth-submit" type="submit" disabled={saving}>{saving?'Please wait…':mode==='signin'?'Sign in':'Create account'}<ArrowRight size={16}/></button>
    </form>
    {error&&<p className="auth-notice auth-error" role="alert">{error}</p>}
    {serviceError&&<p className="auth-notice auth-error" role="alert">{serviceError}</p>}
    {notice&&<p className="auth-notice" role="status">{notice}</p>}
    <p className="auth-security-note"><ShieldCheck size={15}/>{cognitoEnabled?'Cognito handles passwords; the API verifies signed tokens and enforces account roles.':'Local accounts use the backend. Passwords are hashed; account access is role-checked by the API.'}</p>
    <p className="auth-approval-foot">{cognitoEnabled?'Temporary staging skips email verification; use synthetic data only.':'Volunteer signup is open.'} Shelter access requires approval. Forgot your password? Contact your coordinator.</p>
   </div>
   <footer className="auth-footer"><span>Blanket Run · Winter relief, in motion</span><span>{cognitoEnabled?'Temporary staging · synthetic data only':'Cognito integration planned'}</span></footer>
  </section>
 </main>
}
function Coordinator({account,workspace,setWorkspace,summary,lots,pendingLots,requests,tasks,events,accessRequests,loading,setModal,busy,action}:any){const [tab,setTab]=useState('Needs attention'); const [ledger,setLedger]=useState<any>(null)
 const resolveLedger=async()=>{try{setLedger(await api('/ledger/verify'))}catch(e){setLedger({error:String(e)})}}
 if(workspace==='Inventory')return <div className="content"><PageHead eyebrow="COLLECTION CENTRES" title="Verified inventory" text="Every item shown here has been physically checked and logged." action={<button className="primary-btn" onClick={()=>setModal('donation')}><Plus size={16}/> Verify donation</button>}/><div className="inventory-summary"><div><span>Available blankets</span><b>{money(lots.filter((x:Lot)=>x.item==='blankets').reduce((a:number,x:Lot)=>a+x.available,0))}</b><small>across {new Set(lots.map((l:Lot)=>l.centre)).size} collection hubs</small></div><div><span>Available jackets</span><b>{money(lots.filter((x:Lot)=>x.item==='jackets').reduce((a:number,x:Lot)=>a+x.available,0))}</b><small>verified and ready to allocate</small></div><div><span>Reserved stock</span><b>{money(lots.reduce((a:number,x:Lot)=>a+x.reserved,0))}</b><small>held for active deliveries</small></div><button className="ledger-tile" onClick={resolveLedger}><ShieldCheck/><span><b>{ledger?ledger.balanced?'Ledger balanced':'Check needed':'Check stock ledger'}</b><small>{ledger?`${ledger.lots?.length||0} inventory lots checked`:'Run an integrity check'}</small></span><ArrowRight size={16}/></button></div><div className="panel"><PanelHead title="Stock by collection point" subtitle={`${lots.length} verified lots`} /><div className="table-wrap"><table><thead><tr><th>COLLECTION POINT</th><th>ITEM</th><th>CONDITION</th><th>PHYSICAL</th><th>RESERVED</th><th>AVAILABLE</th></tr></thead><tbody>{lots.map((l:Lot)=><tr key={l.id}><td><MapPin size={15}/><strong>{l.centre}</strong></td><td><span className="item-icon">{l.item==='blankets'?'▧':'◈'}</span>{l.item}</td><td><span className="condition"><BadgeCheck size={14}/>{l.condition}</span></td><td>{money(l.physical)}</td><td>{money(l.reserved)}</td><td><b>{money(l.available)}</b></td></tr>)}</tbody></table></div></div>{pendingLots.length>0&&<div className="panel" style={{marginTop:14}}><PanelHead title="Awaiting physical verification" subtitle={`${pendingLots.length} pending lots`}/><div className="table-wrap"><table><thead><tr><th>LOCATION / LOT</th><th>ITEM</th><th>REGISTERED</th><th>STATUS</th><th>ACTION</th></tr></thead><tbody>{pendingLots.map((l:Lot)=><tr key={l.id}><td><MapPin size={15}/><strong>{l.centre}</strong></td><td>{l.item}</td><td>{money(l.physical)}</td><td>{l.status||'PENDING_VERIFICATION'}</td><td><button className="allocate-btn" disabled={busy===`verify-${l.id}`} onClick={()=>action(`verify-${l.id}`,()=>api(`/donations/${l.id}/verify`,{method:'POST',body:JSON.stringify({quantity:l.physical})}))}>{busy===`verify-${l.id}`?'Verifying…':'Verify lot'}</button></td></tr>)}</tbody></table></div></div>}</div>
 if(workspace==='Shelter needs')return <div className="content"><PageHead eyebrow="DEMAND & MATCHING" title="Shelter needs" text="See what neighbours need and what verified supply can meet it." action={<button className="primary-btn" onClick={()=>setModal('request')}><Plus size={16}/> New request</button>}/><div className="request-grid">{requests.map((r:RequestItem)=><RequestCard key={r.id} r={r} lots={lots} busy={busy} action={action}/>)}</div></div>
 if(workspace==='Volunteer pickups')return <div className="content"><PageHead eyebrow="FIELD OPERATIONS" title="Pickup board" text="Track claims, collection and deliveries as they move."/><div className="pickup-grid">{tasks.length?tasks.map((t:Task)=><TaskCard key={t.id} t={t} requests={requests} volunteer={false} busy={busy} action={action}/>):<Empty icon={<Truck/>} title="No pickups waiting" text="New approved allocations appear here."/>}</div></div>
 if(workspace==='Activity log')return <div className="content"><PageHead eyebrow="AUDIT TRAIL" title="Recent activity" text="Inventory and delivery changes recorded as they happen."/><div className="panel"><PanelHead title="Latest events" subtitle="Most recent first"/><EventList events={events}/></div></div>
 if(workspace==='Access requests')return <div className="content"><PageHead eyebrow="PARTNER ONBOARDING" title="Shelter access requests" text="Review shelter accounts before granting access."/><div className="approval-grid">{accessRequests.map((request:Account)=><article className="approval-card" key={request.id}><span className="auth-value-icon"><HeartHandshake size={17}/></span><div><h2>{request.name}</h2><p>{request.email}</p><small>Waiting for coordinator approval</small></div><div className="approval-actions"><button className="quiet-btn" disabled={busy===`reject-${request.id}`} onClick={()=>action(`reject-${request.id}`,()=>api(`/admin/users/${request.id}/reject`,{method:'POST',body:JSON.stringify({})}))}>Reject</button><button className="primary-btn" disabled={busy===`approve-${request.id}`} onClick={()=>action(`approve-${request.id}`,()=>api(`/admin/users/${request.id}/approve`,{method:'POST',body:JSON.stringify({})}))}>Approve account</button></div></article>)}{accessRequests.length===0&&<Empty icon={<ShieldCheck/>} title="No accounts awaiting review" text="New shelter signup requests will appear here."/>}</div></div>
 return <div className="content"><div className="welcome"><div><div className="eyebrow"><span className="eyebrow-line"/> WINTER RESPONSE · DELHI NCR</div><h1>Good morning, {account.name} <span>☀</span></h1><p>Here’s the latest across your winter response.</p></div><button className="quiet-btn" onClick={()=>setModal('donation')}><Plus size={16}/> Log verified donation</button></div><div className="signal"><div className="signal-icon"><Sparkles size={17}/></div><div><b>{summary?.urgent??0} shelter needs are waiting for a match</b><span>{money(summary?.available??0)} verified items are available across collection hubs.</span></div><button onClick={()=>setWorkspace('Shelter needs')}>Review needs <ArrowRight size={15}/></button></div><section className="metrics">{metric('Verified blankets',summary?.blankets??0,'items across collection hubs','▧','sand','','flat')}{metric('Winter jackets',summary?.jackets??0,'items physically checked','♧','sage','','flat')}{metric('Available to allocate',summary?.available??0,'items ready for matching','◈','blue',`${summary?.reserved??0} reserved`,'flat')}{metric('Urgent shelter needs',summary?.urgent??0,'requests need attention','!','amber','','flat')}</section><div className="dashboard-grid"><section className="panel needs-panel"><div className="panel-heading"><div><h2>Action required</h2><p>Make sure no one waits in the cold.</p></div><span className="count-badge">{requests.filter((r:RequestItem)=>r.urgency==='Urgent'||r.urgency==='High').length}</span></div><div className="tabs">{['Needs attention','All requests'].map(t=><button className={tab===t?'active':''} onClick={()=>setTab(t)} key={t}>{t}</button>)}</div><div className="need-list">{requests.filter((r:RequestItem)=>tab==='All requests'||r.urgency==='Urgent'||r.urgency==='High').map((r:RequestItem)=><RequestRow r={r} key={r.id} onClick={()=>setWorkspace('Shelter needs')}/>)}</div><button className="panel-link" onClick={()=>setWorkspace('Shelter needs')}>View all shelter needs <ArrowRight size={15}/></button></section><div className="right-stack"><section className="panel movement"><div className="panel-heading"><div><h2>On the move</h2><p>Live volunteer activity</p></div><span className="pulse-label"><i/> LIVE</span></div><div className="movement-counts"><div><strong>{summary?.availableTasks??0}</strong><span>Available</span></div><i/><div><strong>{summary?.claimedTasks??0}</strong><span>Claimed</span></div><i/><div><strong>{summary?.inTransit??0}</strong><span>In transit</span></div></div>{tasks.slice(0,2).map((t:Task)=><div className="mini-task" key={t.id}><span className="mini-task-icon"><Truck size={16}/></span><div><b>{t.item} · {t.quantity} items</b><span>{t.centre} → {t.shelter}</span></div><span className="status-chip">{t.status.toLowerCase()}</span></div>)}<button className="panel-link" onClick={()=>setWorkspace('Volunteer pickups')}>Open pickup board <ArrowRight size={15}/></button></section><section className="panel recent"><div className="panel-heading"><div><h2>Recent activity</h2><p>Latest verified operations</p></div><Activity size={17}/></div><EventList events={events.slice(0,4)}/></section></div></div><section className="impact-banner"><div className="impact-icon"><HeartHandshake/></div><div><b>Every verified item has a destination.</b><span>Verified stock and shelter requests stay visible through every handoff.</span></div><div className="impact-stats"><span><strong>{String(summary?.activeRequests??0).padStart(2,'0')}</strong> active requests</span><i/><span><strong>{String(summary?.inTransit??0).padStart(2,'0')}</strong> deliveries in transit</span></div></section></div>
}
function metric(title:string,value:number,sub:string,icon:string,color:string,trend:string,dir:string){return <div className="metric-card"><div className={`metric-icon ${color}`}>{icon}</div><div className="metric-content"><span>{title}</span><b>{new Intl.NumberFormat('en-IN').format(value)}</b><small>{sub}</small></div>{trend&&<span className={`metric-trend ${dir}`}>{dir==='up'?<ArrowUpRight size={13}/>:dir==='down'?<ArrowDownRight size={13}/>:null}{trend}</span>}</div>}
function PageHead({eyebrow,title,text,action}:any){return <div className="page-head"><div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{text}</p></div>{action}</div>}
function PanelHead({title,subtitle}:any){return <div className="panel-heading table-panel-head"><div><h2>{title}</h2><p>{subtitle}</p></div></div>}
function RequestRow({r,onClick}:any){return <button className="request-row" onClick={onClick}><span className={`urgency-dot ${r.urgency.toLowerCase()}`}/><div className="request-main"><b>{r.shelter}</b><span>Need {r.quantity-r.accepted} {r.item} · {r.urgency} priority</span></div><div className="request-due"><span>NEEDED BY</span><b>{date(r.needBy)}</b></div><ArrowRight size={16}/></button>}
function RequestCard({r,lots,busy,action,onEdit}:any){
 const [lot,setLot]=useState('')
 const [qty,setQty]=useState('')
 const suitable=lots.filter((l:Lot)=>l.item===r.item&&l.available>0)
 const need=Math.max(0,r.quantity-r.accepted-r.inTransit-r.reserved)
 return <article className="request-card">
  <div className="request-card-top"><span className={`priority ${r.urgency.toLowerCase()}`}><i/>{r.urgency} priority</span><span className="version">v{r.version}</span></div>
  <h2>{r.shelter}</h2><p>Needs {money(r.quantity)} {r.item} by {date(r.needBy)}</p>
  {onEdit&&<button className="edit-request" onClick={()=>onEdit(r)}>Edit request</button>}
  <div className="conservation"><b>Need fulfillment</b><div className="progress"><i style={{width:`${Math.min(100,(r.accepted+r.inTransit+r.reserved)/Math.max(1,r.quantity)*100)}%`}}/></div><div className="conservation-labels"><span><i className="accepted-dot"/>Accepted <b>{r.accepted}</b></span><span><i className="transit-dot"/>In transit <b>{r.inTransit}</b></span><span><i className="reserved-dot"/>Reserved <b>{r.reserved}</b></span><span><i className="unallocated-dot"/>Open <b>{need}</b></span></div></div>
  {need>0&&lots.length>0&&<div className="allocate-form"><select aria-label="Choose stock lot" value={lot} onChange={e=>setLot(e.target.value)}><option value="">Choose verified stock</option>{suitable.map((l:Lot)=><option key={l.id} value={l.id}>{l.centre} · {l.available} available</option>)}</select><input aria-label={`Quantity to allocate to ${r.shelter}`} type="number" min="1" max={need} placeholder={`Up to ${need}`} value={qty} onChange={e=>setQty(e.target.value)}/><button className="allocate-btn" disabled={!lot||!qty||busy==='allocate'} onClick={()=>action('allocate',()=>api(`/requests/${r.id}/allocate`,{method:'POST',body:JSON.stringify({lotId:lot,quantity:Number(qty)})}))}>{busy==='allocate'?'…':'Match & allocate'}</button></div>}
  {r.conflict&&<div className="conflict"><CircleAlert size={15}/><span>Committed delivery exceeds the revised need. Coordinator review required.</span>{!onEdit&&<button className="allocate-btn" disabled={busy==='resolve'} onClick={()=>action('resolve',()=>api(`/requests/${r.id}/resolve`,{method:'POST',body:JSON.stringify({option:'complete'})}))}>Complete revised need</button>}</div>}
 </article>
}
function TaskCard({t,volunteer,busy,action,requests=[],onClaimed}:any){
 const [target,setTarget]=useState('')
 const [issueOpen,setIssueOpen]=useState(false),[issueCategory,setIssueCategory]=useState('DELAY'),[issueDescription,setIssueDescription]=useState('')
 const next:{[key:string]:string}={CLAIMED:'Confirm pickup',PICKED_UP:'Start delivery',IN_TRANSIT:'Confirm arrival'}
 const advance=async()=>action(`task-${t.id}`,()=>api(`/pickups/${t.id}/advance`,{method:'POST'}))
 const cancel=async()=>action(`cancel-${t.id}`,()=>api(`/pickups/${t.id}/cancel`,{method:'POST'}))
 const reportIssue=async(e:any)=>{e.preventDefault();const saved=await action(`issue-${t.id}`,()=>api(`/deliveries/${t.id}/issue`,{method:'POST',body:JSON.stringify({category:issueCategory,description:issueDescription})}));if(saved){setIssueOpen(false);setIssueDescription('')}}
 const compatible=requests.filter((r:RequestItem)=>r.item===t.item&&r.id!==t.requestId)
 return <article className="task-card">
  <div className="task-card-head"><span className={`task-status ${t.status.toLowerCase()}`}><i/>{t.status.replace('_',' ')}</span><span className="task-qty">{t.quantity}<small> items</small></span></div>
  <div className="route"><div className="route-point"><span className="route-dot pickup"/><div><small>PICK UP AT</small><b>{t.centre}</b></div></div><span className="route-line"/><div className="route-point"><span className="route-dot destination"/><div><small>DELIVER TO</small><b>{t.shelter}</b></div></div></div>
  <div className="task-meta"><span><PackageCheck size={15}/>{t.item}</span><span><Clock3 size={15}/>Today · Flexible pickup</span></div>
  {t.issues?.map((issue:any)=><div className="issue-note" key={issue.id}><CircleAlert size={15}/><span><b>{issue.category.toLowerCase().replaceAll('_',' ')}</b> · {issue.description}</span></div>)}
  {t.status==='AVAILABLE'?<button className="primary-btn full" disabled={busy===`task-${t.id}`} onClick={async()=>{const claimed=await action(`task-${t.id}`,()=>api(`/pickups/${t.id}/claim`,{method:'POST'}));if(claimed&&volunteer)onClaimed?.()}}><HeartHandshake size={16}/>{busy===`task-${t.id}`?'Claiming…':'Claim this pickup'}</button>:next[t.status]?<button className="primary-btn full" disabled={busy===`task-${t.id}`} onClick={advance}><Check size={16}/>{next[t.status]}</button>:null}
  {volunteer&&t.status==='CLAIMED'&&<button className="quiet-btn full" disabled={busy===`cancel-${t.id}`} onClick={cancel}>Cancel claimed pickup</button>}
  {volunteer&&['CLAIMED','PICKED_UP','IN_TRANSIT'].includes(t.status)&&<button className="quiet-btn full" onClick={()=>setIssueOpen(!issueOpen)}>{issueOpen?'Cancel report':'Report an issue'}</button>}
  {issueOpen&&<form className="issue-report" onSubmit={reportIssue}>
   <label>Issue type<select aria-label="Issue type" value={issueCategory} onChange={e=>setIssueCategory(e.target.value)}><option value="DELAY">Delay</option><option value="MISSING_ITEMS">Missing items</option><option value="DAMAGE">Damaged goods</option><option value="WRONG_DESTINATION">Wrong destination</option><option value="OTHER">Other</option></select></label>
   <label>What happened?<textarea aria-label="Issue description" maxLength={500} required value={issueDescription} onChange={e=>setIssueDescription(e.target.value)} placeholder="Keep this operational; don't include recipient personal details."/></label>
   <button className="allocate-btn" disabled={busy===`issue-${t.id}`||!issueDescription.trim()}>{busy===`issue-${t.id}`?'Sending…':'Send report'}</button>
  </form>}
  {!volunteer&&t.status==='AVAILABLE'&&<button className="quiet-btn full" disabled={busy===`cancel-${t.id}`} onClick={cancel}>Cancel pickup</button>}
  {!volunteer&&t.status==='IN_TRANSIT'&&<div className="allocate-form">
   <select aria-label="Redirect to shelter request" value={target} onChange={e=>setTarget(e.target.value)}><option value="">Redirect to compatible request</option>{compatible.map((r:RequestItem)=><option value={r.id} key={r.id}>{r.shelter} · {r.quantity} {r.item}</option>)}</select>
   <button className="allocate-btn" disabled={!target} onClick={()=>action(`redirect-${t.id}`,()=>api(`/deliveries/${t.id}/redirect`,{method:'POST',body:JSON.stringify({requestId:target})}))}>Redirect</button>
   <button className="quiet-btn" onClick={()=>action(`return-${t.id}`,()=>api(`/deliveries/${t.id}/return`,{method:'POST'}))}>Start return</button>
  </div>}
 </article>
}
function VolunteerWorkspace({workspace,setWorkspace,tasks,loading,busy,action}:any){
 const visibleTasks=tasks.filter((t:Task)=>workspace==='My route'?t.status!=='AVAILABLE':true)
 return <div className="content volunteer-content">
  <div className="volunteer-welcome"><div><span className="volunteer-kicker"><span/> WINTER RESPONSE · FIELD TEAM</span><h1>Your good today<br/><em>changes someone's night.</em></h1><p>Each pickup brings a little more warmth home.</p></div><div className="volunteer-art"><div className="sun-disc"/><div className="hill hill-back"/><div className="hill hill-front"/><span className="art-snow s1">✳</span><span className="art-snow s2">✳</span><span className="art-home">⌂</span></div></div>
  <div className="volunteer-summary"><div><span>YOUR PICKUPS</span><b>{tasks.filter((t:Task)=>t.status!=='AVAILABLE').length.toString().padStart(2,'0')}</b></div><i/><div><span>OPEN NEARBY</span><b>{tasks.filter((t:Task)=>t.status==='AVAILABLE').length.toString().padStart(2,'0')}</b></div><button onClick={()=>setWorkspace(workspace==='My route'?'Available pickups':'My route')}>{workspace==='My route'?'Browse pickups':'View my route'} <ArrowRight size={15}/></button></div>
  <div className="section-title"><div><div className="eyebrow">{workspace==='My route'?'YOUR COMMITMENTS':'READY WHEN YOU ARE'}</div><h2>{workspace==='My route'?'Your route':'Available pickups'}</h2></div><span className="mobile-tip"><MapPin size={14}/> Delhi NCR</span></div>
  <div className="pickup-grid">{loading?<div className="loading-card">Loading your pickups…</div>:visibleTasks.map((t:Task)=><TaskCard key={t.id} t={t} volunteer busy={busy} action={action} onClaimed={()=>setWorkspace('My route')}/>)}{!loading&&visibleTasks.length===0&&<Empty icon={<Truck/>} title="Nothing on your route yet" text="Pickups ready for volunteers will show here."/>}</div>
  <div className="account-note"><ShieldCheck size={16}/><span><b>Account protected</b> · Pickup actions are tied to your signed-in account.</span></div>
 </div>
}
function DeliveredCard({task,busy,action}:any){
 const [quantity,setQuantity]=useState(task.quantity)
 return <article className="request-card"><div className="request-card-top"><span className="priority normal"><i/>Arrived</span></div><h2>{task.quantity} {task.item}</h2><p>Collected from {task.centre}</p><label className="confirmed-quantity">Actual quantity received<input type="number" min="0" max={task.quantity} value={quantity} onChange={e=>setQuantity(Number(e.target.value))}/></label><button className="primary-btn" disabled={busy===`confirm-${task.id}`} onClick={()=>action(`confirm-${task.id}`,()=>api(`/deliveries/${task.id}/confirm`,{method:'POST',body:JSON.stringify({quantity})}))}><Check size={16}/>{busy===`confirm-${task.id}`?'Confirming…':'Confirm receipt'}</button></article>
}
function ShelterWorkspace({account,workspace,requests,pending,loading,busy,action,setModal,setEditing}:any){
 const hero=<div className="shelter-hero"><div><div className="eyebrow">SHELTER PARTNER · DELHI</div><h1>Good to see you,<br/><em>{account.name}.</em></h1><p>Here's the progress on your winter requests.</p></div><div className="shelter-ornament"><HeartHandshake size={52}/><span>Warmth<br/>travels here</span></div></div>
 const requestSection=<><div className="section-title"><div><div className="eyebrow">YOUR SUPPLY REQUESTS</div><h2>Request progress</h2></div><button className="primary-btn" onClick={()=>setModal('request')}><Plus size={16}/> New request</button></div><div className="shelter-list">{loading?<div className="loading-card">Loading your requests…</div>:requests.map((r:RequestItem)=><RequestCard key={r.id} r={r} lots={[]} busy="" action={()=>{}} onEdit={(request:RequestItem)=>{setEditing(request);setModal('edit')}}/>)}{!loading&&requests.length===0&&<Empty icon={<HeartHandshake/>} title="No active requests" text="Create a request and coordinators can match available supplies."/>}</div></>
 return <div className="content shelter-content">{hero}{workspace==='My requests'?requestSection:<><div className="section-title"><div><div className="eyebrow">ARRIVED SUPPLY</div><h2>Confirm deliveries</h2></div></div><div className="shelter-list">{loading?<div className="loading-card">Loading deliveries…</div>:pending.map((t:Task)=><DeliveredCard key={t.id} task={t} busy={busy} action={action}/>)}{!loading&&pending.length===0&&<Empty icon={<PackageCheck/>} title="No deliveries awaiting confirmation" text="Arrived deliveries will appear here for receipt confirmation."/>}</div>{requestSection}</>}<div className="shelter-help"><HeartHandshake size={21}/><div><b>Need help with an active delivery?</b><span>Your coordinator can update quantities and reroute supplies safely.</span></div></div></div>
}
function EventList({events}:any){const icon=(typ:string)=>typ?.includes('CLAIM')?<Users size={15}/>:typ?.includes('DONATION')?<PackageCheck size={15}/>:typ?.includes('REQUEST')?<HeartHandshake size={15}/>:<Truck size={15}/>;return <div className="event-list">{events.map((e:any)=><div className="event" key={e.id}><span className="event-icon">{icon(e.type)}</span><div><b>{(e.type||'Operation').toLowerCase().replaceAll('_',' ')}</b><span>{e.quantity?`${e.quantity} items · `:''}{e.entityId}</span></div><time>{new Date(e.at).toLocaleTimeString('en-IN',{hour:'2-digit',minute:'2-digit'})}</time></div>)}{events.length===0&&<div className="empty-inline">Your verified activity will appear here.</div>}</div>}
function Empty({icon,title,text}:any){return <div className="empty-state"><span>{icon}</span><b>{title}</b><p>{text}</p></div>}
function AIRequestAssistant(){
 const [text,setText]=useState('')
 const [result,setResult]=useState<any>(null)
 const [error,setError]=useState('')
 const [loading,setLoading]=useState(false)
 const parse=async()=>{
  setLoading(true);setError('')
  try{
   const parsed=await api<any>('/ai/parse-request',{method:'POST',body:JSON.stringify({text})})
   setResult(parsed)
   const form=document.querySelector<HTMLFormElement>('form.modal')
   const first=parsed.items?.[0]
   if(form&&first){
    const item=form.elements.namedItem('item') as HTMLSelectElement|null
    const quantity=form.elements.namedItem('quantity') as HTMLInputElement|null
    const urgency=form.elements.namedItem('urgency') as HTMLSelectElement|null
    if(item&&first.itemType)item.value=first.itemType==='JACKET'?'jackets':'blankets'
    if(quantity&&first.quantity)quantity.value=String(first.quantity)
    if(urgency&&parsed.prioritySuggestion==='URGENT')urgency.value='Urgent'
   }
  }catch(e){setError(e instanceof Error?e.message:'Could not parse request')}
  finally{setLoading(false)}
 }
 return <div className="ai-assistant"><div><Sparkles size={15}/><b>Draft with request assistant</b></div><textarea value={text} onChange={e=>setText(e.target.value)} placeholder="e.g. We urgently need 40 blankets and 20 jackets by tomorrow."/><button type="button" className="quiet-btn" disabled={!text.trim()||loading} onClick={parse}>{loading?'Parsing…':'Preview extracted fields'}</button>{error&&<span className="form-error">{error}</span>} {result&&<small>Preview: {result.items?.map((i:any)=>`${i.quantity||'unclear'} ${i.itemType}`).join(', ')||'No items detected'} · {result.prioritySuggestion}. Review and edit the form before submitting.</small>}</div>
}
function Modal({kind,account,onClose,onSaved}:any){
 const [saving,setSaving]=useState(false),[error,setError]=useState('')
 const submit=async(e:any)=>{
  e.preventDefault();setSaving(true);setError('')
  const f=new FormData(e.currentTarget)
  try{
   const body=kind==='donation'
    ?{item:f.get('item'),quantity:Number(f.get('quantity')),centre:f.get('centre'),condition:f.get('condition')}
    :{item:f.get('item'),quantity:Number(f.get('quantity')),urgency:f.get('urgency'),needBy:f.get('needBy'),shelter:f.get('shelter')}
   if(kind==='donation'){
    const registered=await api<any>('/donations/register',{method:'POST',body:JSON.stringify(body)})
    await api(`/donations/${registered.id}/verify`,{method:'POST',body:JSON.stringify({quantity:body.quantity})})
   }else await api('/requests',{method:'POST',body:JSON.stringify(body)})
   await onSaved()
  }catch(e){setError(e instanceof Error?e.message:'Could not save');setSaving(false)}
 }
 return <div className="modal-backdrop" onMouseDown={e=>{if(e.target===e.currentTarget)onClose()}}>
  <form className="modal" role="dialog" aria-modal="true" aria-labelledby="modal-heading" onSubmit={submit}>
   <button className="modal-close" type="button" aria-label="Close dialog" autoFocus onClick={onClose}><X size={18}/></button>
   <div className="modal-symbol">{kind==='donation'?<PackageCheck/>:<HeartHandshake/>}</div>
   <div className="eyebrow">{kind==='donation'?'PHYSICAL VERIFICATION':'SHELTER PARTNER'}</div>
   <h2 id="modal-heading">{kind==='donation'?'Verify received stock':'Request winter supplies'}</h2>
   <p>{kind==='donation'?'Only physically checked items enter available inventory.':'Share your current need with the coordinator team.'}</p>
   {kind==='request'?<AIRequestAssistant/>:null}
   {kind==='donation'
    ?<label>Collection centre<select name="centre"><option>Northside Collection Hub</option><option>Riverside Community Hall</option></select></label>
    :<label>Shelter name<input name="shelter" required defaultValue={account.role==='shelter'?account.name:''} readOnly={account.role==='shelter'} placeholder="Shelter name"/></label>}
   <div className="form-row">
    <label>Item type<select name="item"><option value="blankets">Blankets</option><option value="jackets">Winter jackets</option></select></label>
    <label>Quantity<input name="quantity" type="number" min="1" required placeholder="e.g. 30"/></label>
   </div>
   {kind==='donation'
    ?<label>Condition<select name="condition"><option>Excellent</option><option>Good</option><option>Usable</option></select></label>
    :<>
      <div className="form-row">
       <label>Priority<select name="urgency"><option>Urgent</option><option>High</option><option>Normal</option></select></label>
       <label>Needed by<input name="needBy" type="date"/></label>
      </div>
      <div className="form-hint"><Sparkles size={15}/> You can add details to your request after submitting.</div>
     </>}
   {error&&<div className="form-error" role="alert"><CircleAlert size={15}/>{error}</div>}
   <button className="primary-btn full modal-submit" disabled={saving}>{saving?'Saving…':kind==='donation'?'Confirm physical verification':'Submit supply request'} <ArrowRight size={16}/></button>
   <small className="modal-note">Changes are saved to the local authenticated API.</small>
  </form>
 </div>
}

function RequestEditModal({request,onClose,onSaved}:any){
 const [saving,setSaving]=useState(false),[error,setError]=useState('')
 if(!request)return null
 const submit=async(e:any)=>{
  e.preventDefault();setSaving(true);setError('')
  const f=new FormData(e.currentTarget)
  try{
   await api(`/requests/${request.id}`,{method:'PATCH',body:JSON.stringify({expectedVersion:request.version,quantity:Number(f.get('quantity')),urgency:f.get('urgency'),needBy:f.get('needBy')})})
   await onSaved()
  }catch(e){setError(e instanceof Error?e.message:'Could not update request');setSaving(false)}
 }
 return <div className="modal-backdrop" onMouseDown={e=>{if(e.target===e.currentTarget)onClose()}}>
  <form className="modal" role="dialog" aria-modal="true" aria-labelledby="request-edit-heading" onSubmit={submit}>
   <button className="modal-close" type="button" aria-label="Close dialog" autoFocus onClick={onClose}><X size={18}/></button>
   <div className="modal-symbol"><HeartHandshake/></div>
   <div className="eyebrow">REQUEST REVISION · VERSION {request.version}</div>
   <h2 id="request-edit-heading">Update your need</h2>
   <p>In-transit or accepted goods stay committed. A conflict is raised if they exceed your revised need.</p>
   <label>Item type<input disabled value={request.item}/></label>
   <div className="form-row">
    <label>Quantity<input name="quantity" type="number" min="1" required defaultValue={request.quantity}/></label>
    <label>Priority<select name="urgency" defaultValue={request.urgency}><option>Urgent</option><option>High</option><option>Normal</option></select></label>
   </div>
   <label>Needed by<input name="needBy" type="date" defaultValue={request.needBy}/></label>
   {error&&<div className="form-error" role="alert"><CircleAlert size={15}/>{error}</div>}
   <button className="primary-btn full modal-submit" disabled={saving}>{saving?'Saving…':'Save revised request'} <ArrowRight size={16}/></button>
   <small className="modal-demo">Updates require the request version shown above.</small>
  </form>
 </div>
}


