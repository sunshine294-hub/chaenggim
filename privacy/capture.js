'use strict';
// 원본 캔버스, OCR 결과와 계좌는 이 프레임의 메모리에서만 사용한다.
(() => {
 const $=id=>document.getElementById(id);
 const fields=NoticeFields, roles={title:"제목",amount:"금액",due:"기한"};
 const src=document.createElement('canvas'), original=$('local'), preview=$('preview'), editor=$('editor');
 const ctx=c=>c.getContext('2d');
 let args, worker, serial=0, sent=false, sample, recognized=null, accountBox=null;
 let selected={}, locks=[], covers=[], history=[], drag=null, previousHeight=0, hideTimer;
 const origin=location.origin;
 function notify(type,body={}){
   parent.postMessage({isStreamlitMessage:true,type:'streamlit:'+type,...body},origin);
 }
 function resize(){
   const height=Math.max(3,Math.ceil($('root').getBoundingClientRect().height)+2);
   if(height!==previousHeight){previousHeight=height;notify('setFrameHeight',{height});}
 }
 new ResizeObserver(resize).observe($('root'));
 function status(text,warn=false){
   $('status').textContent=text;
   $('status').classList.toggle('warn',warn);
   $('status').hidden=!text;
 }
 function release(c){c.width=0;c.height=0;}
 function conceal(){
   clearTimeout(hideTimer);
   $('original').hidden=$('accountData').hidden=$('zoom').hidden=true;
   $('bank').textContent=$('number').textContent='';
   $('locate').textContent='내 기기에서 원본 보기';
   $('showAccount').textContent='은행과 계좌번호 보기';
   release($('zoom'));release($('accountCrop'));
 }
 function reset(){
   serial++;
   if(worker){worker.terminate();worker=null;}
   conceal();
   [src,original,preview,editor].forEach(release);
   selected={};locks=[];covers=[];history=[];recognized=accountBox=sample=drag=null;
   $('account').open=false;
   $('account').hidden=$('tools').hidden=$('review').hidden=$('cancel').hidden=true;
   $('reviewed').checked=false; $('pick').hidden=false;
   sent=false;status('');
 }
 function renderResult(){
   $('pick').hidden=$('review').hidden=$('cancel').hidden=true;status('');
   release(preview);release(editor);history=[];locks=[];selected={};covers=[];
   if(args.phase==='error'|| !['electricity','gas'].includes(args.doc)){
     release(src);release(original);recognized=accountBox=null;$('account').hidden=true;return;
   }
   if(args.phase!=='result')return;
   $('account').hidden=false;
   $('official').textContent=args.doc==='electricity'?
     '번호가 다르거나 흐리면 한전 고객센터 123 또는 한전ON에서 확인하세요.':
     '번호가 다르거나 흐리면 지역 도시가스사 공식 고객센터에서 확인하세요.';
   $('locate').hidden=!src.width;
   $('showAccount').hidden=!recognized?.accounts.length;
   $('payNote').textContent=!src.width?'원본을 다시 확인하려면 사진을 새로 선택해 주세요.':
     recognized?.automatic?'자동이체 관련 문구가 있어요. 출금 계좌를 입금할 계좌로 표시하지 않아요.':
     recognized?.accounts.length?'납부용으로 표시된 계좌 한 개를 찾았어요. 본인만 볼 수 있을 때 열어 주세요.':
     recognized?.ambiguous?'계좌가 여러 개이거나 번호가 불분명해요. 원본과 발급 기관에서 확인하세요.':
     '납부 계좌를 확실히 읽지 못했어요. 원본에서 은행과 납부 전용계좌를 직접 확인하세요.';
 }
 window.addEventListener('message',e=>{
   if(e.source!==parent || e.origin!==origin || e.data?.type!=='streamlit:render')return;
   const next=e.data.args;
   if(args?.nonce!==next.nonce)reset();
   args=next;
   if(args.phase!=='pick')renderResult();
   resize();
 });
 window.addEventListener('pagehide',reset);
 document.addEventListener('visibilitychange',()=>{if(document.hidden)conceal();});
 $('account').addEventListener('toggle',()=>{if(!$('account').open)conceal();});
 $('hide').onclick=()=>{$('account').open=false;conceal();};
 $('locate').onclick=()=>{
   const enable=$('original').hidden;
   conceal();$('original').hidden=!enable;
   if(enable){
     $('locate').textContent='원본 가리기';
     hideTimer=setTimeout(conceal,60000);
   }
 };
 function crop(output,box,source=src){
   const w=box.x1-box.x0,h=box.y1-box.y0;output.width=w;output.height=h;
   ctx(output).drawImage(source,box.x0,box.y0,w,h,0,0,w,h);
 }
 $('showAccount').onclick=()=>{
   const enable=$('accountData').hidden;
   conceal();
   if(!enable||!recognized?.accounts.length||!accountBox)return;
   const [a]=recognized.accounts;
   $('bank').textContent=a.bank;$('number').textContent=a.number;
   crop($('accountCrop'),accountBox);
   $('accountData').hidden=false;$('showAccount').textContent='계좌번호 가리기';
   hideTimer=setTimeout(conceal,60000);
 };
 function point(e,c){
   const bounds=c.getBoundingClientRect();
   return [Math.max(0,Math.min(c.width,Math.round((e.clientX-bounds.left)*c.width/bounds.width))),
           Math.max(0,Math.min(c.height,Math.round((e.clientY-bounds.top)*c.height/bounds.height)))];
 }
 original.onclick=e=>{
   const [x,y]=point(e,original), w=Math.floor(src.width*.65), h=Math.floor(src.height*.12);
   const x0=Math.max(0,Math.min(src.width-w,x-Math.floor(w/2)));
   const y0=Math.max(0,Math.min(src.height-h,y-Math.floor(h/2)));
   crop($('zoom'),{x0,y0,x1:x0+w,y1:y0+h},original);$('zoom').hidden=false;
 };

 // 원본을 직렬화하지 않는다. 세 줄을 별도 캔버스에 복사하고 가림 영역은 불투명하게 채운다.
 function paint(){
   const entries=Object.keys(roles).filter(k=>selected[k]);
   const gap=28;
   const width=Math.max(450,...entries.map(k=>selected[k].x1-selected[k].x0))+2*gap;
   const height=entries.reduce((sum,k)=>sum+selected[k].y1-selected[k].y0+gap,gap);
   const scale=Math.min(1,2100/width,2100/height);
   preview.width=Math.ceil(width*scale);preview.height=Math.ceil(height*scale);
   const out=ctx(preview);
   out.fillStyle='white';out.fillRect(0,0,preview.width,preview.height);
   out.scale(scale,scale);
   let y=gap;
   for(const key of entries){
     const box=selected[key],w=box.x1-box.x0,h=box.y1-box.y0;
     const x=key==='title'?Math.round((width-w)/2):gap;
     out.save();out.beginPath();out.rect(x,y,w,h);out.clip();
     out.drawImage(src,box.x0,box.y0,w,h,x,y,w,h);
     out.fillStyle='#111';
     for(const b of [...locks,...covers])out.fillRect(x+b.x0-box.x0-1,y+b.y0-box.y0-1,b.x1-b.x0+2,b.y1-b.y0+2);
     out.restore();y+=h+gap;
   }
   const missing=Object.keys(roles).filter(k=>!selected[k]);
   $('missing').hidden=!missing.length;
   $('missing').textContent=missing.map(k=>roles[k]).join('·')+' 부분을 찾지 못했어요. 아래에서 해당 줄을 고르거나 다시 찍어 주세요.';
   if(missing.length===0)$('missing').textContent='';
   $('edit').textContent=missing.length?'사진에서 필요한 줄 고르기':'더 가리거나 범위 고치기';
   $('reviewed').checked=false;$('send').disabled=true;
   $('reviewed').disabled=!!missing.length;
   $('undo').disabled=!history.length;
   $('mode').value=missing.length?missing[0]:'hide';
 }
 function draw(temp){
   if(!editor.width)return;
   const c=ctx(editor);
   c.drawImage(src,0,0);c.lineWidth=Math.max(3,src.width/170);
   c.strokeStyle='#007455';
   for(const b of Object.values(selected))c.strokeRect(b.x0,b.y0,b.x1-b.x0,b.y1-b.y0);
   c.fillStyle='#151515';
   for(const r of [...locks,...covers])c.fillRect(r.x0,r.y0,r.x1-r.x0,r.y1-r.y0);
   if(temp){c.strokeStyle='#b55109';c.strokeRect(temp.x0,temp.y0,temp.x1-temp.x0,temp.y1-temp.y0);}
 }
 function editMode(on){
   $('tools').hidden=!on;
   $('edit').hidden=on;
   $('reviewed').closest('label').hidden=$('send').hidden=on;
   if(on){
     editor.width=src.width;editor.height=src.height;
     $('reviewed').checked=false;$('send').disabled=true;draw();
   }else{release(editor);paint();}
 }
 $('edit').onclick=()=>editMode(true);
 $('finish').onclick=()=>{editMode(false);status('');};
 $('undo').onclick=()=>{
   if(!history.length)return;
   ({selected,covers}=history.pop());paint();draw();status('');
 };
 function rect(e){
   const [x,y]=point(e,editor);
   return {x0:Math.min(x,drag[0]),y0:Math.min(y,drag[1]),x1:Math.max(x,drag[0]),y1:Math.max(y,drag[1])};
 }
 editor.onpointerdown=e=>{if(e.isPrimary){editor.setPointerCapture(e.pointerId);drag=point(e,editor);}};
 editor.onpointermove=e=>{if(drag&&e.isPrimary)draw(rect(e));};
 editor.onpointercancel=()=>{drag=null;draw();};
 editor.onpointerup=e=>{
   if(!drag||!e.isPrimary)return;
   const b=rect(e);drag=null;
   if(b.x1-b.x0<6||b.y1-b.y0<6){draw();return;}
   const mode=$('mode').value;
   if(mode!=='hide' && b.y1-b.y0>src.height*.16){status('한 번에 한 줄만 좁게 골라 주세요.',true);draw();return;}
   history.push({selected:{...selected},covers:[...covers]});
   if(mode==='hide')covers.push(b);
   else selected[mode]=b;
   status('');paint();draw();
 };
 $('reviewed').onchange=()=>{$('send').disabled=!$('reviewed').checked;};
 // 일부 브라우저가 붙이는 ICC 등 APP 세그먼트는 캔버스 재인코딩 후에도 제거한다.
 function jpeg(){
   const raw=atob(preview.toDataURL('image/jpeg',.96).split(',')[1]);
   let pos=2,clean=raw.slice(0,2);
   while(pos<raw.length){
     if(raw.charCodeAt(pos)!==255)throw Error('jpeg');
     const type=raw.charCodeAt(pos+1);
     if(type===218)return btoa(clean+raw.slice(pos));
     const len=raw.charCodeAt(pos+2)*256+raw.charCodeAt(pos+3);
     if(!Number.isFinite(len)||len<2)break;
     if((type<224||type>239)&&type!==254)clean+=raw.slice(pos,pos+len+2);
     pos+=len+2;
   }
   throw Error('jpeg');
 }
 $('send').onclick=()=>{
   if(sent||!args||args.phase!=='pick'||!$('reviewed').checked||!$('tools').hidden||
      !Object.keys(roles).every(k=>!!selected[k]))return;
   try{
     const value=sample?{sample,nonce:args.nonce}:{v:1,nonce:args.nonce,reviewed:true,image:jpeg()};
     sent=true;$('send').disabled=true;$('review').hidden=$('cancel').hidden=true;
     status(sample?'연습 화면을 열고 있어요.':'확인한 세 줄을 읽고 있어요.');
     notify('setComponentValue',{value,dataType:'json'});
   }catch{status('미리보기를 만들지 못했어요. 다시 찍어 주세요.',true);}
 };

 function pad(box,n=4){
   return {x0:Math.max(0,box.x0-n),y0:Math.max(0,box.y0-n),
     x1:Math.min(src.width,box.x1+n),y1:Math.min(src.height,box.y1+n)};
 }
 async function process(file){
   if(!file||!args||args.phase!=='pick')return;
   reset();const ticket=serial;
   if(file.size>15*1024*1024||!/^image\/(jpeg|png|webp)$/i.test(file.type)){
     status('15MB 이하의 JPG, PNG, WEBP 사진을 선택해 주세요.',true);return;
   }
   $('pick').hidden=true;$('cancel').hidden=false;
   status('내 기기에서 사진을 준비하고 있어요.');
   const url=URL.createObjectURL(file);
   let engine;
   try{
     const img=new Image();img.src=url;await img.decode();
     if(ticket!==serial)return;
     const scale=Math.min(1,2000/Math.max(img.naturalWidth,img.naturalHeight));
     if(img.naturalWidth*img.naturalHeight>50000000||Math.min(img.naturalWidth,img.naturalHeight)<120)throw Error('size');
     src.width=Math.round(img.naturalWidth*scale);src.height=Math.round(img.naturalHeight*scale);
     ctx(src).fillStyle='white';ctx(src).fillRect(0,0,src.width,src.height);ctx(src).drawImage(img,0,0,src.width,src.height);
     original.width=src.width;original.height=src.height;ctx(original).drawImage(src,0,0);
     if(crypto.subtle){
       const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await file.arrayBuffer())),n=>n.toString(16).padStart(2,'0')).join('');
       if(ticket!==serial)return;
       if(Object.hasOwn(args.samples,hash))sample=args.samples[hash];
     }
     status('내 기기에서 가릴 곳을 찾고 있어요. 처음에는 한국어 읽기 도구를 불러와요.');
     const copy=document.createElement('canvas');copy.width=src.width;copy.height=src.height;
     const pixels=ctx(src).getImageData(0,0,src.width,src.height);
     NoticePaper.correct(pixels);
     ctx(src).putImageData(pixels,0,0);
     const codes=NoticeCodes.detect(pixels);
     ctx(copy).putImageData(fields.prepare(pixels),0,0);
     const dir=new URL('./ocr/',location.href).href;
     engine=await Tesseract.createWorker('kor',1,{workerPath:dir+'worker.min.js',corePath:dir,
       workerBlobURL:false,langPath:dir,cacheMethod:'none',logger:update=>{
         if(ticket===serial && update.status==='recognizing text')
           status('이 기기에서 가릴 곳을 찾고 있어요. '+Math.round(100*update.progress)+'%');
       }});
     if(ticket!==serial)return;
     worker=engine;
     await engine.setParameters({tessedit_pageseg_mode:'6',preserve_interword_spaces:'1'});
     const {data}=await engine.recognize(copy,{},{blocks:true});
     release(copy);
     if(ticket!==serial)return;
     const lines=(data.blocks||[]).flatMap(b=>b.paragraphs.flatMap(p=>p.lines));
     recognized=NoticeRules.analyze(lines);
     locks=[...codes.map(c=>pad(c)),...recognized.sensitive.map(m=>pad(lines[m.index].bbox))];
     selected=fields.select(lines,locks,src.width,src.height);
     if(recognized.accounts.length){
       const account=recognized.accounts[0];
       accountBox=pad(lines[account.index].bbox,5);
       // 원본 행의 숫자를 별도 판독한다. 한 자리라도 다르면 자동 안내하지 않는다.
       const row=document.createElement('canvas');crop(row,accountBox);
       await engine.setParameters({tessedit_pageseg_mode:'7'});
       const again=await engine.recognize(row);
       release(row);if(ticket!==serial)return;
       const reread=again.data.text.replace(/\s/g,'');
       if(!Number.isFinite(again.data.confidence)||again.data.confidence<80||
          !reread.endsWith(account.number)||reread.replace(/\D/g,'')!==account.number.replace(/\D/g,'')||
          (/은행|농협|우체국|뱅크|신협|금고/.test(reread)&&!reread.includes(account.bank))){
         recognized.accounts=[];recognized.ambiguous=true;
       }
     }
     const found=new Set([...recognized.sensitive,...codes].map(b=>b.label));
     $('found').textContent=found.size?'가림 처리한 항목 · '+[...found].join(', '):'선택한 영역 외에는 전부 보내지 않아요.';
     status('');$('review').hidden=false;paint();
     if(sample){
       status('동봉된 예시 문서예요. 연습 화면에서는 사진을 보내지 않아요.');
       if(sample==='court-01.png'){
         $('review').hidden=true;
         notify('setComponentValue',{value:{sample,nonce:args.nonce},dataType:'json'});
       }
     }
   }catch{
     if(ticket!==serial)return;
     reset();status('사진을 읽지 못해 전송하지 않았어요. 인터넷 연결을 확인하고 밝게 다시 찍어 주세요.',true);
   }finally{
     URL.revokeObjectURL(url);
     if(worker===engine || ticket!==serial){
       if(worker===engine)worker=null;
       if(engine)engine.terminate();
     }
   }
 }
 $('take').onclick=()=>$('camera').click();
 $('choose').onclick=()=>$('gallery').click();
 for(const id of ['camera','gallery'])$(id).onchange=e=>{
   const file=e.target.files[0];e.target.value='';process(file);
 };
 $('cancel').onclick=()=>reset();
 notify('componentReady',{apiVersion:1});resize();
})();
