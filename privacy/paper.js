// 밝은 종이의 네 모서리를 모두 확인할 수 있을 때만 원근을 바로잡는다.
(function () {
 'use strict';
 function detect({width:w,height:h,data}){
   const get=(x,y)=>{const i=(y*w+x)*4;return (data[i]+2*data[i+1]+data[i+2])/4;};
   function side(horizontal,opposite){
     const along=horizontal?w:h, across=horizontal?h:w;
     const step=Math.max(3,Math.floor(across/275)), points=[];
     for(let a=Math.round(along*.21);a<along*.79;a+=Math.max(2,Math.round(along/96))){
       const sample=b=>{
         const v=opposite?across-b-1:b;
         return horizontal?get(a,v):get(v,a);
       };
       for(let b=step;b<across*.29;b++){
         const diff=sample(b+step)-sample(b-step);
         if(diff<38 || sample(b+step)<118)continue;
         let best=b,score=0;
         for(let j=b;j<=b+2*step;j++){
           const delta=sample(j+1)-sample(j-1);
           if(delta>score){score=delta;best=j;}
         }
         if(score>10)points.push([a,opposite?across-1-best:best]);
         break;
       }
     }
     if(points.length<32)return null;
     const slopes=[];
     for(let i=0;i<points.length;i++)for(let j=i+8;j<points.length;j++){
       slopes.push((points[j][1]-points[i][1])/(points[j][0]-points[i][0]));
     }
     const median=arr=>arr.sort((a,b)=>a-b)[Math.floor(arr.length/2)];
     const m=median(slopes),k=median(points.map(([x,y])=>y-m*x));
     if(Math.abs(m)>.25)return null;
     const good=points.filter(([x,y])=>Math.abs(y-m*x-k)<Math.max(2,across*.003));
     if(good.length<31||good.length<points.length*.8)return null;
     return {m,k};
   }
   const top=side(true,false),bottom=side(true,true),left=side(false,false),right=side(false,true);
   if(!top||!bottom||!left||!right)return null;
   function cross(horizontal,vertical){
     const x=(vertical.m*horizontal.k+vertical.k)/(1-horizontal.m*vertical.m);
     return [x,horizontal.m*x+horizontal.k];
   }
   const corners=[cross(top,left),cross(top,right),cross(bottom,right),cross(bottom,left)];
   if(corners.some(([x,y])=>x<1||y<1||x>w-2||y>h-2))return null;
   const [a,b,c,d]=corners;
   if(Math.min(b[0]-a[0],c[0]-d[0])<w*.53||Math.min(d[1]-a[1],c[1]-b[1])<h*.53)return null;
   return corners;
 }
 function correct(image){
   const q=detect(image);
   if(!q)return image;
   const [[x0,y0],[x1,y1],[x2,y2],[x3,y3]]=q;
   const dx=x1-x2,ex=x3-x2,dy=y1-y2,ey=y3-y2;
   const x=x0-x1+x2-x3,y=y0-y1+y2-y3,den=dx*ey-ex*dy;
   if(Math.abs(den)<1)return image;
   const g=(x*ey-y*ex)/den,k=(dx*y-dy*x)/den;
   const a=x1*(1+g)-x0,b=x3*(1+k)-x0,d=y1*(1+g)-y0,e=y3*(1+k)-y0;
   const {width:w,height:h,data:src}=image;
   const out=new Uint8ClampedArray(src.length);
   for(let j=0;j<h;j++){
     const v=j/(h-1);
     for(let i=0;i<w;i++){
       const u=i/(w-1),div=g*u+k*v+1;
       const sx=(a*u+b*v+x0)/div,sy=(d*u+e*v+y0)/div;
       const ix=Math.floor(sx),iy=Math.floor(sy),rx=sx-ix,ry=sy-iy;
       let offset=(iy*w+ix)*4,dest=(j*w+i)*4;
       for(let ch=0;ch<3;ch++,offset++,dest++){
         out[dest]=(1-ry)*((1-rx)*src[offset]+rx*src[offset+4])+
                      ry*((1-rx)*src[offset+4*w]+rx*src[offset+4*w+4]);
       }
       out[dest]=255;
     }
   }
   image.data.set(out);
   return image;
 }
 if(typeof window!=='undefined')window.NoticePaper={detect,correct};
 if(typeof module!=='undefined')module.exports={detect,correct};
})();
