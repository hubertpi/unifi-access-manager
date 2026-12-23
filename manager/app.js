'use strict'
const $ = id => document.getElementById(id)
const text = (id,value) => { $(id).textContent = value }
const say = value => text('notice',value)
const fallback=id=>id?'UniFi ID '+id+' (do not use for UKG)':'UKG number unavailable. Verify at the clock.'
const badgeLabel=(u,id)=>u.ukg?.[id]?'UKG '+u.ukg[id]:fallback(id)
const badgeList=u=>u.badges.map(id=>badgeLabel(u,id)).join(', ')
function showUKG(parent,{ukg:number,display}){
 const line=document.createElement('div')
 line.className='ukg'
 if(!number)line.textContent=fallback(display)
 else{
  const value=document.createElement('strong'),copy=document.createElement('button')
  value.textContent=number
  copy.type='button';copy.textContent='Copy'
  copy.onclick=async()=>{
   try{await navigator.clipboard.writeText(number);copy.textContent='Copied'}
   catch{
    const range=document.createRange()
    range.selectNodeContents(value)
    const sel=window.getSelection();sel.removeAllRanges();sel.addRange(range)
    copy.textContent='Selected · Copy manually'
   }
  }
  line.append('UKG badge number',value,copy)
 }
 parent.append(line)
}
let nextUKG, nextPrint
const paths = {home:'', signup:'#new-employee', people:'#badge-change', termination:'#termination', prefs:'#settings', rehire:'#employee-rehire'}
const titles = {home:'Employee badges', signup:'New Employee', people:'Employee Badge Change', termination:'Employee Termination', prefs:'Settings', rehire:'Employee Rehire'}
let view, setup, pref='', selected=null, job=null, saving=false, revision=0, debounce, nextMessage=''
const identify = u => u.name+(u.num?' · #'+u.num:'')
const readonly = () => !setup || setup.readonly
const available = () => !readonly() && setup.readers.some(r=>r.id===pref && r.online===true)

