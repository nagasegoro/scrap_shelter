"""翻訳の抜け・書式のずれを調べる(ox_lib の locales/*.json)。

使い方(ふつうの Python で):  python -X utf8 tools/test/check_locale.py <リソースのフォルダ>
- ja.json と en.json の、キーが同じか。値の書式(%s %d など)が、同じ数・同じ順か。
- ソースの中の locale('キー'...) を全部拾い、どちらの言語ファイルにもあるか。
- 言語ファイルにあるのに、ソースで使われていないキーも知らせる。
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
FMT = re.compile(r'%[-+ #0]*\d*(?:\.\d+)?[sdfxXc%]')
fails = []


def load(name):
    return json.loads((ROOT / 'locales' / f'{name}.json').read_text(encoding='utf-8'))


langs = {p.stem: load(p.stem) for p in sorted((ROOT / 'locales').glob('*.json'))}
base = langs['en']

for lang, d in langs.items():
    for k in base:
        if k not in d:
            fails.append(f'{lang}.json に「{k}」が無い')
    for k in d:
        if k not in base:
            fails.append(f'{lang}.json にだけ「{k}」がある(en.json に無い)')
    for k, v in d.items():
        if k in base and FMT.findall(v) != FMT.findall(base[k]):
            fails.append(f'{lang}.json「{k}」の書式が en.json と違う: {FMT.findall(v)} / {FMT.findall(base[k])}')

used = set()

for p in ROOT.rglob('*.lua'):
    if 'tools' in p.parts:
        continue
    src = re.sub(r'--[^\n]*', '', p.read_text(encoding='utf-8'))
    for m in re.finditer(r"\blocale\(\s*'([^']+)'", src):
        used.add(m.group(1))
    # 表に書いたキー(MESSAGES = { cooldown = 'gather_cooldown' } や、config.lua の label = 'gather_wood')も「使っている」とみなす
    for m in re.finditer(r"'([a-z][a-z0-9_]*)'", src):
        if m.group(1) in base:
            used.add(m.group(1))

for k in sorted(used):
    for lang, d in langs.items():
        if k not in d:
            fails.append(f'ソースで使う「{k}」が {lang}.json に無い')

for k in sorted(set(base) - used):
    fails.append(f'「{k}」は、ソースで使われていない(要らなければ消す)')

for f in fails:
    print('NG:', f)

print(f'言語: {", ".join(langs)} / キー {len(base)} 個 / ソースで使うキー {len(used)} 個 / 問題 {len(fails)}')
sys.exit(1 if fails else 0)
