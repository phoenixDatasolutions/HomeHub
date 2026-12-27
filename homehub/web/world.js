// The earth from above, for the home page. Everything is drawn here, on the graphics chip of the device: no picture, no library, nothing from the internet.
// The land and its lights are drawn once into a picture that fits onto itself. After that a frame only has to lay it on a ball, which a small phone does with ease.
const NOISE = `precision highp float;
float hash(vec2 p){vec3 q=fract(vec3(p.xyx)*.1031);q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}
float noise(vec2 p,float n){vec2 i=floor(p),f=fract(p);f=f*f*f*(f*(f*6.-15.)+10.);return mix(mix(hash(mod(i,n)),hash(mod(i+vec2(1,0),n)),f.x),mix(hash(mod(i+vec2(0,1),n)),hash(mod(i+1.,n)),f.x),f.y);}
float fbm(vec2 p,float n){float s=0.,a=.5;for(int i=0;i<6;i++){s+=a*noise(p,n);p=p*2.+7.;n*=2.;a*=.5;}return s;}`;
const CORNERS = 'attribute vec2 a;varying vec2 v;void main(){v=a;gl_Position=vec4(a,0,1);}';
/* red: how high the land is, green: the lights of the towns, blue: land or sea */
const LAND = NOISE + `varying vec2 v;
float towns(vec2 u,float n,float much){vec2 p=u*n,i=floor(p),f=fract(p);float s=0.;for(int y=-1;y<2;y++)for(int x=-1;x<2;x++){vec2 o=vec2(x,y),c=mod(i+o,n);float r=hash(c+3.);if(r<much){vec2 d=o+vec2(hash(c+11.),hash(c+29.))-f;s+=exp(-dot(d,d)*9.)*(.35+.65*hash(c+47.));}}return s;}
void main(){vec2 u=v*.5+.5,w=u+.05*vec2(fbm(u*6.,6.),fbm(u*6.+40.,6.));
float h=fbm(w*4.,4.),land=smoothstep(.455,.475,h),near=smoothstep(.62,.46,h);
float people=smoothstep(.42,.72,fbm(u*7.+13.,7.)+near*.12)*land;
float road=pow(1.-abs(2.*fbm(w*9.+5.,9.)-1.),22.)+.7*pow(1.-abs(2.*fbm(w*14.+21.,14.)-1.),26.);
float l=road*.5*people*(.5+.5*noise(u*180.,180.))+towns(u,150.,people*.42)*.8+towns(u,310.,people*.5)*.55+towns(u,60.,people*.16)*.9;
gl_FragColor=vec4(h,clamp(l,0.,1.),land,1);}`;
const BALL = NOISE + `varying vec2 v;uniform vec2 size,look;uniform float t,sun;uniform vec3 warm;uniform sampler2D land;
void main(){float tall=size.y/size.x;vec2 p=v*vec2(.46/max(tall,.72),.46);p.y+=tall<.72?.175:.118;p+=look;
vec3 c=vec3(0,1.15,0);float a=look.y*.2-.69;vec3 d=normalize(vec3(p.x,p.y*cos(a)+sin(a),-(cos(a)-p.y*sin(a))));
float b=dot(c,d),q=dot(c,c)-b*b,over=sqrt(q)-1.;vec3 o;
float side=exp(-pow(p.x*1.5-.12,2.)),far=p.x-sun;
if(over<0.){vec3 n=c+d*(-b-sqrt(1.-q));float flat_=pow(1.-max(0.,-dot(n,d)),4.);vec2 u=vec2(asin(n.x),atan(-n.z,n.y)+t)*3.1;
 vec4 m=texture2D(land,u);float haze=texture2D(land,u,3.2).g,wide=texture2D(land,u,5.).g,fine=fbm(u*64.,64.);
 vec3 night=mix(vec3(.010,.016,.050),vec3(.052,.040,.062)+(.5-m.r)*-.12+(fine-.5)*.05,m.b);
 night+=m.g*m.g*mix(vec3(1.,.55,.22),vec3(1.,.88,.68),m.g)*1.55+haze*vec3(1.,.48,.2)*.3+wide*vec3(.55,.26,.26)*.3;
 o=night;
 o=mix(o,vec3(.16,.15,.40),flat_*.62);o+=warm*pow(flat_,5.)*side*.55;}
else{float up=clamp(v.y,-1.,1.);vec3 high=vec3(.018,.026,.085),low=vec3(.10,.13,.42);
 o=mix(high,low,exp(-over*13.));o+=(warm*exp(-over*70.)*1.05+warm*vec3(.46,.36,.72)*exp(-over*24.)*.62)*side;
 vec2 g=gl_FragCoord.xy/2.2,k=floor(g);float s=step(.9965,hash(k))*exp(-dot(fract(g)-.5,fract(g)-.5)*10.);o+=s*(.45+.4*sin(t*900.*hash(k+5.)+hash(k)*40.))*smoothstep(.02,.2,over);}
/* the sun on the edge of the world: it goes along with the day */
if(sun<2.){float line=abs(over);o+=vec3(1.,.8,.6)*(exp(-line*150.-far*far*26.)*.9+exp(-(far*far*130.+over*over*5200.))*1.3+exp(-sqrt(far*far+over*over*9.)*11.)*.42);}
o+=(hash(gl_FragCoord.xy)-.5)/170.;gl_FragColor=vec4(o,1);}`;

