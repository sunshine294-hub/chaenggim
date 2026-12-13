'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {detect,correct}=require('../privacy/paper.js');

function raster(paper){
  const width=500,height=620,data=new Uint8ClampedArray(width*height*4);
  for(let y=0;y<height;y++) for(let x=0;x<width;x++){
    const i=(y*width+x)*4;
    const value=paper(x,y)?230:82;
    data.fill(value,i,i+3);data[i+3]=255;
  }
  return {width,height,data};
}

test('네 모서리가 명확하면 원근을 보정하고 종이 안쪽을 보존한다',()=>{
 const original=raster((x,y)=>y>55+x*.04&&y<569-x*.02&&x>75-y*.03&&x<420+y*.02);
 const corners=detect(original);
 assert.equal(corners.length,4);
 const out=correct(original);
 for(let y=10;y<610;y+=50)for(let x=10;x<490;x+=50)
   assert.equal(out.data[(y*500+x)*4],230);
});
test('배경이나 일부 경계만 보고는 문서 위치를 추정하지 않는다',()=>{
 for(const paper of [()=>true,()=>false,(x,y)=>y>70&&x>80&&x<420]){
   const orig=raster(paper),before=orig.data.slice();
   assert.equal(detect(orig),null);
   assert.deepEqual(correct(orig).data,before);
 }
});
