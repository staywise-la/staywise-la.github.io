"""Loopback-only local UI/API; no external LLM or service credentials."""
import argparse,json,threading,webbrowser,urllib.request
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parents[2]
DEFAULT_BUNDLE=ROOT/'data/processed/search/serving_integrated_v30'
DEFAULT_BASE=ROOT/'data/models/minilm-local'

STATIC=Path(__file__).resolve().parent/'integrated_search/web'

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=8766);parser.add_argument('--no-browser',action='store_true');parser.add_argument('--bundle',type=Path,default=DEFAULT_BUNDLE);parser.add_argument('--base-model',type=Path,default=DEFAULT_BASE);args=parser.parse_args()
    bundle_version=json.loads((args.bundle/'manifest.json').read_text(encoding='utf-8'))['version']
    state={'ready':False,'message':'正在啟動…','error':None,'engine':None};search_lock=threading.Lock()
    allowed={f'127.0.0.1:{args.port}',f'localhost:{args.port}'}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*unused):pass
        def safe(self):
            if self.headers.get('Host') not in allowed:self.send_json(403,{'error':'只接受本機來源'});return False
            origin=self.headers.get('Origin')
            if origin and origin not in {'http://'+h for h in allowed}:self.send_json(403,{'error':'不接受其他網站的搜尋請求'});return False
            return True
        def send_json(self,status,value):
            body=json.dumps(value,ensure_ascii=False,allow_nan=False).encode('utf-8');self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers()
            try:self.wfile.write(body)
            except (BrokenPipeError,ConnectionResetError):pass
        def do_GET(self):
            if not self.safe():return
            path=urlsplit(self.path).path
            if path=='/api/health':
                self.send_json(200,dict(service='staywise-integrated',version=bundle_version,ready=state['ready'],message=state['message'],error=state['error'],info=state['engine'].info() if state['ready'] else None));return
            files={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','text/javascript; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8')}
            if path=='/favicon.ico':self.send_response(204);self.end_headers();return
            if path not in files:self.send_json(404,{'error':'找不到頁面'});return
            name,kind=files[path];body=(STATIC/name).read_bytes();self.send_response(200);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(body)));self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' https://a0.muscache.com https://a1.muscache.com; connect-src 'self'; style-src 'self'; script-src 'self'; frame-ancestors 'none'");self.end_headers();self.wfile.write(body)
        def do_POST(self):
            if not self.safe():return
            if urlsplit(self.path).path!='/api/search':self.send_json(404,{'error':'找不到端點'});return
            if not state['ready']:self.send_json(503,{'error':state['error'] or state['message']});return
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=16384:raise ValueError('請求大小不正確。')
                if 'application/json' not in self.headers.get('Content-Type',''):raise ValueError('請使用 JSON。')
                payload=json.loads(self.rfile.read(length).decode('utf-8'))
                if not isinstance(payload,dict) or set(payload)-{'query','filters','semantic_override','limit'}:raise ValueError('搜尋請求格式錯誤。')
            except (ValueError,UnicodeError) as e:self.send_json(400,{'error':str(e)});return
            if not search_lock.acquire(blocking=False):self.send_json(409,{'error':'仍有搜尋正在執行，請稍後重試。'});return
            try:self.send_json(200,state['engine'].search(**payload))
            except ValueError as e:self.send_json(400,{'error':str(e)})
            except Exception as e:
                print('Search failure:',repr(e),flush=True);self.send_json(500,{'error':'搜尋執行失敗，請查看啟動視窗的錯誤訊息。'})
            finally:search_lock.release()
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    def load():
        try:
            def progress(message):state['message']=message;print(message,flush=True)
            progress('正在載入模型程式…')
            from integrated_search.engine import IntegratedSearch
            state['engine']=IntegratedSearch(args.bundle,args.base_model,progress);state['ready']=True
        except Exception as e:state['error']=str(e);state['message']='模型載入失敗';print('Load failure:',repr(e),flush=True)
    url=f'http://127.0.0.1:{server.server_port}'
    # Serve before loading libraries or invoking the OS browser handler.
    serving=threading.Thread(target=server.serve_forever,daemon=True);serving.start()
    try:
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url+'/api/health',timeout=5) as response:
            assert response.status==200
    except Exception:
        server.shutdown();server.server_close()
        raise RuntimeError('本機連線自我檢查失敗，網頁服務無法連線。')
    print('本機連線檢查成功。StayWise ML: '+url,flush=True)
    threading.Thread(target=load,daemon=True).start()
    if not args.no_browser:threading.Thread(target=webbrowser.open,args=(url,),daemon=True).start()
    try:
        while serving.is_alive():serving.join(1)
    except KeyboardInterrupt:pass
    finally:server.shutdown();server.server_close()

if __name__=='__main__':main()
