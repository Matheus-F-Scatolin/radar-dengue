"""Title card ("Dias depois.") and end card, drawn as HTML and photographed frame by frame with Playwright's Chromium.
Usage: cards.py OUT_DIR  ->  OUT_DIR/title_%04d.png (30 frames), OUT_DIR/end_%04d.png (240 frames)"""
import sys, pathlib, glob, os
from playwright.sync_api import sync_playwright

out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
FONTS = "https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,300;9..144,500&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@500;600&display=swap"
HTML = """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><link rel="stylesheet" href="%s"><style>
html,body{margin:0;width:1920px;height:1080px;background:#0A0908;color:#F3EFE8;overflow:hidden}
.c{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;opacity:0}
.serif{font-family:Fraunces,Georgia,serif;font-weight:300;font-variation-settings:"opsz" 144;letter-spacing:-0.01em}
.sans{font-family:Inter,Helvetica,sans-serif}.mono{font-family:"JetBrains Mono",Menlo,monospace}
#title .serif{font-size:112px;color:#F3EFE8cc}
#a .serif{font-size:196px;line-height:1.08}
#b .serif{font-size:128px;line-height:1.12}#b b{font-weight:500;color:#FF8A3D}#b i{font-style:italic;margin-right:0.07em}
#b .mono{margin-top:50px;font-size:30px;color:#F3EFE8b0;letter-spacing:0.02em}
#c .mono.brand{font-size:180px;font-weight:600;letter-spacing:0.14em;margin-left:0.14em}#c .brand span{color:#E8501F}
#c .sans.tag{margin-top:30px;font-size:62px;font-weight:400}#c .tag b{font-weight:600;color:#3FC1C9}
#c .credit{position:absolute;bottom:44px;left:0;right:0;font-size:27px;color:#F3EFE8a0;line-height:1.6}
svg{display:block;margin:0 auto 34px}#c{justify-content:flex-start;padding-top:84px;box-sizing:border-box}
</style></head><body>
<div class="c" id="title"><div class="serif">Dias depois.</div></div>
<div class="c" id="a"><div class="serif">Ela nasceu a poucos<br>metros daqui.</div></div>
<div class="c" id="b"><div class="serif"><b>9 em cada 10</b> fêmeas<br>de <i>Aedes aegypti</i> ficaram<br>a até <b>500 m</b> de onde<br>foram soltas.</div>
<div class="mono">Maciel-de-Freitas &amp; Lourenço-de-Oliveira, Rev Saúde Pública 2009 (Rio de Janeiro)</div></div>
<div class="c" id="c"><svg width="270" height="270" viewBox="-150 -150 300 300"><circle id="ring" r="10" fill="none" stroke="#3FC1C9" stroke-width="2"/><circle id="ring2" r="10" fill="none" stroke="#3FC1C9" stroke-width="1.2"/><circle r="5" fill="#E8501F"/></svg>
<div class="mono brand">RADAR <span>DENGUE</span></div><div class="sans tag">Veja os lugares para checar nos seus <b>500 m</b>.</div>
<div class="mono credit">Mosquito: “Aedes aegypti - Adult female - CT Scan”, etainproject, CC BY 4.0<br>Imagem e som gerados por código.</div></div>
<script>
const ss=(a,b,x)=>{x=Math.min(1,Math.max(0,(x-a)/(b-a)));return x*x*(3-2*x)};
const win=(t,a,b,f)=>ss(a,a+f,t)*(1-ss(b-f,b,t));
window.setT=(kind,t)=>{ // t in seconds from the start of the card
  for(const id of ['title','a','b','c'])document.getElementById(id).style.opacity=0;
  if(kind==='title'){document.getElementById('title').style.opacity=win(t,0.08,0.95,0.2);return}
  document.getElementById('a').style.opacity=win(t,0.25,2.45,0.45);
  document.getElementById('b').style.opacity=win(t,2.55,5.45,0.45);
  document.getElementById('c').style.opacity=ss(5.55,6.1,t);
  const u=Math.max(0,t-5.6);const e=1-Math.exp(-u*1.6);
  const r=document.getElementById('ring');r.setAttribute('r',20+120*e);r.style.opacity=0.9*ss(0,0.3,u);
  const r2=document.getElementById('ring2');r2.setAttribute('r',10+62*(1-Math.exp(-Math.max(0,u-0.5)*1.6)));r2.style.opacity=0.5*ss(0.5,0.9,u);
};
</script></body></html>""" % FONTS

with sync_playwright() as p:
    try: b = p.chromium.launch()
    except Exception:  # the installed Chromium build may be one behind the pip package: use whichever headless shell is cached
        exe = sorted(glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell")))[-1]; b = p.chromium.launch(executable_path=exe)
    pg = b.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
    pg.set_content(HTML, wait_until="networkidle"); pg.evaluate("document.fonts.ready")
    print("fonts:", pg.evaluate("[...document.fonts].filter(f=>f.status==='loaded').map(f=>f.family).join(', ')"))
    for kind, n in (("title", 30), ("end", 240)):
        for i in range(n):
            pg.evaluate("([k,t])=>window.setT(k,t)", [kind, i / 30]); pg.screenshot(path=str(out / f"{kind}_{i:04d}.png"))
    b.close()
