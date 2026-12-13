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
      data[k]=data[k+1]=data[k+2]=remove[i]?255:gray[i];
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
    const t=norm(text).replace(/^([가-힣]+)_+(?=금?\d)/,'$1');
    if(title.test(t))return 'title';
    if(money.test(t))return 'amount';
    if(date.test(t.replace(/월\./g,'월').replace(/,$/,'.')))return 'due';
    return null;
  }
  function select(lines,locks,w,h){
    const parts={title:[],amount:[],due:[]};
    for(let i=0;i<lines.length;i++){
      const line=lines[i],type=field(line.text);
      if(!type)continue;
      const box=line.bbox;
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
