"""Build a self-contained static website from the canonical JSON data."""
import json
import math
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

root = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def https_url(url):
    parsed = urlsplit(url)
    return parsed.scheme == 'https' and parsed.hostname and parsed.username is None


def validate_tutorials(data):
    refs = data.get('tutorialRefs', {})
    for key, ref in refs.items():
        require(ref['name'] and https_url(ref['url']), f'教程参考资料无效：{key}')
    for method in data['methods']:
        if 'how' in method:
            require(method['how'] and method['example'] and method['ref'] in refs,
                    f"{method['name']} 技术示例或引用无效")
    slugs = {'tech'}
    for track in data['tracks']:
        if 'tutorial' not in track:
            continue
        guide = track['tutorial']
        slug = guide['slug']
        require(slug.isascii() and slug.isalnum() and slug not in slugs, f'教程链接无效或重复：{slug}')
        slugs.add(slug)
        date.fromisoformat(guide['checked'])
        require(all(guide[k].strip() for k in ('title', 'aspect', 'goal', 'assets', 'fix', 'tip')),
                f'{slug} 缺少教程内容')
        require(guide['refs'] and all(key in refs for key in guide['refs']), f'{slug} 缺少官方参考')
        require(guide['shots'] and all(s['time'] and s['action'] for s in guide['shots']), f'{slug} 缺少分镜')
        require(set(guide['plans']) == {'start', 'save', 'quality', 'auto'}, f'{slug} 制作方案不完整')
        for mode, plan in guide['plans'].items():
            require(plan['tools'] and plan['promptTitle'] and plan['prompt'].strip()
                    and len(plan['steps']) >= 3 and all(plan['steps']), f'{slug}/{mode} 操作步骤或提示词缺失')
            clips, takes = plan['clips'], plan['takes']
            require(type(clips) is int and type(takes) is int and
                    ((clips == takes == 0) or (clips > 0 and takes > 0)), f'{slug}/{mode} 预算参数无效')


def validate(data, monitor):
    date.fromisoformat(data['updated'])
    for key in ('models', 'tracks', 'tools', 'methods', 'sources', 'logs', 'learning'):
        require(isinstance(data[key], list), f'{key} 应为数组')
    require(isinstance(monitor['sources'], dict) and isinstance(monitor['events'], list),
            '监测记录格式不正确')
    for model in data['models']:
        name, price = model['name'], model['price']
        require(model['currency'] in ('USD', 'CNY'), f'{name} 币种不支持')
        if price is None:
            require(model['status'] == '待补充', f'{name} 价格缺失，不能标为已核价')
            continue
        require(type(price) in (int, float) and math.isfinite(price) and price >= 0,
                f'{name} 价格必须是非负有限数值')
        require(model['status'] == '已核价' and model['provider'] and model['res']
                and https_url(model['source']), f'{name} 请检查核价状态、渠道、档位与来源')
        date.fromisoformat(model['checked'])
    for track in data['tracks']:
        require(isinstance(track['steps'], list) and 0 <= track['low'] <= track['high'],
                f"{track['name']} 步骤或预算范围不正确")
    validate_tutorials(data)
    for week in data['learning']:
        require(isinstance(week['tasks'], list), f"{week['title']} 任务应为数组")
    ids = set()
    urls = set()
    for source in data['sources']:
        key = source['id']
        require(key and key not in ids and https_url(source['url']), f'监测来源无效或重复：{key}')
        url = source.get('monitorUrl', source['url'])
        require(https_url(url) and url not in urls, f'监测地址无效或重复：{key}')
        urls.add(url)
        ids.add(key)


def main():
    data = json.loads((root / 'data/knowledge.json').read_text(encoding='utf-8'))
    monitor = json.loads((root / 'data/monitor.json').read_text(encoding='utf-8'))
    validate(data, monitor)
    payload = json.dumps(dict(data=data, monitor=monitor), ensure_ascii=False, allow_nan=False)
    payload = payload.replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    template = (root / 'src/template.html').read_text(encoding='utf-8')
    require(template.count('__PAYLOAD__') == 1, '模板应包含一个数据占位符')
    (root / 'docs').mkdir(exist_ok=True)
    (root / 'docs/index.html').write_text(template.replace('__PAYLOAD__', payload), encoding='utf-8')
    print('Built docs/index.html')


if __name__ == '__main__':
    main()
