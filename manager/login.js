'use strict'
const el=id=>document.getElementById(id)
const button=el('action'), code=el('code')
let state={}, key=null
const reader=el("reader"),again=el("again")
async function api(op,fields={}){
 const res=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json','X-Access-Manager':'1'},body:JSON.stringify({op,...fields})})
 const result=await res.json()
 if(!res.ok)throw Error(result.error||'Request failed.')
 return result.data
}
function render(next=state){
 state=next
 const stage=state.stage
 const scanning=stage==='login' && !!key
 el('panel').classList.toggle('scanning',scanning)
 el('title').textContent=scanning?'Scan your badge':'Workstation locked'
 code.hidden=again.hidden=stage!=='verify'
 reader.hidden=stage!=='reader'
 button.hidden=false
 button.disabled=again.disabled=false
 const labels={
  request:['Request Setup Code','Set up this browser to use a desk reader.'],
  verify:['Verify Code','Enter the five-digit code from the add-on log for workstation '+state.ref+'. It expires in five minutes.'],
  reader:['Pair Workstation','Choose your desk reader. Pairing disconnects its previous browser.'],
  login:key?['Cancel','Hold your employee badge against the reader.']:['Sign in','Use your employee badge to sign in.']
 }
 const [label,hint]=labels[stage]
 button.textContent=label
 el('hint').textContent=hint
 if(stage==='verify')code.focus()
 if(stage==='reader'){
  reader.replaceChildren(new Option('Choose an online reader',''))
  for(const r of state.readers)reader.add(new Option(r.name+' · '+r.model,r.id))
  if(!state.readers.length)el('hint').textContent='No online readers. Check the reader and reload.'
 }
}
function error(e){el('message').textContent=e.message}
async function refresh(){
 try{render(await api('paired'))}
 catch(e){error(e);button.disabled=again.disabled=false}
}
refresh()
code.onkeydown=e=>{if(e.key==='Enter')button.click()}
again.onclick=()=>run('request')
button.onclick=()=>run(state.stage)
async function run(stage){
 button.disabled=again.disabled=true
 el('message').textContent=''
 try{
  if(stage==='request'){
   code.value=''
   return render(await api('issue'))
  }
  if(stage==='verify'){
   if(!/^[0-9]{5}$/.test(code.value))throw Error('Enter five digits.')
   const value=code.value
   code.value=''
   return render(await api('verify',{code:value}))
  }
  if(stage==='reader'){
   if(!reader.value)throw Error('Choose a reader.')
   await api('pair',{reader:reader.value})
   return refresh()
  }
  if(key){
   const old=key
   key=null
   await api('stop',{key:old})
   return render()
  }
  const current=key=await api('signin')
  render()
  while(key===current){
   await new Promise(resolve=>setTimeout(resolve,900))
   if(key!==current)return
   let signedIn
   try{signedIn=await api('check',{key:current})}
   catch(e){if(key!==current)return;throw e}
   if(key!==current)return
   if(signedIn){location.replace('/');return}
  }
 }catch(e){key=null;render();error(e);await refresh()}
}
