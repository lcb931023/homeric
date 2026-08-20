#!/usr/bin/env python3
"""Build data/ for Homeric from Perseus texts, the Ancient Greek Dependency Treebank,
and the Autenrieth / Middle Liddell short definitions packaged by Alpheios.
Sources are cached in sources/ so the raw downloads can be inspected."""
import collections, difflib, json, re, sys, unicodedata, urllib.request
from pathlib import Path
from lxml import etree

ROOT = Path(__file__).resolve().parent.parent
SRC, OUT = ROOT / 'sources', ROOT / 'data'
PERSEUS = 'https://raw.githubusercontent.com/PerseusDL'
ALPHEIOS = 'https://repos1.alpheios.net/lexdata'
WORKS = {  # work -> (Greek edition, Murray translation, treebank)
    'iliad': ('tlg0012/tlg001/tlg0012.tlg001.perseus-grc2.xml', 'tlg0012/tlg001/tlg0012.tlg001.perseus-eng3.xml',
              'tlg0012.tlg001.perseus-grc1.tb.xml'),
    'odyssey': ('tlg0012/tlg002/tlg0012.tlg002.perseus-grc2.xml', 'tlg0012/tlg002/tlg0012.tlg002.perseus-eng3.xml',
                'tlg0012.tlg002.perseus-grc1.tb.xml'),
}
LEXICA = {'aut': f'{ALPHEIOS}/aut/dat/grc-aut-defs.dat', 'ml': f'{ALPHEIOS}/ml/dat/grc-ml-defs.dat'}
CURATED = ROOT / 'tools' / 'glosses.json'
TEI = {'t': 'http://www.tei-c.org/ns/1.0'}
GREEK_WORD = re.compile(r"[Ͱ-Ͽἀ-῿̀-ͯʼ’']+")

def fetch(url, name):
    path = SRC / name
    if not path.exists():
        print('fetching', url)
        SRC.mkdir(exist_ok=True)
        path.write_bytes(urllib.request.urlopen(url).read())
    return path

def nfc(s): return unicodedata.normalize('NFC', s)

def fold(s):
    """Accent-, breathing-, case- and elision-insensitive key for matching tokens and headwords."""
    s = unicodedata.normalize('NFD', s)
    return ''.join(c for c in s if unicodedata.category(c) in ('Ll', 'Lu')).lower().replace('ς', 'σ')

# ---------- lexica ----------
def load_defs(path):
    d = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        if '|' in line:
            k, v = line.split('|', 1)
            d.setdefault(nfc(k.lstrip('@')), v.strip())
    return d

def index_by(d, keyfn):
    idx = {}
    for k, v in d.items():
        idx.setdefault(keyfn(k), v)
    return idx

class Lexicon:
    def __init__(self, d):
        self.exact, self.lower, self.folded = d, index_by(d, str.lower), index_by(d, fold)
    def get(self, lemma):
        lemma = re.sub(r'\d+$', '', lemma)
        return self.exact.get(lemma) or self.lower.get(lemma.lower()) or self.folded.get(fold(lemma))

GRAMMAR_NOTE = re.compile(r'[Ͱ-Ͽἀ-῿]|\b(ipf|aor|fut|pf|plup|part|inf|opt|subj|imp|iter|pl|sg|du|gen|dat|acc|nom|voc|adv|adj|subst|epith|comp|sup)\b')

def short_gloss(lexica, lemma, depth=0):
    """First clean sense from the first lexicon that has one; entries that are grammatical notes
    (“ipf. iter. ἐρίζεσκον”) or cross-references are skipped or followed."""
    for lx in lexica:
        raw = lx.get(lemma)
        if not raw or raw == '@': continue
        see = re.match(r'see (?:\(\d\) )?[“"]([^”"]+)', raw)
        if see:
            if depth < 3 and (g := short_gloss(lexica, see.group(1), depth + 1)): return g
            continue
        s = re.sub(r'\(\d+\):?|\([^)]*\)|[“”"]', '', raw).strip(' ,;:.')
        items = [i.strip() for i in s.split(';')[0].split(',') if i.strip()]
        if not items or GRAMMAR_NOTE.search(items[0]): continue
        gloss = items[0]
        if len(items) > 1 and len(gloss) + len(items[1]) <= 18 and not GRAMMAR_NOTE.search(items[1]): gloss += ', ' + items[1]
        return gloss
    return ''

