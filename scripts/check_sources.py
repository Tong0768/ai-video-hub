"""Check public sources. Changes are leads, never automatically accepted facts."""
import argparse
import concurrent.futures
import datetime
import gzip
import hashlib
import http.client
import json
import os
import re
import urllib.request
import zlib
from pathlib import Path
from html.parser import HTMLParser
ROOT=Path(__file__).resolve().parents[1]
HIDDEN = ('script', 'style', 'noscript', 'template')
class VisibleText(HTMLParser):
    def __init__(self): super().__init__(); self.skip=0; self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag in HIDDEN: self.skip+=1
    def handle_endtag(self,tag):
        if tag in HIDDEN and self.skip: self.skip-=1
    def handle_data(self,data):
        if not self.skip: self.parts.append(data)
def fingerprint(raw):
    p=VisibleText(); p.feed(raw); value=re.sub(r'\s+',' ',' '.join(p.parts)).strip()
    if re.match(r'404错误页|404 (?:Not Found|Page Not Found)|Just a moment\.\.\.', value, re.I):
        raise ValueError('获取到错误或验证页面')
    if len(value)<200: raise ValueError('页面有效内容太少，可能需要 JS 或遭遇限制')
    return hashlib.sha256(value.encode()).hexdigest()
def fetch(src):
    try:
        req=urllib.request.Request(src.get('monitorUrl',src['url']),headers={'User-Agent':'AI-Video-Hub/1.0 source-monitor'})
        with urllib.request.urlopen(req,timeout=20) as r:
            encoding = r.headers.get('Content-Encoding', 'identity').lower()
            if encoding == 'gzip':
                with gzip.GzipFile(fileobj=r) as stream:
                    body = stream.read(6_000_001)
            elif encoding == 'identity':
                body = r.read(6_000_001)
            else:
                raise ValueError('不支持的响应压缩格式')
        if len(body)>6_000_000: raise ValueError('页面超过大小限制')
        return src, fingerprint(body.decode('utf-8')),None
    except urllib.error.HTTPError as e: return src,None,f'HTTP {e.code}'
    except ValueError as e: return src,None,str(e)[:180]
    except (OSError, EOFError, zlib.error, http.client.HTTPException) as e: return src,None,type(e).__name__

def mark_reviewed(source_id, expected_hash):
    """只确认人工审核过的版本，保留新的变动和失败记录。"""
    path = ROOT / 'data/monitor.json'
    state = json.loads(path.read_text())
    row = state['sources'].get(source_id)
    if not row or not row.get('pending') or row.get('status') == 'error':
        raise ValueError('该来源没有待审核变化，或上次检查失败')
    if not expected_hash or row.get('hash') != expected_hash:
        raise ValueError('来源内容已变化，请重新审核')
    row['pending'] = False
    row['status'] = 'reviewed'
    reviewed = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    for event in state['events']:
        if event['id'] == source_id and not event.get('reviewed'):
            event['reviewed'] = reviewed
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2)+'\n')
    print(source_id, 'reviewed')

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
if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reviewed', nargs=2, metavar=('ID', 'SHA256'), help='确认已审核的指定版本，不执行抓取')
    args = parser.parse_args()
    if args.reviewed:
        mark_reviewed(*args.reviewed)
    else:
        main()
