const test = require('node:test');
const assert = require('node:assert/strict');
const {detect} = require('../privacy/codes.js');

function sheet(width=520,height=320) {
  const data = new Uint8ClampedArray(width*height*4).fill(255);
  function box(x,y,w,h) {
    for (let j=y;j<y+h;j++) for (let i=x;i<x+w;i++) {
      const p=(j*width+i)*4;
      data[p]=data[p+1]=data[p+2]=28;
    }
  }
  return {width,height,data,box};
}

function finder(s,x,y,m) {
  for (let j=0;j<7;j++) for (let i=0;i<7;i++) {
    if (Math.max(Math.abs(i-3),Math.abs(j-3))!==2) s.box(x+i*m,y+j*m,m,m);
  }
}
function bars(s,vertical) {
  let p=25;
  for (let i=0;i<36;i++) {
    const width=1+i%4;
    if(vertical) s.box(100,p,52,width);
    else s.box(p,100,width,52);
    p+=width+2+i%2;
  }
  return p-3;
}
test('QR finder triplet with a patterned center and a nearby line',()=>{
  const s=sheet();
  finder(s,40,40,4); finder(s,128,40,4); finder(s,40,128,4);
  for (let j=0;j<12;j++) for(let i=0;i<12;i++) if ((i*7+j*3)%5<2) s.box(72+i*4,72+j*4,4,4);
  s.box(178,20,1,160);
  const boxes=detect(s);
  assert.equal(boxes.length,1);
  const [q]=boxes;
  assert.equal(q.label,'QR코드');
  assert.ok(q.x0<=40 && q.y0<=40 && q.x1>=156 && q.y1>=156 && q.x1<178);
});
for(const vertical of [true,false]) test('1D bars '+(vertical?'rotated':'horizontal'),()=>{
  const s=sheet(), end=bars(s,vertical);
  const list=detect(s);
  assert.equal(list.length,1);
  const b=list[0];
  assert.equal(b.label,'바코드');
  assert.ok((vertical?b.y0:b.x0)<=25 && (vertical?b.y1:b.x1)>=end);
  assert.ok((vertical?b.x0:b.y0)>=90 && (vertical?b.x1:b.y1)<=162);
});
test('blank, table lines, synthetic character cells, isolated finders are not codes',()=>{
  const s=sheet();
  assert.deepEqual(detect(s),[]);
  for(let i=0;i<10;i++) s.box(i*49,0,1,250);
  for(let y=10;y<=240;y+=32) {
    s.box(0,y,480,1);
    for(let x=4;x<470;x+=16) {
      s.box(x,y+4,10,2); s.box(x+2,y+4,2,10); s.box(x+8,y+8,2,7);
    }
  }
  finder(s,380,265,3); finder(s,440,265,3);
  assert.deepEqual(detect(s),[]);
});
