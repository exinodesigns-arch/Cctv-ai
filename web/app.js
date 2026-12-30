const $=id=>document.getElementById(id);
const defaults=()=>[[0,0,.5,.5],[.5,0,.5,.5],[0,.5,.5,.5],[.5,.5,.5,.5]];
let rects=defaults(),drag=null,shown=[],imageURL=null,previewOrigin=null;
async function api(path,data){
 const opts=data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-Lab-Request':'1'},body:JSON.stringify(data)};
 const r=await fetch('/api/'+path,opts);
 if(!r.ok){let msg='Request failed';try{msg=(await r.json()).detail||msg}catch{}throw Error(typeof msg==='string'?msg:'Invalid request')}
 return r;
}
const json=async(path,data)=>(await api(path,data)).json();
const canvas=$('canvas'),ctx=canvas.getContext('2d');
function render(){
 ctx.clearRect(0,0,canvas.width,canvas.height);
 rects.forEach((r,i)=>{let [x,y,w,h]=r.map((v,j)=>v*(j%2?canvas.height:canvas.width));ctx.strokeStyle=['#52d6b3','#70b8ff','#f4c96c','#d5a7ff'][i];ctx.lineWidth=3;ctx.strokeRect(x,y,w,h);ctx.fillStyle=ctx.strokeStyle;ctx.fillRect(x,y,90,24);ctx.fillStyle='#061019';ctx.font='bold 16px system-ui';ctx.fillText('CAM '+(i+1),x+8,y+17)});
 $('coords').textContent=JSON.stringify(rects,null,2);
}
function point(e){const b=canvas.getBoundingClientRect();return [Math.max(0,Math.min(1,(e.clientX-b.left)/b.width)),Math.max(0,Math.min(1,(e.clientY-b.top)/b.height))]}
canvas.onpointerdown=e=>{if(!imageURL)return;drag=point(e);canvas.setPointerCapture(e.pointerId)};
canvas.onpointerup=e=>{if(!drag)return;const p=point(e);const r=[Math.min(drag[0],p[0]),Math.min(drag[1],p[1]),Math.abs(p[0]-drag[0]),Math.abs(p[1]-drag[1])];drag=null;if(r[2]>=.02&&r[3]>=.02){rects[+$('region').value]=r;render();$('confirm').checked=false}};
canvas.onpointercancel=()=>{drag=null};
$('reset').onclick=()=>{rects=defaults();render();$('confirm').checked=false};
$('preview').onclick=async()=>{try{
 const r=await api('preview',{url:$('url').value});const blob=await r.blob();
 if(imageURL)URL.revokeObjectURL(imageURL);
 previewOrigin=new URL($('url').value).origin;imageURL=URL.createObjectURL(blob);$('capture').src=imageURL;$('capture').hidden=false;$('empty').style.display='none';
 $('capture').onload=()=>{$('view').style.aspectRatio=$('capture').naturalWidth+'/'+$('capture').naturalHeight;canvas.width=$('capture').naturalWidth;canvas.height=$('capture').naturalHeight;render()};
 $('liveError').textContent='';$('confirm').checked=false;
}catch(e){$('liveError').textContent=e.message}};
$('start').onclick=async()=>{try{if(!$('confirm').checked||!imageURL||new URL($('url').value).origin!==previewOrigin)throw Error('Capture a preview and confirm your camera regions first.');await json('live',{url:$('url').value,regions:rects,minutes:+$('minutes').value,interval:+$('interval').value});$('liveError').textContent='';await status()}catch(e){$('liveError').textContent=e.message}};
$('stop').onclick=async()=>{await json('stop',{});await status()};
function directStatus(s){
 $('rtspMode').textContent=s.mode==='rtsp'?'Active':s.rtsp_enabled?'Enabled':'Off';
 $('rtspControls').hidden=!s.rtsp_enabled;
 $('rtspInfo').textContent=s.rtsp_enabled
  ? 'Uses the private DVR settings on this computer. Browser crops do not apply. No automatic switch to browser capture.'
  : 'Disabled by default. See RTSP.md for private LAN or VPN setup.';
 $('rtspAlerts').textContent=!s.telegram?'Telegram off. Snapshots stay on this computer.':
  s.telegram_images?'Telegram will send text and event photos.':'Telegram will send text alerts only.';
 $('rtspStart').disabled=s.mode!=='idle'||!s.rtsp_enabled||!$('rtspConsent').checked;
 $('channels').replaceChildren(...Object.entries(s.cameras||{}).map(([id,value])=>{
  const tag=document.createElement('span');tag.className='pill';tag.textContent='Cam '+id+' · '+value;return tag;
 }));
}
$('rtspConsent').onchange=()=>status();
$('rtspStart').onclick=async()=>{
 if(!$('rtspConsent').checked)return;
 $('rtspStart').disabled=true;
 $('rtspConsent').checked=false;
 try{
  await json('rtsp',{confirm:true,minutes:+$('rtspMinutes').value,interval:+$('rtspInterval').value});
  $('rtspError').textContent='';
 }catch(e){$('rtspError').textContent=e.message}
 await status();
};
async function status(){try{const s=await json('status');directStatus(s);$('mode').textContent=s.mode;$('message').textContent=s.message+(s.alert_warning?' · '+s.alert_warning:'');$('processed').textContent=s.processed;$('start').disabled=s.mode!=='idle';$('scan').disabled=s.mode!=='idle';$('stop').disabled=s.mode==='idle'}catch{$('message').textContent='Server unreachable'}}
async function files(){try{const values=await json('history/files');$('file').replaceChildren(new Option('Select exported recording',''),...values.map(v=>new Option(v,v)))}catch(e){$('historyError').textContent=e.message}}
$('refresh').onclick=files;
$('scan').onclick=async()=>{try{await json('history',{file:$('file').value,camera:+$('historyCamera').value,start:$('startTime').value,minutes:+$('historyMinutes').value});$('historyError').textContent='';await status()}catch(e){$('historyError').textContent=e.message}};
async function events(){try{
 const params=new URLSearchParams();for(const k of ['camera','label','day','source'])if($(k).value)params.set(k,$(k).value);
 shown=await json('events?'+params);const list=$('eventList');list.replaceChildren();
 if(!shown.length){list.textContent='No matching detections.';return}
 for(const v of shown){const el=document.createElement('article');el.className='event';const img=document.createElement('img');img.src='/api/events/'+v.id+'/image';img.loading='lazy';img.alt='Camera event snapshot';const info=document.createElement('div');const title=document.createElement('strong');title.textContent='Camera '+v.camera+' · '+v.label;const date=document.createElement('small');date.textContent=new Date(v.stamp).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})+' IST';const score=document.createElement('small');score.textContent=v.source+' · '+Math.round(v.confidence*100)+'% confidence';info.append(title,date,score);el.append(img,info);list.append(el)}
}catch(e){$('eventList').textContent=e.message}}
$('filter').onclick=events;
$('purge').onclick=async()=>{if(confirm('Delete all event records and snapshots?')){try{await json('purge',{});await events()}catch(e){alert(e.message)}}};
$('export').onclick=()=>{const lines=['timestamp_utc,camera,label,confidence,source',...shown.map(v=>[v.stamp,v.camera,v.label,v.confidence,v.source].join(','))];const url=URL.createObjectURL(new Blob([lines.join('\n')],{type:'text/csv'}));const a=document.createElement('a');a.href=url;a.download='cctv-events.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
render();status();files();events();setInterval(status,3000);setInterval(events,15000);