async function api(op,fields={}) {
 const res=await fetch('api',{method:'POST',headers:{'Content-Type':'application/json','X-Access-Manager':'1'},
   body:JSON.stringify({...fields,op}),cache:'no-store'})
 if(res.status===401){location.replace('/');throw Error('Session expired.')}
 const result=await res.json()
 if(!res.ok)throw Error(result.error||'Request failed. Check Home Assistant.')
 return result.data
}
function roleOptions(id){
 const sel=$(id),old=sel.value
 sel.replaceChildren(new Option('Select a role',''))
 for(const r of setup.roles)sel.add(new Option(r.name+' ('+r.count+')',r.id))
 sel.value=setup.roles.some(r=>r.id===old)?old:''
}
function refresh(){
 const full=[$('first').value.trim(),$('last').value.trim()].join(' ').trim()
 for(const [id,label,size] of [['person',full||'First Last',30],['printed',$('number').value.trim(),12.2]]){
  const t=$(id);t.textContent=label;t.setAttribute('font-size',size)
  const width=t.getComputedTextLength()
  const limit=id==='person'?190:194
  if(width>limit)t.setAttribute('font-size',size*limit/width)
 }
 text('state',!setup?'Connecting to UniFi…':readonly()?'Read-only mode':available()?'Employee registration completes when a badge is assigned.':'Choose an online reader in Settings.')
 $('testBadge').disabled=!setup?.readers.some(r=>r.id===pref && r.online===true)
 $('scan').disabled=!available()
 $('save').disabled=!setup
 $('activate').disabled=!available()||!$('nextRole').value
}
async function connect(){
 const pill=document.querySelector('.pill')
 try{
  setup=await api('setup')
  pill.textContent=readonly()?'UniFi · Read only':'UniFi · Live'
  roleOptions('role')
  const sel=$('default')
  sel.replaceChildren(new Option('Select a reader',''))
  for(const r of setup.readers)sel.add(new Option(r.name+' · '+r.model+' · '+r.id+(r.online===true?'':' (offline or unknown)'),r.id))
  try{pref=localStorage.getItem('uam.reader.'+setup.site)||''}catch{}
  if(setup.station){
   pref=setup.station
   $('logout').hidden=false
   $('logout').onclick=async()=>{try{await api('logout');location.replace('/')}catch(e){say(e.message)}}
   setTimeout(()=>location.replace('/'),300000)
   window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()})
  }
  sel.value=pref
 }catch(e){setup=null;pill.textContent='Disconnected';say(e.message+' Reload to reconnect.')}
 refresh()
}
$('save').onclick=async()=>{
 if(!$('default').value)return say('Select a desk reader.')
 if(setup.station){
  try{await api('reader',{reader:$('default').value})}catch(e){return say(e.message)}
 }
 pref=$('default').value
 try{localStorage.setItem('uam.reader.'+setup.site,pref);say('Default reader saved.')}
 catch{say('Browser storage unavailable. Reader set for this tab.')}
 refresh()
}
function route(){
 if(saving)return
 stopScan()
 for(const dialog of document.querySelectorAll('dialog[open]'))dialog.close()
 selected=null
 view=Object.keys(paths).find(k=>paths[k]===location.hash)||'home'
 const page=['termination','rehire'].includes(view)?'people':view
 for(const id of ['home','people','signup','prefs'])$(id).hidden=id!==page
 $('settings').classList.toggle('on',['prefs','rehire'].includes(view))
 $('back').classList.toggle('on',view==='home')
 $('default').value=pref
 $('search').value=''
 $('search').placeholder='Search '+(view==='rehire'?'inactive ':'')+'employees by name or employee number'
 if(view==='home')$('signup').reset()
 text('heading',titles[view])
 document.title=titles[view]+' · UniFi Access Manager'
 say(nextMessage);nextMessage=''
 if(nextUKG!==undefined)showUKG($('notice'),nextUKG)
 nextUKG=undefined
 if(nextPrint){
  const {uid,kind}=nextPrint
  $('notice').append(printButton(uid,'Print badge',kind))
  nextPrint=undefined
 }
 text('err','')
 search()
 refresh()
 window.scrollTo(0,0)
 if(page==='people')$('search').focus()
}
function navigate(id){
 if(saving||id===view)return
 const depth=history.state?.depth||0
 if(id==='home'&&depth)return history.go(-depth)
 if(id==='prefs'&&view==='rehire'&&history.state?.fromSettings)return history.back()
 if(id==='home'||(id==='prefs'&&view!=='home'))history.replaceState({depth:id==='home'?0:depth},'',location.pathname+location.search+paths[id])
 else history.pushState({depth:depth+1,fromSettings:view==='prefs'},'',paths[id])
 route()
}
for(const [id,page] of Object.entries({brand:'home',back:'home',new:'signup',directory:'people',termination:'termination',settings:'prefs',rehireLink:'rehire',cancelPrefs:'home',abandon:'home'})){
 $(id).onclick=e=>{e.preventDefault();navigate(page)}
}
window.onpopstate=route
window.onpagehide=()=>{if(!saving)stopScan()}
$('signup').oninput=refresh
$('signup').onsubmit=e=>{
 e.preventDefault()
 start({action:'new',first:$('first').value.trim(),last:$('last').value.trim(),num:$('number').value.trim(),role:$('role').value},
       $('person').textContent+' · '+$('role').selectedOptions[0].text,'Create employee')
}
function search(){
 const rev=++revision, q=$('search').value.trim()
 clearTimeout(debounce)
 $('list').replaceChildren();text('match','')
 if(!q)return
 text('match','Searching…')
 debounce=setTimeout(async()=>{
  try{
   const results=await api('search',{query:q,rehire:view==='rehire'})
   if(rev!==revision)return
   text('match',results.length===30?'Showing up to 30 matches. Refine your search.':results.length?results.length+' match'+(results.length===1?'':'es'):'No matching employees.')
   for(const u of results){
    const row=document.createElement('article'),box=document.createElement('div'),title=document.createElement('strong'),line=document.createElement('p'),button=document.createElement('button')
    row.className='row';title.textContent=identify(u)
    line.textContent=(view==='rehire'?'Inactive · ':'')+(u.badges.length?badgeList(u):'No badge')
    button.textContent=view==='rehire'?'Rehire':view==='termination'?'Review termination':'Replace badge'
    button.disabled=readonly()||(view==='people'&&!u.badges.length)
    button.onclick=()=>review(u)
    box.append(title,line)
    const controls=document.createElement('div')
    controls.className='row'
    if(view==='people')controls.append(printButton(u.id,'Reprint badge'))
    controls.append(button)
    row.append(box,controls);$('list').append(row)
   }
  }catch(e){if(rev===revision)text('match',e.message)}
 },240)
}
$('search').oninput=()=>{say('');search()}
function review(u){
 selected=u
 if(view==='termination'){
  text('who',identify(u))
  text('impact','Deactivate this employee and keep the record.'+(u.badges.length?' Unassign and permanently delete these badges: '+badgeList(u)+'.':' No NFC badges are assigned.'))
  $('confirmEnd').showModal()
 }else if(!available())say('Select an online reader in Settings.')
 else if(view==='rehire'){
  if(u.badges.length)return say('Resolve remaining badges in UniFi before rehire.')
  text('returnName',identify(u));text('former','Inactive employee')
  roleOptions('nextRole');$('nextRole').value=''
  text('newCard','Scan a new badge before reactivation.')
  refresh();$('returning').showModal()
 }else{
  text('employee',identify(u))
  $('old').replaceChildren(...u.badges.map(b=>new Option(badgeLabel(u,b),b)))
  if(u.badges.length>1)$('old').selectedIndex=-1
  $('replace').disabled=!$('old').value
  $('choose').showModal()
 }
}
const ref=()=>({id:selected.id,rev:selected.rev})
$('old').onchange=()=>{$('replace').disabled=!$('old').value}
$('nextRole').onchange=refresh
$('closeChoice').onclick=()=>$('choose').close()
$('keep').onclick=()=>$('confirmEnd').close()
$('discard').onclick=()=>$('returning').close()
$('replace').onclick=()=>start({...ref(),action:'replace',old:$('old').value,kind:selected.kind},identify(selected)+' · Assign a new badge and permanently delete '+badgeLabel(selected,$('old').value)+'.','Replace badge')
$('activate').onclick=()=>start({...ref(),action:'rehire',role:$('nextRole').value},identify(selected)+' · Replace existing roles with '+$('nextRole').selectedOptions[0].text+'.','Reactivate employee')
function release(id){
 if(id)api('cancel',{job:id}).catch(()=>{})
}
function stopScan(){
 const previous=job;job=null
 if(previous)release(previous.id)
 $('tap').close();$('ukgScan').replaceChildren()
}
$('cancel').onclick=stopScan
$('tap').oncancel=e=>{e.preventDefault();if(!saving)stopScan()}
$('confirmEnd').oncancel=e=>{if(saving)e.preventDefault()}
async function start(fields,summary,label){
 const testing=fields.action==='testBadge'
 if((testing?!setup?.readers.some(r=>r.id===pref && r.online===true):!available())||job||saving)return
 $('commit').hidden=testing
 text('cancel','Cancel')
 const current=job={kind:fields.kind}
 $('ukgScan').replaceChildren();text('task',testing?'Test badge':'Scan new badge');text('info',summary);text('commit',label)
 text('warning','');text('ready','Starting reader…')
 $('commit').disabled=true;$('tap').showModal()
 try{
  current.id=await api('start',{...fields,reader:pref})
  if(job!==current)return release(current.id)
  text('ready',testing?'Hold the badge against the reader.':'Hold the new badge against the reader.')
  while(job===current){
   await new Promise(done=>setTimeout(done,900))
   if(job!==current)return
   const display=await api('poll',{job:current.id})
   if(job!==current)return
   if(display && testing){
    text('ready',display.testResult)
    if(display.ukg)showUKG($('ukgScan'),display)
    text('cancel','Close')
    current.id=null
    return
   }
   if(display){
    current.scan=display
    text('ready','Badge scanned. Confirm within 90 seconds.')
    showUKG($('ukgScan'),display)
    $('commit').disabled=false
    return
   }
  }
 }catch(e){
  if(job===current){release(current.id);text('ready','Scan stopped');text('warning',e.message)}
 }
}
async function save(op,fields){
 if(saving)return
 saving=true
 for(const id of ['commit','end','cancel','keep'])$(id).disabled=true
 text(op==='commit'?'ready':'impact','Saving in UniFi…')
 try{
  const result=await api(op,{...fields,receipt:true})
  nextMessage=result.message||result
  if(op==='commit'){nextUKG=job.scan;nextPrint={uid:result.id,kind:job.kind}}
 }
 catch(e){nextMessage=e.message+' Verify the record in UniFi before retrying.'}
 finally{
  job=null;saving=false
  for(const id of ['end','cancel','keep'])$(id).disabled=false
  if(op==='commit'&&view==='signup'&&nextMessage.startsWith('Employee created')&&location.hash===paths.signup){
   $('signup').reset();$('tap').close();navigate('home')
  }else route()
  connect()
 }
}
$('commit').onclick=()=>save('commit',{job:job.id})
$('end').onclick=()=>save('terminate',{...ref(),confirm:true})

