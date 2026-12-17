"""Check public sources. Changes are leads, never automatically accepted facts."""
import json, hashlib, re, datetime, urllib.request, concurrent.futures, os
from pathlib import Path
from html.parser import HTMLParser
ROOT=Path(__file__).resolve().parents[1]
class VisibleText(HTMLParser):
    def __init__(self): super().__init__(); self.skip=0; self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','noscript'): self.skip+=1
    def handle_endtag(self,tag):
        if tag in ('script','style','noscript') and self.skip: self.skip-=1
    def handle_data(self,data):
        if not self.skip: self.parts.append(data)
def fingerprint(raw):
    p=VisibleText(); p.feed(raw); value=re.sub(r'\s+',' ',' '.join(p.parts)).strip()
    if len(value)<200: raise ValueError('页面有效内容太少，可能需要 JS 或遭遇限制')
    return hashlib.sha256(value.encode()).hexdigest()
def fetch(src):
    try:
        req=urllib.request.Request(src['url'],headers={'User-Agent':'AI-Video-Hub/1.0 source-monitor'})
        with urllib.request.urlopen(req,timeout=20) as r: body=r.read(6_000_001)
        if len(body)>6_000_000: raise ValueError('页面超过大小限制')
        return src, fingerprint(body.decode('utf-8',errors='replace')),None
    except urllib.error.HTTPError as e: return src,None,f'HTTP {e.code}'
    except ValueError as e: return src,None,str(e)[:180]
    except OSError as e: return src,None,type(e).__name__
def main():
    data=json.loads((ROOT/'data/knowledge.json').read_text()); path=ROOT/'data/monitor.json'; state=json.loads(path.read_text())
    now=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'); state['checked']=now
    failures = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for src,h,err in pool.map(fetch,data['sources']):
            prev=state['sources'].get(src['id'],{}); changed=bool(h and prev.get('hash') and h!=prev['hash']); pending=prev.get('pending',False) or changed
            state['sources'][src['id']]={'hash':h or prev.get('hash'),'status':'error' if err else ('changed' if changed else ('unchanged' if prev.get('hash') else 'baseline')),'pending':pending,'error':err,'checked':now}
            if changed: state['events'].insert(0,{'date':now,'id':src['id'],'title':src['name'],'detail':'网页可见文本变化，需人工核实是否为模型、价格或能力变化。'})
            print(src['id'],state['sources'][src['id']]['status'])
            if err:
                failures += 1
    state['events']=state['events'][:100]; path.write_text(json.dumps(state,ensure_ascii=False,indent=2)+'\n')
    if failures:
        prefix = '::warning::' if os.getenv('GITHUB_ACTIONS') else '警告：'
        print(f"{prefix}{failures}/{len(data['sources'])} 个监测来源检查失败，请查看动态更新页。")
if __name__=='__main__': main()
