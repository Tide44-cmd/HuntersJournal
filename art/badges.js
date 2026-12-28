// Compass frame and relief shader for the twelve-cell wilderness textures.
const finishes = {
  bronze: ['#070608','#21130c','#6f3617','#bf712e','#ffb46c','#fff6de'],
  silver: ['#040608','#16191e','#4e555e','#929fae','#dbebff','#ffffff'],
  gold:   ['#080605','#291907','#875215','#edac26','#ffdb61','#fffce4'],
};
const repeat = (n, fn) => Array.from({length:n},(_,i)=>fn(i)).join('');
function frame(slot, icon) {
  const angle = 360/(24+slot*4);
  const needle = '<path fill="url(#bevel)" stroke="#ededed" stroke-width=".7" d="M0-193 17-162 0-140-17-162Z"/><path fill="#181818" d="M0-190 0-162 -15-162Z M0-142 0-162 15-162Z"/><path fill="#ddd" d="M0-190 0-162 15-162Z M0-142 0-162-15-162Z"/><path fill="none" stroke="white" stroke-width=".8" d="M0-190V-142M-15-162H15"/>';
  return `<svg xmlns="http://www.w3.org/2000/svg" width="400" height="400" viewBox="-200 -200 400 400">
    <defs>
      <linearGradient id="bevel" x2=".85" y2=".48">
        ${[50,165,68,245,110,30,130,245,75,41,196,111].map((c,i)=>'<stop offset="'+i/11+'" stop-color="rgb('+[c,c,c]+')"/>').join('')}
      </linearGradient>
    </defs>
    <g fill="none">
      <circle r="172" stroke="#070707" stroke-width="6"/>
      <circle r="171" stroke="url(#bevel)" stroke-width="5"/>
      <circle r="161" stroke="url(#bevel)" stroke-width="14"/>
      <circle r="167" stroke="#eee" stroke-width=".7"/>
      <circle r="152" stroke="#161616" stroke-width="6"/>
      <circle r="151" stroke="url(#bevel)" stroke-width="3"/>
      <circle r="148" stroke="#888"/>
      ${repeat(24+slot*4,i=>`<g transform="rotate(${i*angle})"><path stroke="#151515" d="M0 -168L-2 -155" stroke-width="2"/><path stroke="#bbb" d="M1 -168L-1 -155" stroke-width="1"/></g>`)}
    </g>
    ${[0,90,270].map(a=>`<g transform="rotate(${a})">${needle}</g>`).join('')}
    <path d="M0 119 41 159 0 199 -41 159Z" fill="url(#bevel)" stroke="#101010" stroke-width="2"/>
    <path d="M0 126 33 159 0 192 -33 159Z" fill="#0d0d0d" stroke="#ddd" stroke-width="1.4"/>
    <g transform="translate(-17 142) scale(1.42)" fill="none" stroke="#ddd" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8">${icon}</g>
  </svg>`;
}

let sheet;
async function texture(raw) {
  sheet=new Image();
  sheet.src='data:image/png;base64,'+raw;
  await sheet.decode();
}

async function paint([index,tier,icon]) {
  const canvas=document.createElement('canvas');
  canvas.width=canvas.height=400;
  const ctx=canvas.getContext('2d');
  const cell=Math.floor(index/10), slot=index%10;
  const w=sheet.width/4, h=sheet.height/3;
  ctx.save();
  ctx.beginPath();
  ctx.arc(200,200,150,0,2*Math.PI);
  ctx.clip();
  ctx.drawImage(sheet,(cell%4)*w+3,Math.floor(cell/4)*h+3,w-6,h-6,49,49,302,302);
  ctx.restore();
  const die=new Image();
  die.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(frame(slot, icon));
  await die.decode();
  ctx.drawImage(die,0,0);
  const colors=finishes[tier].map(c=>c.slice(1).match(/../g).map(x=>parseInt(x,16)));
  const pixels=ctx.getImageData(0,0,400,400);
  let seed=index+27;
  for (let i=0;i<pixels.data.length;i+=4) {
    const p=pixels.data;
    if (!p[i+3]) continue;
    seed=(Math.imul(seed,1664525)+1013904223)>>>0;
    const depth=Math.hypot((i/4)%400-200,Math.floor(i/1600)-200);
    const value=Math.max(0,Math.min(4.999,(p[i]+(seed/4294967296-.5)*(depth>150?30:5))/51));
    const lo=Math.floor(value);
    for(let n=0;n<3;n++) p[i+n]=colors[lo][n]+(colors[lo+1][n]-colors[lo][n])*(value-lo);
  }
  ctx.putImageData(pixels,0,0);
  return canvas.toDataURL().split(',')[1];
}