# ---------- Greek text + treebank ----------
def greek_lines(path):
    root = etree.parse(str(path)).getroot()
    etree.strip_elements(root, '{%s}note' % TEI['t'], with_tail=False)
    books = {}
    for div in root.iterfind('.//t:div[@type="textpart"]', TEI):
        if div.get('subtype', '').lower() != 'book': continue
        books[int(div.get('n'))] = [(int(l.get('n')), nfc(' '.join(''.join(l.itertext()).split())))
                                    for l in div.iterfind('.//t:l', TEI)]
    return books

def treebank_words(path):
    by_line, by_form = collections.defaultdict(list), collections.defaultdict(collections.Counter)
    for w in etree.parse(str(path)).getroot().iter('word'):
        form, lemma, postag = nfc(w.get('form') or ''), nfc(w.get('lemma') or ''), w.get('postag') or ''
        if w.get('artificial') or not GREEK_WORD.search(form) or postag.startswith('u'): continue
        m = re.search(r':(\d+)\.(\d+)$', w.get('cite') or '')
        if m: by_line[(int(m.group(1)), int(m.group(2)))].append((form, lemma, postag))
        if lemma: by_form[fold(form)][(lemma, postag)] += 1
    return by_line, by_form

def align(words, tb):
    """Map each Greek token to (lemma, postag) from the treebank words of the same line.
    The treebank splits crasis (οὐδʼ -> οὐ δʼ), so one token may absorb several treebank words."""
    gk, tk = [fold(w) for w in words], [fold(t[0]) for t in tb]
    out = [None] * len(words)
    for op, a1, a2, b1, b2 in difflib.SequenceMatcher(None, gk, tk, autojunk=False).get_opcodes():
        if op == 'equal':
            for i in range(a2 - a1): out[a1 + i] = tb[b1 + i][1:]
        elif op == 'replace':
            j = b1
            for i in range(a1, a2):
                k, acc = j, ''
                while k < b2 and len(acc) < len(gk[i]) and gk[i].startswith(acc + tk[k]): acc += tk[k]; k += 1
                if acc == gk[i] and k > j:
                    out[i] = (' '.join(t[1] for t in tb[j:k]), ' '.join(t[2] for t in tb[j:k])); j = k
    return out

def tokenize(text):
    """Split a verse into [form, lemma, postag, trailing punctuation] slots plus leading punctuation."""
    tokens, pre = [], ''
    for m in re.finditer(r'(\S+)', text):
        chunk = m.group(1)
        for wm in GREEK_WORD.finditer(chunk):
            tokens.append([wm.group(0), '', '', ''])
        if not tokens: pre += chunk
        else:
            tail = chunk[GREEK_WORD.search(chunk).end():] if GREEK_WORD.search(chunk) else chunk
            tokens[-1][3] += tail
    return pre, tokens

# ---------- translation ----------
def translation_blocks(path):
    root = etree.parse(str(path)).getroot()
    etree.strip_elements(root, '{%s}note' % TEI['t'], with_tail=False)
    books = {}
    for book in root.iterfind('.//t:div[@subtype="book"]', TEI):
        segs = []
        for card in book.iterfind('.//t:div[@subtype="card"]', TEI):
            html = etree.tostring(card, encoding='unicode', method='xml')
            html = re.sub(r'<quote[^>]*>', '“', html).replace('</quote>', '”')
            parts = re.split(r'<milestone[^>]*unit="line"[^>]*/>', html)
            starts = [int(card.get('n'))] + [int(n) for n in re.findall(r'<milestone[^>]*n="(\d+)"[^>]*unit="line"', html)]
            for start, part in zip(starts, parts):
                text = re.sub(r'<[^>]+>', '', part)
                paras = [' '.join(p.split()) for p in text.split('\n') if p.strip()]
                for k in range(len(paras) - 1, 0, -1):  # a closing quote mark on its own line belongs to the paragraph before
                    if not re.search(r'\w', paras[k]): paras[k - 1] += paras.pop(k)
                text = '\n'.join(paras)
                if text: segs.append((start, text))
        books[int(book.get('n'))] = sorted(segs)
    return books

