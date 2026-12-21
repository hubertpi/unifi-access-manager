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
