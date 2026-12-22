'use strict'
const el=id=>document.getElementById(id)
const button=el('action'), code=el('code')
let state={}, key=null
const change=el('change')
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
 const switching=stage==='switch'
 const scanning=!!key
 el('panel').classList.toggle('scanning',scanning)
 el('title').textContent=scanning?'Scan your badge':'Workstation locked'
 code.hidden=again.hidden=stage!=='verify'
 reader.hidden=scanning||(!switching&&stage!=='reader')
 change.hidden=scanning||(!switching&&stage!=='login')
 change.textContent=switching?'Back to sign in':'Change desk reader'
 change.disabled=false
 button.hidden=false
 button.disabled=again.disabled=false
 const labels={
  request:['Request Setup Code','Set up this browser to use a desk reader.'],
  verify:['Verify Code','Enter the five-digit code from the add-on log for workstation '+state.ref+'. It expires in five minutes.'],
  reader:['Pair Workstation','Choose your desk reader. Pairing disconnects its previous browser.'],
  switch:key?['Cancel','Scan your Access Manager badge on the new reader.']:['Scan badge and switch','Choose an unpaired reader. Your current reader stays saved until you sign in successfully.'],
  login:key?['Cancel','Hold your employee badge against the reader.']:['Sign in','Use your employee badge to sign in.']
 }
 const [label,hint]=labels[stage]
 button.textContent=label
 el('hint').textContent=hint
 if(stage==='verify')code.focus()
 if(!scanning&&(stage==='reader'||switching)){
  reader.replaceChildren(new Option('Choose an online reader',''))
  for(const r of state.readers)reader.add(new Option(r.name+' · '+r.model,r.id))
  if(!state.readers.length){
   el('hint').textContent=switching?'No other unpaired readers are online. Check the replacement and try again.':'No online readers. Check the reader and reload.'
   if(switching){button.textContent='Refresh readers';reader.hidden=true}
  }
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
change.onclick=()=>run(state.stage==='switch'?'loginScreen':'choices')
button.onclick=()=>run(state.stage)
async function run(stage){
 button.disabled=again.disabled=change.disabled=true
 el('message').textContent=''
 try{
  if(stage==='loginScreen')return render({stage:'login'})
  if(stage==='choices'||(stage==='switch'&&!key&&!state.readers.length)){
   const readers=await api('alternatives')
   return render({stage:'switch',readers})
  }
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
  if(stage==='switch'&&!reader.value)throw Error('Choose a replacement reader.')
  const current=key=await api('signin',stage==='switch'?{replacement:reader.value}:{})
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
 }catch(e){key=null;render();error(e);if(stage!=='switch')await refresh()}
}