# ---------- main ----------
def build():
    lexica = [Lexicon(load_defs(fetch(url, f'grc-{k}-defs.dat'))) for k, url in LEXICA.items()]
    curated = json.loads(CURATED.read_text(encoding='utf-8')) if CURATED.exists() else {}
    lemmas, index = collections.Counter(), {}
    for work, (grc, eng, tb) in WORKS.items():
        books = greek_lines(fetch(f'{PERSEUS}/canonical-greekLit/master/data/{grc}', Path(grc).name))
        by_line, by_form = treebank_words(fetch(f'{PERSEUS}/treebank_data/master/v2.1/Greek/texts/{tb}', tb))
        blocks = translation_blocks(fetch(f'{PERSEUS}/canonical-greekLit/master/data/{eng}', Path(eng).name))
        stats = collections.Counter()
        (OUT / work).mkdir(parents=True, exist_ok=True)
        for bn, lines in books.items():
            parsed = [(n,) + tokenize(text) for n, text in lines]
            tokens = [tok for _, _, toks in parsed for tok in toks]
            # whole-book alignment: treebank citations drift by a line in places, so per-line matching would miss
            tb = [w for key in sorted(k for k in by_line if k[0] == bn) for w in by_line[key]]
            for tok, hit in zip(tokens, align([t[0] for t in tokens], tb)):
                    if not hit or not hit[0]:
                        guess = by_form.get(fold(tok[0]))
                        hit = guess.most_common(1)[0][0] if guess else ('', '')
                        stats['guessed' if guess else 'unknown'] += 1
                    tok[1], tok[2] = hit
                    lemmas[tok[1]] += 1
                    for lemma in tok[1].split(): lemmas[lemma] += 0
                    stats['tokens'] += 1
            parsed = [{'n': n, 'pre': pre, 't': toks} for n, pre, toks in parsed]
            segs = blocks.get(bn, [(1, '')])
            out = []
            for i, (start, en) in enumerate(segs):
                end = segs[i + 1][0] - 1 if i + 1 < len(segs) else 10**6
                out.append({'from': start, 'to': min(end, lines[-1][0]), 'en': en,
                            'lines': [l for l in parsed if start <= l['n'] <= end]})
            (OUT / work / f'{bn}.json').write_text(json.dumps({'work': work, 'book': bn, 'blocks': out}, ensure_ascii=False, separators=(',', ':')))
            index.setdefault(work, {})[bn] = lines[-1][0]
        print(work, dict(stats), file=sys.stderr)
    dictionary = {}
    for lemma in lemmas:  # crasis tokens carry space-joined lemmas (οὐ δέ); gloss the fused word if a lexicon has it
        fused = lemma.replace(' ', '')
        gloss = curated.get(lemma) or curated.get(fused) or short_gloss(lexica, fused)
        if not gloss and ' ' in lemma: gloss = ' + '.join(dictionary.get(p, [''])[0] or short_gloss(lexica, p) for p in lemma.split())
        dictionary[lemma] = [gloss, lexica[0].get(fused) or '', lexica[1].get(fused) or '']
    for key, gloss in curated.items():  # part-of-speech specific entries like "ὁ|l"
        if '|' in key: dictionary[key] = [gloss, '', '']
    (OUT / 'dict.json').write_text(json.dumps(dictionary, ensure_ascii=False, separators=(',', ':')))
    (OUT / 'index.json').write_text(json.dumps(index))
    missing = [(l, c) for l, c in lemmas.most_common() if not dictionary[l][0]]
    print(f'{len(lemmas)} lemmas, {len(missing)} without gloss covering {sum(c for _, c in missing)} tokens', file=sys.stderr)
    if '--review' in sys.argv:
        for l, c in lemmas.most_common(int(sys.argv[sys.argv.index('--review') + 1])):
            print(c, l, '=>', dictionary[l][0], '||', dictionary[l][1][:90])

if __name__ == '__main__':
    build()
