"""Reuse an existing local instance, otherwise start the application normally."""
import json,sys,urllib.request,urllib.error,webbrowser

def main():
    url='http://127.0.0.1:8766'
    try:
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url+'/api/health',timeout=2) as response:health=json.load(response)
    except (urllib.error.URLError,TimeoutError,ConnectionError):health=None
    except (ValueError,OSError) as e:
        print('Port 8766 is occupied by another service:',e);return 1
    if health is not None:
        version=health.get('version') or (health.get('info') or {}).get('version')
        if version=='integrated-v30':
            webbrowser.open(url);print('已開啟正在運作的 StayWise v30。');return 0
        if str(health.get('service','')).startswith('staywise-integrated'):
            print('舊版 StayWise 仍在執行。請關閉舊的黑色啟動視窗，再雙擊 Start-StayWise-ML.cmd。');return 1
        print('Port 8766 is occupied by another service.');return 1
    from integrated_server import main as serve
    serve();return 0

if __name__=='__main__':sys.exit(main())
