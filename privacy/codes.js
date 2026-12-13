// Geometry only. No decoding. An empty result is not evidence that an area is safe.
(function (root) {
  'use strict';
  function detect({width: w, height: h, data}) {
    if (!Number.isInteger(w) || !Number.isInteger(h) || w < 10 || h < 10 ||
        !data || data.length !== w * h * 4) return [];
    const ink = new Uint8Array(w * h);
    // Local luminance range accommodates shadowed paper. Ignore transparent pixels.
    const tile = 48, cols = Math.ceil(w / tile);
    const lo = new Uint8Array(cols * Math.ceil(h / tile)).fill(255);
    const hi = new Uint8Array(lo.length);
    for (let y = 0; y < h; y++) {
      const row = Math.floor(y / tile) * cols;
      for (let x = 0, i = y * w; x < w; x++, i++) {
        const p = 4 * i, t = row + Math.floor(x / tile);
        const v = data[p + 3] < 128 ? 255 :
          (data[p] * 77 + data[p+1] * 150 + data[p+2] * 29) >> 8;
        ink[i] = v;
        lo[t] = Math.min(lo[t], v);
        hi[t] = Math.max(hi[t], v);
      }
    }
    for (let y = 0; y < h; y++) {
      const row = Math.floor(y / tile) * cols;
      for (let x = 0, i = y * w; x < w; x++, i++) {
        const t = row + Math.floor(x / tile);
        ink[i] = ink[i] < (hi[t] - lo[t] >= 45 ? (hi[t] + lo[t]) / 2 : 105);
      }
    }
    const boxes = [], centers = [];
    function add(left, top, right, bottom, label) {
      const x0 = Math.max(0, Math.floor(left)), y0 = Math.max(0, Math.floor(top));
      const x1 = Math.min(w, Math.ceil(right)), y1 = Math.min(h, Math.ceil(bottom));
      if (!boxes.some(b => b.x0 <= x0 && b.y0 <= y0 && b.x1 >= x1 && b.y1 >= y1)) {
        boxes.push({x0, y0, x1, y1, label});
      }
    }
    // Finder patterns contain five alternating bands, 1:1:3:1:1, in both axes.
    function finder(a,b,c,d,e) {
      const m = (a+b+c+d+e)/7;
      return Math.min(a,b,d,e) >= m*0.45 && Math.max(a,b,d,e) <= m*1.65 &&
        Math.abs(c-3*m) <= m && m;
    }
    function cross(x, y, scale) {
      function side(step) {
        let pos = y, spans = [];
        for (const color of [1,0,1]) {
          const start = pos;
          while (pos >= 0 && pos < h && ink[pos*w+x] === color) {
            pos += step;
            if (Math.abs(pos-start) > 5*scale) return null;
          }
          spans.push(Math.abs(pos-start));
        }
        return spans;
      }
      const u = side(-1), v = side(1);
      if (!u || !v) return;
      const m = finder(u[2],u[1],u[0]+v[0]-1,v[1],v[2]);
      if (!m || m/scale < 0.6 || m/scale > 1.65) return;
      const cy = y + (v[0]-u[0])/2 + 0.5;
      const nearby = centers.find(c => Math.abs(c.x-x) <= m && Math.abs(c.y-cy) <= m);
      if (nearby) nearby.hits++;
      else if (centers.length < 180) centers.push({x:x+0.5,y:cy,m:(scale+m)/2,hits:1});
    }
    function scan(vertical) {
      const width = vertical ? h : w, rows = vertical ? w : h;
      const stride = vertical ? w : 1;
      const step = Math.max(1, Math.floor(rows/1500));
      const active = [];
      function finish(b) {
        const length = b.r-b.l, height = b.last-b.first+1;
        if (height < Math.max(10, length*0.07, 5*b.unit) || height > length*1.6) return;
        const pad = Math.ceil(b.unit)+step;
        const x0=b.l-pad, x1=b.r+pad, y0=b.first-pad, y1=b.last+pad+1;
        if (vertical) add(y0,x0,y1,x1,'바코드');
        else add(x0,y0,x1,y1,'바코드');
      }
      for (let y=0; y<rows; y+=step) {
        const base = vertical ? y : y*w;
        const edges = [];
        let color=0;
        for (let x=0; x<width; x++) {
          const next = ink[base+x*stride];
          if (next !== color) { edges.push(x); color=next; }
        }
        if (color) edges.push(width);
        if (!vertical) {
          for (let i=0; i+5<edges.length; i+=2) {
            const a=edges[i], b=edges[i+1], c=edges[i+2], d=edges[i+3], e=edges[i+4];
            const m=finder(b-a,c-b,d-c,e-d,edges[i+5]-e);
            if (m) cross(Math.floor((c+d)/2),y,m);
          }
        }
        // Require many narrow parallel bars with similar edge locations across rows.
        const gap = Math.max(9, Math.ceil(width/90));
        let start=0;
        for (let end=1; end<edges.length; end+=2) {
          if (end+1<edges.length && edges[end+1]-edges[end] < gap) continue;
          const begin=start;
          start=end+1;
          if (end-begin<29) continue;
          const l=edges[begin], r=edges[end], unit=(r-l)/(end-begin);
          let regular=0;
          for (let k=begin; k<end; k++) {
            const span=edges[k+1]-edges[k];
            if (span>=unit*0.2 && span<=unit*3.2) regular++;
          }
          if (regular < (end-begin)*0.93) continue;
          const pattern=edges.slice(begin,end+1);
          const match=active.find(b => {
            if (b.last===y || Math.abs(b.prev[0]-l)>step+unit || b.prev.length!==pattern.length) return false;
            let same=0;
            for (let i=0; i<pattern.length; i++) {
              if (Math.abs(pattern[i]-b.prev[i]) <= Math.max(1,step*0.6)) same++;
            }
            return same>=pattern.length*0.9;
          });
          if (match) {
            match.last=y; match.prev=pattern; match.l=Math.min(l,match.l); match.r=Math.max(r,match.r);
          } else active.push({l,r,first:y,last:y,prev:pattern,unit});
        }
        for (let i=active.length-1;i>=0;i--) {
          if (active[i].last!==y) finish(active.splice(i,1)[0]);
        }
      }
      active.forEach(finish);
    }
    scan(false);
    scan(true);
    const step = Math.max(1,Math.floor(h/1500));
    const pts = centers.filter(c=>c.hits*step>=c.m).sort((a,b)=>b.hits-a.hits).slice(0,48);
    // Fit a right triangle and infer its fourth corner. Retain a small quiet margin.
    const used=new Set();
    for (const a of pts) {
      if (used.has(a)) continue;
      let best=null;
      for (const b of pts) for (const c of pts) {
        if (a===b || b===c || c===a || used.has(b) || used.has(c)) continue;
        const m=(a.m+b.m+c.m)/3;
        if (Math.max(a.m,b.m,c.m)>Math.min(a.m,b.m,c.m)*1.6) continue;
        const dx=b.x-a.x, dy=b.y-a.y, ex=c.x-a.x, ey=c.y-a.y;
        const u=Math.hypot(dx,dy), v=Math.hypot(ex,ey);
        if (u<11*m || u>185*m || Math.abs(u-v)>u*0.18 || Math.abs(dx*ex+dy*ey)>u*v*0.18) continue;
        if (!best || u+v<best.length) best={b,c,m,length:u+v};
      }
      if (!best) continue;
      const {b,c,m}=best;
      const xs=[a.x,b.x,c.x,b.x+c.x-a.x], ys=[a.y,b.y,c.y,b.y+c.y-a.y];
      const pad=5*m;
      add(Math.min(...xs)-pad,Math.min(...ys)-pad,Math.max(...xs)+pad,Math.max(...ys)+pad,'QR코드');
      used.add(a);used.add(b);used.add(c);
    }
    return boxes;
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = {detect};
  if (root) root.NoticeCodes = {detect};
})(typeof window === 'undefined' ? null : window);
