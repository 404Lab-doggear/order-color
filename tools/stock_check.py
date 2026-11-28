# Paracord.eu の在庫を確認して、data.js の在庫切れの印 "o" を付け外しする（GitHub Actions から6時間おきに実行）
# 品切れ → "o":1 ／ 入荷 → "o" を消す。色・番号・名前は触らない。
# 手元在庫の例外（my_stock.js）はページ側で処理しているので、ここでは Paracord.eu の状態だけを書く。
import json, re, os, sys, time, urllib.request
from datetime import datetime, timezone, timedelta
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATS = ['https://www.paracord.eu/dog-leash-rope', 'https://www.paracord.eu/micro-1-4-mm-per-spool']
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'

def fetch(url):
    for t in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'en'})
            return urllib.request.urlopen(req, timeout=40).read().decode('utf-8', 'replace')
        except Exception as e:
            print('retry', url, e); time.sleep(5 * (t + 1))
    raise SystemExit('取得に失敗: ' + url)

def products(html):
    m = re.search(r'<script[^>]*id="__NUXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m: return {}
    A = json.loads(m.group(1)); out = {}
    def val(i):
        v = A[i] if isinstance(i, int) and 0 <= i < len(A) else i
        if isinstance(v, list) and len(v) == 2 and v[0] in ('Reactive', 'ShallowReactive', 'Ref', 'ShallowRef'): return val(v[1])
        return v
    for o in A:
        if isinstance(o, dict) and 'url_key' in o and 'stock_status' in o:
            uk, st, nm = val(o['url_key']), val(o['stock_status']), val(o.get('name'))
            if isinstance(uk, str) and st in ('IN_STOCK', 'OUT_OF_STOCK'):
                out[uk] = {'st': st, 'name': nm if isinstance(nm, str) else ''}
    return out

def crawl(base):
    allp = {}
    for page in range(1, 40):
        p = products(fetch(f'{base}?page={page}'))
        new = {k: v for k, v in p.items() if k not in allp}
        if not new: break
        allp.update(new); time.sleep(2)
    return allp

norm = lambda x: re.sub(r'\s+', ' ', x.strip().lower().replace('é', 'e'))
def key_from_name(name):
    m = re.match(r'(.+?) - Dog Leash Rope - .*?(\d+)\s*mm.*?(Nylon|PPM)', name, re.I)
    if m: return ('R', m.group(2), m.group(3).upper().replace('NYLON', 'Nylon'), norm(m.group(1)))
    m = re.match(r'(.+?) (Micro ?)?Cord 1[.,]4', name, re.I)
    if m: return ('M', norm(m.group(1)))

def main():
    datap = os.path.join(ROOT, 'data.js')
    s = open(datap, encoding='utf-8').read()
    i = s.index('var MICRO_DATA = ')
    R = json.loads(s[s.index('var ROPE_DATA = ') + 16:i].strip().rstrip(';'))
    M = json.loads(s[i + 17:].strip().rstrip(';'))
    smap = json.load(open(os.path.join(ROOT, 'tools', 'stock_map.json'), encoding='utf-8'))
    site = {}
    for c in CATS: site.update(crawl(c))
    byname = {}
    for uk, v in site.items():
        k = key_from_name(v['name'])
        if k: byname[k] = v['st']
    print('Paracord.eu から取得:', len(site), '商品')
    if len(site) < 400:  # ブロックされた・ページの作りが変わった等。誤って全部を書き換えないよう中止
        raise SystemExit('取得数が少なすぎるので中止（サイトの作りが変わった可能性）')
    on, off, unknown = [], [], []
    for o in R + M:
        st = None
        if smap.get(o['id']) in site: st = site[smap[o['id']]]['st']
        else:
            k = ('R', o['s'], 'PPM' if o.get('m') == 'PPM' else 'Nylon', norm(o['n'])) if 's' in o else ('M', norm(o['n']))
            st = byname.get(k)
        if st is None: unknown.append(o['id']); continue
        if st == 'OUT_OF_STOCK' and not o.get('o'): o['o'] = 1; on.append(f"{o['id']} {o['n']}")
        elif st == 'IN_STOCK' and o.get('o'): del o['o']; off.append(f"{o['id']} {o['n']}")
    total = sum(1 for o in R + M if o.get('o'))
    jst = datetime.now(timezone(timedelta(hours=9))).strftime('%Y-%m-%d %H:%M JST')
    print('見つからなかった色（印はそのまま）:', ' '.join(unknown) or 'なし')
    if not on and not off:
        print('変化なし'); return
    out = ('var ROPE_DATA = ' + json.dumps(R, ensure_ascii=False, separators=(',', ':')) +
           ';\nvar MICRO_DATA = ' + json.dumps(M, ensure_ascii=False, separators=(',', ':')) + ';\n')
    open(datap, 'w', encoding='utf-8', newline='\n').write(out)
    v = datetime.now(timezone(timedelta(hours=9))).strftime('%Y%m%d%H%M%S')
    for p in ('index.html', 'choker/index.html'):
        fp = os.path.join(ROOT, p)
        if os.path.exists(fp):
            h = open(fp, encoding='utf-8').read()
            open(fp, 'w', encoding='utf-8', newline='\n').write(re.sub(r'data\.js\?v=\d+', 'data.js?v=' + v, h))
    msg = (f'在庫チェック {jst}：在庫切れ {total}色\n\n新しく在庫切れ: ' + (', '.join(on) or 'なし') +
           '\n入荷: ' + (', '.join(off) or 'なし'))
    open(os.path.join(ROOT, '.commitmsg'), 'w', encoding='utf-8').write(msg)
    print(msg)

if __name__ == '__main__': main()