let stockUser,ticketKind,proofKey,proofRevision=0,printing=false
const ticket=$('ticket')
function printButton(uid,label,kind='employee'){
 const b=document.createElement('button')
 b.type='button'; b.textContent=label
 b.onclick=()=>openPrint(kind,uid)
 return b
}
function resetProof(){
 proofKey=null
 stockUser=null
 text('stockState','')
 $('stockReplace').hidden=true
 $('proofImage').hidden=true
 $('proofImage').removeAttribute('src')
 $('printOne').disabled=true
 return ++proofRevision
}
async function openPrint(kind,uid){
 if(printing)return say('A card is already printing.')
 ticketKind=kind
 const rev=resetProof(), employee=kind==='employee'
 text('ticketTitle',employee?'Employee badge':kind==='visitor'?'Visitor badge':'Contractor badge')
 $('stockLabel').hidden=employee
 $('stock').replaceChildren(new Option('Select a badge',''))
 $('stock').disabled=false
 ticket.showModal()
 if(employee)return previewPrint(uid)
 text('printerState','Loading badge numbers…')
 try{
  const rows=await api('stock',{kind})
  if(rev!==proofRevision)return
  for(const row of rows)$('stock').add(new Option(row.code,row.id))
  if(uid && rows.some(r=>r.id===uid)){
   $('stock').value=uid
   return previewPrint(uid)
  }
  text('printerState',rows.length?'Select a number to preview.':'No numbered badges found in this role.')
 }catch(e){if(rev===proofRevision)text('printerState',e.message)}
}
async function previewPrint(id){
 const rev=resetProof()
 if(!id)return text('printerState','Select a number to preview.')
 text('printerState','Preparing print preview…')
 try{
  if(ticketKind!=='employee'){
   const u=await api('stockInfo',{kind:ticketKind,id})
   if(rev!==proofRevision)return
   stockUser=u
   text('stockState',(u.active?'Active':'Inactive')+' · '+(u.badges.length?badgeList(u):'No assigned card')+
    (!available()&&!readonly()?' · Choose an online desk reader in Settings.':''))
   $('stockReplace').hidden=false
   text('stockReplace',u.badges.length?'Replace badge':'Activate badge')
   $('stockReplace').disabled=!available()
  }
  const result=await api('proof',{kind:ticketKind,id})
  if(rev!==proofRevision)return
  const image=$('proofImage')
  image.src=result.image
  await image.decode()
  if(rev!==proofRevision)return
  image.hidden=false
  proofKey=result.key
  text('printerState',result.issue||'Zebra ZC100 · One single-sided card')
  $('printOne').disabled=!!result.issue
 }catch(e){if(rev===proofRevision)text('printerState',e.message)}
}
$('testBadge').onclick=()=>start({action:'testBadge'},'Scan any UniFi badge to check its owner and status.','')
$('contractorPrint').onclick=()=>openPrint('contractor')
$('visitorPrint').onclick=()=>openPrint('visitor')
$('stockReplace').onclick=()=>{
 if(!stockUser||printing||!available())return
 if(stockUser.badges.length)return review(stockUser)
 const {id,rev,kind,name}=stockUser
 start({id,rev,kind,action:'assignTemporary'},'Assign the scanned card to '+name+'.','Activate badge')
}
$('stock').onchange=()=>previewPrint($('stock').value)
$('printClose').onclick=()=>ticket.close()
ticket.onclose=()=>resetProof()
$('printOne').onclick=async()=>{
 if(printing||!proofKey)return
 const key=proofKey
 proofKey=null;printing=true
 $('stockReplace').disabled=$('stock').disabled=$('printOne').disabled=true
 const report=msg=>ticket.open?text('printerState',msg):say(msg)
 report('Sending one card…')
 try{
  const result=await api('print',{key,confirm:true})
  while(true){
   await new Promise(resolve=>setTimeout(resolve,1800))
   const status=await api('printStatus',{job:result.job})
   report(status.message)
   if(status.done)return
  }
 }catch(e){report(e.message+' Check the printer before retrying.')}
 finally{printing=false;$('stock').disabled=false;$('stockReplace').disabled=!available()||!stockUser}
}
route()
connect()