/** Draws into the canvas until stop() is called. `mood` gives {warm: [r, g, b], sun: from 0 to 1, or null at night}. `move(now)` is called with each picture, for what moves along with it. Gives null where the device cannot do it. */
export function world(canvas, mood, move) {
  const gl = canvas.getContext('webgl', {alpha: false, antialias: false, depth: false, powerPreference: 'low-power'}); if (!gl) return null;
  const program = f => { const p = gl.createProgram(); for (const [k, s] of [[gl.VERTEX_SHADER, CORNERS], [gl.FRAGMENT_SHADER, f]]) { const x = gl.createShader(k); gl.shaderSource(x, s); gl.compileShader(x); gl.attachShader(p, x); } gl.linkProgram(p); return gl.getProgramParameter(p, gl.LINK_STATUS) ? p : null; };
  const land = program(LAND), ball = program(BALL); if (!land || !ball) return null;
  const n = 1024, tex = gl.createTexture(), into = gl.createFramebuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const use = p => { gl.useProgram(p); const a = gl.getAttribLocation(p, 'a'); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0); };
  gl.bindTexture(gl.TEXTURE_2D, tex); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, n, n, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR); gl.bindFramebuffer(gl.FRAMEBUFFER, into); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
  gl.viewport(0, 0, n, n); use(land); gl.drawArrays(gl.TRIANGLES, 0, 3); gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  gl.generateMipmap(gl.TEXTURE_2D); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
  const wide = gl.getExtension('EXT_texture_filter_anisotropic'); if (wide) gl.texParameteri(gl.TEXTURE_2D, wide.TEXTURE_MAX_ANISOTROPY_EXT, 4);
  use(ball); const at = Object.fromEntries(['size', 'look', 't', 'warm', 'sun'].map(k => [k, gl.getUniformLocation(ball, k)]));
  const look = [0, 0], start = Math.random() * 40; let on = true, seen = true, last = 0, slow = 0, frames = 0;
  function draw(now) {
    const w = Math.round(canvas.clientWidth * Math.min(devicePixelRatio, 1.5)), h = Math.round(canvas.clientHeight * Math.min(devicePixelRatio, 1.5)); if (!w || !h) return;
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    const m = mood(); gl.viewport(0, 0, w, h); gl.uniform2f(at.size, w, h); gl.uniform2f(at.look, look[0], look[1]); gl.uniform1f(at.t, start + now / 1000 * .0042); gl.uniform1f(at.sun, m.sun == null ? 9 : (m.sun - .5) * .76 / Math.max(h / w, .72)); gl.uniform3f(at.warm, ...m.warm);
    const began = performance.now(); gl.drawArrays(gl.TRIANGLES, 0, 3);
    if (frames++ < 6) { gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4)); if (frames > 2) slow += performance.now() - began; }
  }
  const still = matchMedia('(prefers-reduced-motion:reduce)').matches;
  /* About 24 pictures a second while somebody is there, one when nobody has touched the page for a while. A device that needs too long for one keeps a still picture.
     A timer asks for each picture: a phone that is asked at every beat of its display never comes to rest. */
  function step(now) {
    if (!on) return; const idle = document.body.classList.contains('idle'); setTimeout(requestAnimationFrame, idle ? 1000 : 36, step);
    if (!seen || document.hidden || frames >= 6 && (still || slow / 4 > 28) && now - last < 60000) return;
    last = now; draw(now); if (!idle && !still) move?.(now);
  }
  const eye = new IntersectionObserver(x => { seen = x.at(-1).isIntersecting; }); eye.observe(canvas);
  canvas.addEventListener('webglcontextlost', () => { on = false; canvas.hidden = true; });
  addEventListener('resize', () => { last = -1e9; });
  requestAnimationFrame(step);
  return {look, stop() { on = false; eye.disconnect(); canvas.hidden = true; }};
}
