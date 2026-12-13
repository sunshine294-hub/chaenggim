// 투명도나 블러 대신, 보낼 수 있는 세 가지 행만 빈 캔버스에 복사한다.
(function () {
  'use strict';
  function prepare(image) {
    const {data,width:w,height:h}=image;
    const gray=new Uint8Array(w*h), remove=new Uint8Array(w*h);
    for(let i=0;i<gray.length;i++){
      const k=i*4;
      gray[i]=(data[k]*3+data[k+1]*6+data[k+2])/10;
    }
    // 종이의 밝기가 고르지 않을 때만 주변 평균 밝기로 글자를 분리한다.
    let dark=0;
    for(let i=0;i<gray.length;i+=11) if(gray[i]<226)dark++;
    const shaded=dark*11>gray.length*.28;
    if(shaded){
      const stride=w+1, sums=new Uint32Array(stride*(h+1));
      for(let y=0;y<h;y++){
        let row=0;
        for(let x=0;x<w;x++){
          row+=gray[y*w+x];
          sums[(y+1)*stride+x+1]=sums[y*stride+x+1]+row;
        }
      }
      const r=Math.max(10,Math.ceil(w*.016));
      for(let y=0;y<h;y++)for(let x=0;x<w;x++){
        const x0=Math.max(0,x-r),x1=Math.min(w,x+r+1);
        const y0=Math.max(0,y-r),y1=Math.min(h,y+r+1);
        const mean=(sums[y1*stride+x1]-sums[y1*stride+x0]-sums[y0*stride+x1]+sums[y0*stride+x0])/((x1-x0)*(y1-y0));
        const i=y*w+x;
        gray[i]=Math.max(0,Math.min(255,(gray[i]/Math.max(mean,1)-.48)*600));
      }
    }
    // 표의 긴 선은 OCR에서 글자를 누락시키므로 분석용 복제본에서만 지운다.
    function scan(rows,cols,step,stride,limit) {
      for(let row=0;row<rows;row++){
        const base=row*stride;
        let first=-1;
        for(let c=0;c<=cols;c++){
          if(c<cols && gray[base+c*step]<140){if(first===-1)first=c;continue;}
          if(first>=0 && c-first>=limit)for(let j=first;j<c;j++)remove[base+j*step]=1;
          first=-1;
        }
      }
    }
    scan(h,w,1,w,Math.max(65,w*.075)); scan(w,h,w,1,Math.max(65,h*.055));
    for(let i=0;i<gray.length;i++){
      const k=i*4;
      const edge=shaded && (remove[i-1]||remove[i+1]||remove[i-w]||remove[i+w]);
      data[k]=data[k+1]=data[k+2]=remove[i]||edge?255:gray[i];
    }
    return image;
  }

  const norm=s=>s.normalize("NFKC").replace(/\s+/g,'');
  const title=/^(?:\d{4}년(?:\d{1,2}월)?(?:정기분)?)?(?:(?:주택용|일반용)?(?:한국전력공사)?전기(?:사용)?요금|도시가스(?:사용)?요금|건강보험료?|국민건강보험료?|지방세|자동차세|재산세(?:\(주택\))?|주민세|등록면허세|취득세|지방소득세|과태료)(?:(?:등|납입|납부|부과|사전|납세|정기분|[()주택용분])*(?:고지서|청구서|통지서|납부서))?(?:\((?:지역가입자|주택용|가정용|주택|일반용|정기분)\))?$/;
  const money=/^(?:납부할세액합계|납부금액|청구금액|청구금액합계|당월청구금액|이번달청구금액|납부하실금액|고지금액합계|고지금액|부과금액|과태료금액|납기내금액|납기내요금|납부할금액|총청구금액|청구요금|납부하실요금|납부할요금|합계금액|고지세액|납부해야할금액|금액)[:：]?금?(?:\d{1,3}(?:,\d{3}){1,3}|\d{1,7})원$/;
  const day=String.raw`(?:19|20)\d\d(?:[./-]|년)\d{1,2}(?:[./-]|월)\d{1,2}(?:일|\.)?(?:\([월화수목금토일]\))?`;
  const date=new RegExp("^(?:납기(?:일|한)?|납[부입세](?:기한|기일|일|마감일|기간)|의견제출(?:기한|기간|마감일|기일))[:：]?"+day+"(?:[~-]"+day+")?(?:까지)?$");
  function intersects(a,b){
    return a.x1>b.x0 && a.y1>b.y0 && a.x0<b.x1 && a.y0<b.y1;
  }
  function field(text) {
    // 표의 빈칸이 밑줄로 인식되기도 한다. 숫자 안의 기호는 바꾸지 않는다.
    const t=norm(text).replace(/^[|]+|[|]+$/g,'').replace(/^([가-힣]+)_+(?=금?\d)/,'$1');
    if(title.test(t))return 'title';
    if(money.test(t))return 'amount';
    if(date.test(t.replace(/월\./g,'월').replace(/,$/,'.')))return 'due';
    return null;
  }
  function select(lines,locks,w,h){
    const parts={title:[],amount:[],due:[]};
    for(let i=0;i<lines.length;i++){
      const line=lines[i];
      let type=field(line.text),box=line.bbox;
      if(type && box && line.words?.length){
        const words=line.words.filter(w=>w.bbox&&!/^[|\s]+$/.test(w.text));
        if(words.length && words.length<line.words.length){
          box={...box,x0:words[0].bbox.x0,x1:words[words.length-1].bbox.x1};
        }
      }
      // 제목 뒤 괄호 안의 글자가 불명확하면 보내지 않고, 완전한 제목까지만 남긴다.
      if(!type && box && line.words && /(?:고지서|청구서|통지서)\s*\(/.test(line.text)){
        const end=line.words.findIndex(w=>w.text.startsWith('('));
        if(end>0 && field(line.words.slice(0,end).map(w=>w.text).join(''))==='title'){
          const last=line.words[end-1].bbox, next=line.words[end].bbox;
          if(last && next && last.x1+8<next.x0){type='title';box={...box,x1:last.x1};}
        }
      }
      if(!type)continue;
      if(!box || (type==='title' && box.y0>h*.55) || box.y1-box.y0>h*.14)continue;
      const extra=Math.max(1,Math.min(6,Math.round((box.y1-box.y0)*.12)));
      const b={x0:Math.max(0,box.x0-extra),y0:Math.max(0,box.y0-extra),
        x1:Math.min(w,box.x1+extra),y1:Math.min(h,box.y1+extra)};
      if(!locks.some(l=>intersects(b,l)))parts[type].push(b);
    }
    const selected={};
    for(const [key,candidates] of Object.entries(parts))if(candidates.length===1)selected[key]=candidates[0];
    return selected;
  }
  const api={prepare,field,intersects,select};
  if(typeof window!=='undefined')window.NoticeFields=api;
  if(typeof module!=='undefined')module.exports=api;
})();
