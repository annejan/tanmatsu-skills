#!/usr/bin/env python3
# Proves that pie-simd.md and pie-simd-encodings.md hold every instruction of the assembler. SPDX-License-Identifier: MIT
# usage: pie-simd-check.py FOLDER table21.json table22.json      (the tables come from pie-simd-optable.py)
import json, re, sys
folder, t1, t2 = sys.argv[1:4]
tab = [json.load(open(t)) for t in (t1, t2)]
names = {r[1] for t in tab for r in t}
bad = []
def rows(f): return [l for l in open(f'{folder}/{f}') if re.match(r'\| `esp\.', l)]
doc = {}
for l in rows('pie-simd.md'):
    c = [x.strip() for x in l.strip().strip('|').split('|')]
    n = c[0].strip('`').split()[0]
    if n in doc: bad.append(f'twice: {n}')
    doc[n] = (c[0].strip('`'), c[-1])
    if c[-1].split()[0] not in ('badge', 'Espressif', 'unknown'): bad.append(f'no mark: {n}')
bad += [f'missing: {n}' for n in sorted(names - set(doc))] + [f'not an instruction: {n}' for n in sorted(set(doc) - names)]
# operand count against the shortest form of each instruction
for r in tab[0] + [r for r in tab[1] if r[1] in names - {x[1] for x in tab[0]}]:
    fmt = [x for x in (r[3][1] if r[3] else '').split(',') if x and not x.startswith('Xev')]
    ops = doc.get(r[1], ('', ''))[0].split(None, 1)[1:]
    if r[1] in doc and len(fmt) != len(ops[0].split(',') if ops else []): bad.append(f'operands: {r[1]}')
# opcodes, compared with the tables again
enc = {}
for l in rows('pie-simd-encodings.md'):
    c = [x.strip() for x in l.strip().strip('|').split('|')]
    if c[3] == '=': c[3:5] = c[1:3]
    enc[c[0].strip('`')] = c[1:5]
bad += [f'no opcode: {n}' for n in sorted(names - set(enc))]
for k, t in enumerate(tab):
    have = {}
    for r in t: have.setdefault(r[1], set()).add((int(r[2][3], 16), int(r[2][4], 16)))
    for n, s in have.items():
        m = enc.get(n, [0] * 4)[2 * k:2 * k + 2]
        if (int(m[0], 16), int(m[1], 16)) not in s: bad.append(f'opcode differs: {n}')
# every esp. name in the running text must exist, or be a pattern
for w in set(re.findall(r'`(esp\.[a-z0-9.]*[a-z0-9])[ `]', open(f'{folder}/pie-simd.md').read())) - names: print('note: in the text, not a full name:', w)
count = {}
for _, m in doc.values(): count[m.split()[0]] = count.get(m.split()[0], 0) + 1
print('\n'.join(bad) or f'all {len(names)} names present, operands and opcodes agree', count)
sys.exit(bool(bad))
