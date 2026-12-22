"""Reproducible authored-template checks; deliberately not a live-model benchmark."""
import argparse
import json
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
import httpx
from PIL import Image
from xingya.models import BookSettings
from xingya.service import make_demo_book
from xingya.exports import asset_path
from xingya.config import Settings

ROOT=Path(__file__).resolve().parents[1]


def run(url=None):
    config=Settings.from_env()
    dataset=[(3,'森林冒险',4),(4,'海洋探索',6),(6,'星际旅行',4),
             (8,'森林冒险',6),(10,'海洋探索',4),(12,'星际旅行',6)]
    results=[]
    for n,(age,theme,pages) in enumerate(dataset,1):
        settings=BookSettings(name='小满',age=age,interest='画画',theme=theme,moral='关心伙伴，勇敢尝试',page_count=pages)
        start=time.perf_counter();book=make_demo_book(settings);elapsed=(time.perf_counter()-start)*1000
        images_valid=True
        for page in book['pages']:
            path=asset_path(page['image_url'],config.data_dir)
            if not path:images_valid=False;continue
            try:
                with Image.open(path) as image:image.verify()
            except (OSError,ValueError):images_valid=False
        checks={'page_count':len(book['pages'])==pages,'name_in_all_pages':all('小满' in p['text'] for p in book['pages']),
                'text_fields_valid':all(0<len(p['text'])<=2000 and p['visual_prompt'] for p in book['pages']),
                'images_readable':images_valid,'explicit_template_source':all(p.get('text_source')=='demo' for p in book['pages']),
                'zero_remote_calls':book['metrics']['api_calls']==0,'moral_in_ending':'关心伙伴，勇敢尝试' in book['pages'][-1]['text']}
        results.append({'case':f'D{n:02}','settings':settings.model_dump(),'checks':checks,'passed':all(checks.values()),
                        'average_page_characters':round(statistics.mean(len(p['text']) for p in book['pages']),1),
                        'template_render_ms':round(elapsed,3),'book':book})
    latency={}
    if url:
        with httpx.Client(base_url=url,timeout=5,trust_env=False) as client:
            for route in ('/api/health','/api/books'):
                client.get(route).raise_for_status()
                samples=[]
                for _ in range(30):
                    start=time.perf_counter();client.get(route).raise_for_status();samples.append((time.perf_counter()-start)*1000)
                latency[route]={'requests':30,'median_ms':round(statistics.median(samples),2),
                                'p95_ms':round(sorted(samples)[28],2),'max_ms':round(max(samples),2)}
    result={'date':datetime.now(timezone.utc).isoformat(),'scope':'authored demo templates and existing local assets only',
            'limitations':['No live model quality measured','No TTS synthesis measured','No independent human quality scores'],
            'cases':results,'passed':sum(r['passed'] for r in results),'total':len(results),'local_read_latency':latency}
    out=ROOT/'outputs/evaluation';out.mkdir(parents=True,exist_ok=True)
    (out/'demo_evaluation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    lines=['# 可复现的示例模式评测','','范围：作者模板、结构字段与本地插画可读性。不是实时模型质量评测，未合成语音，也不生成虚构人工评分。','',
           '| 样本 | 年龄 | 主题 | 页数 | 页均字数 | 自动检查 |','| --- | --- | --- | --- | --- | --- |']
    for r in results:
        s=r['settings'];lines.append(f'| {r["case"]} | {s["age"]} | {s["theme"]} | {s["page_count"]} | {r["average_page_characters"]} | {"通过" if r["passed"] else "失败"} |')
    lines+=['',f'通过 {result["passed"]}/{result["total"]} 组输入；逐项检查、输入和完整故事见 `outputs/evaluation/demo_evaluation.json`。','',
            '## 本机只读接口延迟','','连续30次请求，不含生成与导出耗时，不代表并发或跨机性能。','']
    for route,stat in latency.items():lines.append(f'- `{route}`：中位数 {stat["median_ms"]} ms，P95 {stat["p95_ms"]} ms，最大 {stat["max_ms"]} ms。')
    lines+=['','复现：`$env:PYTHONPATH="src"; .venv/Scripts/python.exe tools/evaluate_demo.py --url http://127.0.0.1:8765`。',
            '3—5岁与更高年龄模板字数差异仅验证规则生效，不足以证明适龄性；适龄、图文一致、听感仍需真实评审。']
    (ROOT/'docs/evaluation_results.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps({'passed':result['passed'],'total':result['total'],'local_read_latency':latency},ensure_ascii=False))
    if result['passed']!=result['total']:raise SystemExit(1)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--url');args=parser.parse_args();run(args.url)
