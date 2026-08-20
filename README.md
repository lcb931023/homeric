# Ὁμηρικά · Homeric

A reader for the *Iliad* and the *Odyssey*: the Greek with a short English gloss under every word, A. T. Murray's
translation alongside in five-line blocks, and a tap-for-detail dock with the lemma, full parsing and the
Autenrieth / Middle Liddell entries. Sibling of [chikugo](https://github.com/lcb931023/chikugo), but nothing is
generated live — every lookup is a local dictionary hit, so the site is static and works offline once cached.

## Run it

```bash
python3 -m http.server 8000     # then open http://localhost:8000
```

`index.html` fetches `data/<work>/<book>.json` and `data/dict.json`, so it needs to be served rather than
opened as a file. Deep links: `#iliad/1`, `#odyssey/12/200` (work / book / line); the hash follows you as you
scroll, so a reload or a copied link returns to the same verse. Sources and licenses live behind **About** in the nav.

## Rebuild the data

```bash
pip install lxml
python3 tools/build.py            # downloads sources into sources/ (cached), writes data/
python3 tools/build.py --review 300   # also print the 300 commonest lemmas with their glosses
```

The build:

1. takes the verse text from Perseus' Monro–Allen edition and tokenises each line;
2. aligns the tokens to the Ancient Greek Dependency Treebank, which supplies a lemma and a nine-slot
   morphology tag for every word (crasis such as οὐδʼ → οὐ + δʼ is merged back and glossed as one word);
3. cuts Murray's prose at the Loeb five-line markers so each block of Greek sits beside its translation;
4. builds `dict.json`: a hand-written gloss for the ~450 commonest lemmas (`tools/glosses.json`, with
   part-of-speech-specific entries such as `ὁ|l` "the" vs `ὁ|p` "he/she/it"), otherwise the first clean sense
   of Autenrieth's *Homeric Dictionary*, falling back to the Intermediate Liddell–Scott. Both full short
   definitions are kept for the dock.

Alignment covers 99.9 % of the Iliad's and 99.5 % of the Odyssey's ~199k tokens directly; the rest are filled
from the most frequent analysis of the same form elsewhere in Homer. A few hundred tokens still have no gloss
(mostly garbled treebank lemmas) and show as "—".

## Sources and licenses

| Layer | Source | License |
|---|---|---|
| Greek text | *Homeri Opera*, ed. Monro & Allen (Oxford 1920), [PerseusDL/canonical-greekLit](https://github.com/PerseusDL/canonical-greekLit) `perseus-grc2` | CC BY-SA 4.0 |
| Translation | A. T. Murray, Loeb (*Odyssey* 1919, *Iliad* 1924), same repo, `perseus-eng3` | CC BY-SA 4.0 |
| Lemmas, morphology | [Ancient Greek Dependency Treebank 2.1](https://github.com/PerseusDL/treebank_data) (Perseus / Leipzig) | CC BY-SA 3.0 US |
| Glosses | Autenrieth, *A Homeric Dictionary* (1891); Liddell–Scott, *An Intermediate Greek-English Lexicon* (1889); digitised by Perseus, short definitions as packaged by the [Alpheios Project](https://alpheios.net) | CC BY-SA 3.0 US |

The same texts are what [alpheios.net's reader](https://www.alpheios.net/alpheios-texts/Perseus.text.1999.01.0135/book1_card1.html)
shows under CC BY-NC-SA 3.0; this project takes them from Perseus' GitHub editions, which carry the
non-NC CC BY-SA 4.0. Everything in `data/` and `tools/glosses.json` is therefore redistributed under
**CC BY-SA 4.0** with the attributions above. The code (`index.html`, `tools/build.py`) is MIT.

## Deploy to GitHub Pages

```bash
git init -b main && git add . && git commit -m "Homeric: interlinear Iliad and Odyssey reader"
gh repo create homeric --public --source=. --push
gh api -X POST repos/{owner}/homeric/pages -f 'source[branch]=main' -f 'source[path]=/'
```

`sources/` (≈45 MB of raw XML) is git-ignored; the build re-downloads it.
