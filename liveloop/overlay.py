from __future__ import annotations
import json, mimetypes, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from .domain import HealthStatus, utc_now

HTML=b'''<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>
html,body{margin:0;width:100%;height:100%;overflow:hidden;background:transparent;color:#f8fafc;font-family:"Segoe UI",sans-serif}.avatar{position:absolute;right:24px;bottom:0;width:min(31vw,420px);height:min(72vh,680px);object-fit:contain;object-position:center bottom;filter:drop-shadow(0 18px 28px rgba(0,0,0,.42));transition:opacity .16s ease,transform .18s ease;transform:translateY(0)}.avatar[src=""]{opacity:0}.card{position:absolute;left:32px;bottom:32px;max-width:520px;padding:18px 24px;border:1px solid #475569;border-radius:16px;background:rgba(15,23,42,.92);box-shadow:0 12px 30px rgba(0,0,0,.32)}b{color:#4ade80;font-size:24px}small{display:block;color:#cbd5e1;margin-top:6px;font-size:17px}@media(prefers-reduced-motion:reduce){.avatar{transition:none}}
</style></head><body><img id="avatar" class="avatar" alt="Avatar humano de balaclava do LiveLoop"><div class="card"><b id="gift">LiveLoop conectado</b><small id="detail">Aguardando evento</small></div><script>
let last='';async function tick(){try{const r=await fetch('/state.json',{cache:'no-store'}),s=await r.json(),img=document.querySelector('#avatar');document.querySelector('#gift').textContent=s.gift||'LiveLoop conectado';document.querySelector('#detail').textContent=s.detail||'Aguardando evento';if((s.avatar_image||'')!==last){last=s.avatar_image||'';img.style.opacity='0';setTimeout(()=>{img.src=last?'/avatar/'+encodeURIComponent(last):'';img.style.opacity=last?'1':'0'},80)}}catch(e){}setTimeout(tick,250)}tick()
</script></body></html>'''

class OverlayEngine:
    def __init__(self,asset_dir:Path|None=None,port=0):self.asset_dir=asset_dir;self.port=port;self.server=None;self.thread=None;self._lock=threading.RLock();self.state={"gift":"LiveLoop conectado","detail":"Aguardando evento","avatar_image":"reactions/avatar-idle.png","updated_at":utc_now()}
    def start(self):
        if self.server:return
        engine=self
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path=="/":body=HTML;content="text/html; charset=utf-8"
                elif self.path.startswith("/state.json"):
                    with engine._lock:body=json.dumps(engine.state,ensure_ascii=False).encode()
                    content="application/json; charset=utf-8"
                elif self.path.startswith("/avatar/") and engine.asset_dir:
                    from urllib.parse import unquote
                    relative=unquote(self.path[len("/avatar/"):]).replace("\\","/")
                    root=engine.asset_dir.resolve();candidate=(root/relative).resolve()
                    if root not in candidate.parents or candidate.suffix.lower() not in (".png",".webp") or not candidate.is_file():self.send_error(404);return
                    body=candidate.read_bytes();content=mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
                else:self.send_error(404);return
                self.send_response(200);self.send_header("Content-Type",content);self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(body)));self.end_headers()
                try:self.wfile.write(body)
                except (BrokenPipeError,ConnectionAbortedError,ConnectionResetError):pass
            def log_message(self,*args):pass
        self.server=ThreadingHTTPServer(("127.0.0.1",self.port),Handler);self.port=self.server.server_address[1];self.thread=threading.Thread(target=self.server.serve_forever,daemon=True,name="overlay-engine");self.thread.start()
    def publish(self,gift:str,detail:str,avatar_image:str|None=None):
        with self._lock:
            self.state={"gift":gift,"detail":detail,"avatar_image":avatar_image if avatar_image is not None else self.state.get("avatar_image",""),"updated_at":utc_now()}
    def set_avatar(self,avatar_image:str,detail:str=""):
        with self._lock:
            self.state["avatar_image"]=avatar_image
            if detail:self.state["detail"]=detail
            self.state["updated_at"]=utc_now()
    def stop(self):
        if self.server:self.server.shutdown();self.server.server_close();self.thread and self.thread.join(1);self.server=None
    @property
    def url(self):return f"http://127.0.0.1:{self.port}/" if self.server else None
    def health(self):return HealthStatus("overlay-engine",bool(self.server and self.thread and self.thread.is_alive()),self.url or "Parado")
