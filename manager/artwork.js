'use strict'
const input=document.getElementById('artwork')
input.onchange=async()=>{
 const file=input.files[0]
 if(!file)return
 const status=document.getElementById('uploadStatus')
 input.disabled=true
 try{
  if(file.size>200000)throw Error('Choose the original CardExchange background PNG.')
  status.textContent='Saving…'
  const res=await fetch('artwork',{method:'POST',headers:{'X-Access-Manager':'1','Content-Type':'image/png'},body:file})
  if(!res.ok)throw Error('Unable to install the background. Choose the original CardExchange background PNG.')
  status.textContent='Background installed for all workstations. Reload the standalone WebUI.'
  input.hidden=true
 }catch(e){status.textContent=e.message;input.disabled=false;input.value=''}
}
const pack=document.getElementById('kit')
pack.onchange=async()=>{
 const file=pack.files[0]
 if(!file)return
 const status=document.getElementById('kitStatus')
 pack.disabled=true
 try{
  if(file.size!==14210928)throw Error('Choose the matching zc100-private.zip.')
  const chunk=768*1024
  for(let offset=0;offset<file.size;offset+=chunk){
   status.textContent=offset+chunk>=file.size?'Checking printer components…':'Installing… '+Math.floor(100*offset/file.size)+'%'
   const res=await fetch('kit',{method:'POST',headers:{'X-Access-Manager':'1','X-Offset':String(offset),'Content-Type':'application/octet-stream'},body:file.slice(offset,offset+chunk)})
   if(!res.ok)throw Error('Installation failed. Check the original ZIP and retry.')
  }
  status.textContent='ZC100 components and temporary badge designs installed. No card was printed.'
  pack.hidden=true
 }catch(e){status.textContent=e.message;pack.disabled=false;pack.value=''}
}
