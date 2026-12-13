export class RadioRain {
  constructor(canvas){
    this.mode='logging-in';
    this.canvas=canvas;this.context=canvas.getContext('2d');this.frame=null;this.frames=0;this.visible=false;
    this.motion=matchMedia('(prefers-reduced-motion: reduce)');
    this.refresh=()=>this.update();
    this.motion.addEventListener('change',this.refresh);
    document.addEventListener('visibilitychange',this.refresh);
    this.resize=new ResizeObserver(this.refresh);this.resize.observe(canvas);
    this.intersection=new IntersectionObserver(entries=>{this.visible=entries[0].isIntersecting;this.update();});
    this.intersection.observe(canvas);
  }
  setMode(mode){
    if(this.mode===mode)return;
    this.mode=mode;this.update();
  }
  draw(time){
    if(!this.context||this.destroyed)return;
    const width=this.canvas.clientWidth,height=this.canvas.clientHeight;if(!width||!height)return;
    const dpr=Math.min(globalThis.devicePixelRatio||1,2);
    if(this.canvas.width!==Math.round(width*dpr)||this.canvas.height!==Math.round(height*dpr)){
      this.canvas.width=Math.round(width*dpr);this.canvas.height=Math.round(height*dpr);
    }
    const ctx=this.context;ctx.setTransform(dpr,0,0,dpr,0,0);
    ctx.fillStyle='#030a08';ctx.fillRect(0,0,width,height);ctx.font='9px monospace';
    if(this.mode==='ready'){
      ctx.fillStyle='#effff7';ctx.font='bold 28px monospace';ctx.textAlign='center';ctx.textBaseline='middle';
      ctx.fillText('?',width/2,height/2);
      ctx.textAlign='start';ctx.textBaseline='alphabetic';
      return;
    }
    const logging=this.mode==='logging-in'||this.mode==='waiting-for-host';
    const uploading=this.mode==='uploading', failed=this.mode==='failed';
    const rising=this.mode==='synchronizing'||uploading;
    const glyphs=uploading?'.:+oöÖO':failed?'?':logging?'.:':'0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ',now=this.motion.matches?1200:time;
    for(let column=0;column<Math.ceil(width/8);column++){
      const period=height+60,head=(now*(.02+(column%4)*.006)+column*17)%period;
      for(let row=0;row<Math.ceil(height/10);row++){
        const y=row*10+9,distance=(head-(rising?height-y:y)+period)%period;
        if(distance>55)continue;
        ctx.globalAlpha=Math.max(.12,1-distance/60);
        const paletteIndex=(column+row+Math.floor(now/600));
        ctx.fillStyle=uploading?['#41e5df','#71ec6b','#ffe66a'][paletteIndex%3]:
          failed?['#ff8b46','#ff70cf'][paletteIndex%2]:
          logging?'#cad3d7':distance<10?'#effff7':
          `hsl(${rising?(column*57+now/35)%360:125+(column*18)%105} 90% 65%)`;
        ctx.fillText(glyphs[(column*17+row*11+Math.floor(now/130))%glyphs.length],column*8,y);
      }
    }
    ctx.globalAlpha=1;this.frames++;
  }
  update(){
    if(this.destroyed)return;if(this.frame!==null)cancelAnimationFrame(this.frame);this.frame=null;
    if(this.canvas.hidden||document.hidden)return;
    this.draw(performance.now());
    if(this.visible&&this.mode!=='ready'&&!this.motion.matches){
      const tick=time=>{if(this.destroyed)return;this.draw(time);this.frame=requestAnimationFrame(tick);};
      this.frame=requestAnimationFrame(tick);
    }
  }
  destroy(){
    if(this.destroyed)return;this.destroyed=true;if(this.frame!==null)cancelAnimationFrame(this.frame);
    this.resize.disconnect();this.intersection.disconnect();this.motion.removeEventListener('change',this.refresh);
    document.removeEventListener('visibilitychange',this.refresh);
  }
}
