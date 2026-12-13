const test=require('node:test');
const assert=require('node:assert/strict');
const {field,prepare,select}=require('../privacy/fields.js');
const {analyze}=require('../privacy/rules.js');
const row=(text,i)=>({text,bbox:{x0:30,x1:740,y0:i*65+24,y1:i*65+54},confidence:94});

test('제목, 원화 금액, 날짜 이름과 날짜가 있는 줄만 허용한다',()=>{
 for(const s of ['과태료 부과 사전통지서','과태료 부과 고지서','전기요금 청구서 (주택용)','도시가스요금 고지서','건강보험료 납입고지서 (지역가입자)','2026년 12월 자동차세 납세고지서','2026년 재산세(주택) 납세고지서'])assert.equal(field(s),'title',s);
 for(const s of ['고객명 홍길동','금액 4,000원 홍길동','청구금액 123-456-000000원','고지서 받는 분','2026.12.25','납부계좌 1000000000','주민번호 000000-0000000','사용기간 2026년 1월','전기요금 구로동 10길','고객번호 999999','성명','고객명 홍길동 청구금액 100원'])assert.equal(field(s),null,s);
 for(const s of ['납부기한 2026-12-25','의견제출 기한 2026.12.25.','납기일 2026. 12. 25,','납부마감일 2026년 12월.31일','납부기한 _ 2026년 12월 31일'])assert.equal(field(s),'due',s);
 for(const s of ['청구금액 _67,749원','부과금액 금 40,000원'])assert.equal(field(s),'amount',s);
});

test('전송 범위에서 계좌, 별도 민감정보, 코드와 겹치는 영역을 제외한다',()=>{
 const rows=['도시가스요금 고지서','고객명 홍길동','주소 가상로','청구금액 _67,749원','납부기한 _ 2026년 12월 31일','납부전용계좌 _우리은행 123-456-000000'].map(row);
 const info=analyze(rows);
 assert.equal(info.accounts.length,1);
 assert.equal(info.accounts[0].index,5);
 const locks=info.sensitive.map(m=>rows[m.index].bbox);
 assert.deepEqual(Object.keys(select(rows,locks,900,1400)),['title','amount','due']);
 assert.deepEqual(Object.keys(select(rows,[...locks,rows[3].bbox],900,1400)),['title','due']);
 assert.equal(select([...rows,rows[4]],locks,900,1400).due,undefined);
});

test('분리된 표의 검정 구분선은 판독용 복제본에서만 지운다',()=>{
 const data=new Uint8ClampedArray(4*200*100);data.fill(255);
 for(let x=0;x<200;x++)data.fill(0,4*(200*55+x),4*(200*55+x)+3);
 const original=data.slice();
 const img=prepare({data:data.slice(),width:200,height:100});
 assert.equal(img.data[4*(200*55+20)],255);
 assert.deepEqual(data,original);
});
