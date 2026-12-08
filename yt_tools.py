"""YouTube creator tools integrated into NeonClipping:
- Hook scorer (21 formulas + 5-property panel)
- Title & thumbnail/heading pairing linter
- Dead-air, filler, and retake (EDL) detector
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
FORMULAS = json.loads((HERE / 'yt_hooks.json').read_text(encoding='utf-8'))['hooks']

FILLER = {'basically', 'actually', 'literally', 'just', 'really', 'very', 'so', 'kind', 'sort', 'like',
          'guys', 'hey', 'welcome', 'today', 'video', 'subscribe', 'channel'}
VAGUE_HOOK = {'amazing', 'incredible', 'insane', 'crazy', 'huge', 'massive', 'game', 'changer', 'secret',
              'powerful', 'ultimate', 'best', 'revolutionary', 'mind', 'blowing', 'unbelievable'}
CONCRETE = re.compile(r"\b(\d[\d,.]*\s?(%|k|m|x|s|m|h)?|\$\d|\d+\s?(second|minute|hour|day|week|month|year)s?)\b", re.I)
YOU = re.compile(r"\b(you|your|you're|youre|yourself)\b", re.I)
STAKE = re.compile(r"\b(lose|lost|wasting|waste|quit|fail|broke|cost|risk|before|stop|never|die|dying|dead)\b", re.I)
CURIOSITY = re.compile(r"\b(why|how|what|which|until|before|but|nobody|almost|except|reason|actually)\b", re.I)

FIX = {
    'SPECIFICITY': 'swap one adjective for a number, a name or a date',
    'ADDRESS': "say 'you' in the first six words",
    'STAKES': 'name what it costs them to keep doing it the current way',
    'CURIOSITY': 'cut the half of the sentence that answers itself',
    'BREVITY': '9 to 24 words. Read it out loud and stop where you run out of breath',
}

DESKTOP, MOBILE, HARD = 60, 40, 100
VAGUE_TITLE = {'amazing', 'incredible', 'insane', 'crazy', 'huge', 'massive', 'ultimate', 'best', 'powerful',
               'secret', 'revolutionary', 'mindblowing', 'epic', 'perfect', 'complete', 'everything'}
STOP = {'the', 'a', 'an', 'of', 'for', 'to', 'in', 'on', 'and', 'or', 'is', 'are', 'with', 'your', 'you', 'my', 'i',
        'this', 'that', 'it', 'how', 'what', 'why'}

FILLER_ONLY = re.compile(r"^[\s,.-]*((um+|uh+|er+|ah+|so|okay|ok|right|yeah|like|anyway|basically|"
                         r"actually|you know|i mean|let me see|hold on)[\s,.-]*)+$", re.I)


def _hook_words(t):
    return re.findall(r"[a-z0-9'%$.]+", t.lower())


def score_hook(text):
    """Score a YouTube hook/heading across 5 properties and match against 21 formulas."""
    t = str(text or '').strip()
    if not t:
        return {'hook': '', 'properties': {}, 'verdict': 0, 'band': 'WEAK', 'formula': 'Unclassified', 'matched': 0,
                'weakest': 'SPECIFICITY', 'tip': FIX['SPECIFICITY']}
    w = _hook_words(t)
    nums = len(CONCRETE.findall(t))
    vague = sum(1 for x in w if x in VAGUE_HOOK)
    filler = sum(1 for x in w if x in FILLER)
    spec = max(0, min(100, 34 + nums * 22 - vague * 16 - filler * 5 + min(18, 6 * sum(1 for x in t.split()[1:] if x[:1].isupper()))))
    addr = max(0, min(100, 26 + len(YOU.findall(t)) * 20 + (30 if YOU.search(' '.join(t.split()[:6])) else 0)))
    stak = max(0, min(100, 22 + len(STAKE.findall(t)) * 26 + (14 if CONCRETE.search(t) else 0)))
    curi = max(0, min(100, 24 + len(CURIOSITY.findall(t)) * 17 + (18 if t.endswith('?') else 0)
                       - (18 if re.search(r"\b(because|so that|which means)\b", t, re.I) else 0)))
    n = len(w)
    brev = 0 if n == 0 else (100 if 9 <= n <= 24 else (max(30, 100 - (9 - n) * 11) if n < 9 else max(10, 100 - (n - 24) * 7)))
    parts = {'SPECIFICITY': spec, 'ADDRESS': addr, 'STAKES': stak, 'CURIOSITY': curi, 'BREVITY': brev}
    vals = list(parts.values())
    verdict = round(0.6 * (sum(vals) / len(vals)) + 0.4 * min(vals))
    best, hits = None, 0
    for f in FORMULAS:
        m = sum(1 for p in f['match'] if re.search(p, t, re.I))
        if m > hits:
            best, hits = f, m
    band = 'STRONG' if verdict >= 72 else ('WORKABLE' if verdict >= 55 else 'WEAK')
    low = min(parts, key=parts.get)
    return {
        'hook': t,
        'properties': parts,
        'verdict': verdict,
        'band': band,
        'formula': best['name'] if best else 'Unclassified',
        'matched': hits,
        'weakest': low,
        'tip': FIX[low],
    }


def _title_words(t):
    return re.findall(r"[a-z0-9']+", t.lower())


def lint_title(title, thumb=None):
    """Lint a YouTube title and optional thumbnail/heading pairing."""
    t = str(title or '').strip()
    n = len(t)
    issues, good = [], []
    if n > HARD:
        issues.append(['length', f"{n} characters - YouTube's hard limit is {HARD}"])
    elif n > DESKTOP:
        issues.append(['length', f'{n} characters - desktop search cuts near {DESKTOP}'])
    else:
        good.append(f'{n} characters, inside the {DESKTOP}-character desktop cut')
    if n > MOBILE:
        head = t[:MOBILE].rsplit(' ', 1)[0]
        issues.append(['mobile', f'a mobile feed shows about "{head}..." - check the subject survives'])
    caps = [w for w in t.split() if len(w) > 2 and w.isupper()]
    if len(caps) > 2:
        issues.append(['shouting', f'{len(caps)} all-caps words - two is the ceiling before it reads as spam'])
    elif caps:
        good.append(f'{len(caps)} all-caps word for emphasis')
    v = [w for w in _title_words(t) if w in VAGUE_TITLE]
    if v:
        issues.append(['vague', f"{', '.join(sorted(set(v)))} - swap for a number, a name or a date"])
    nums = re.findall(r"\d[\d,.]*%?", t)
    if nums:
        good.append(f"carries a concrete figure ({', '.join(nums[:3])})")
    else:
        issues.append(['no-number', 'no number, date or name - the most reliable single fix'])
    if t.endswith('?'):
        good.append('open question in the title')
    front = [w for w in _title_words(t)[:3] if w not in STOP]
    if not front:
        issues.append(['front-load', 'the first three words are all filler - move the subject forward'])
    thumb = str(thumb or '').strip()
    if thumb:
        tw, hw = set(_title_words(t)) - STOP, set(_title_words(thumb)) - STOP
        shared = tw & hw
        if shared:
            issues.append(['duplicate', f"thumbnail repeats the title on {', '.join(sorted(shared))} - the thumbnail should say what the title does not"])
        else:
            good.append('thumbnail and title carry different words')
        if len(_title_words(thumb)) > 4:
            issues.append(['thumb-length', f'{len(_title_words(thumb))} words on the thumbnail - three is the ceiling at feed size'])
    score = max(0, min(100, 100 - 14 * len(issues) + 4 * len(good)))
    return {'title': t, 'chars': n, 'score': score, 'issues': issues, 'good': good}


def _norm(t):
    return re.sub(r"[^a-z ]", '', t.lower()).split()


def analyze_deadair(words, floor=0.45):
    """Build an edit decision list (DEAD gaps, FILLER cues, REPEAT restarts) from word-level timings."""
    items = sorted(
        [(float(w['start']), float(w['end']), str(w.get('text') or '').strip())
         for w in (words or []) if w.get('text') and float(w['end']) > float(w['start'])],
        key=lambda x: x[0],
    )
    if not items:
        return {'duration': 0.0, 'cuts': [], 'removed': 0.0, 'out': 0.0}
    cues = []
    cur_s, cur_e, cur_t = items[0][0], items[0][1], [items[0][2]]
    for s, e, t in items[1:]:
        if s - cur_e > 0.25 or (cur_t and cur_t[-1][-1:] in '.?!'):
            cues.append((cur_s, cur_e, ' '.join(cur_t)))
            cur_s, cur_e, cur_t = s, e, [t]
        else:
            cur_e = max(cur_e, e)
            cur_t.append(t)
    cues.append((cur_s, cur_e, ' '.join(cur_t)))

    dur = cues[-1][1]
    cuts = []
    for i, (s, e, t) in enumerate(cues):
        if FILLER_ONLY.match(t):
            cuts.append({'kind': 'FILLER', 'start': round(s, 3), 'end': round(e, 3), 'why': t.strip()[:48]})
        if i:
            gap = s - cues[i - 1][1]
            if gap > floor:
                keep = floor / 2
                cuts.append({'kind': 'DEAD', 'start': round(cues[i - 1][1] + keep, 3),
                             'end': round(s - keep, 3), 'why': f'{gap:.2f}s gap'})
        if t.strip() and not FILLER_ONLY.match(t):
            j = i - 1
            while j >= 0 and (FILLER_ONLY.match(cues[j][2]) or not cues[j][2].strip()):
                j -= 1
            if j >= 0:
                a1, b1 = _norm(cues[j][2])[:5], _norm(t)[:5]
                if len(a1) >= 3 and a1 == b1:
                    cuts.append({'kind': 'REPEAT', 'start': round(cues[j][0], 3), 'end': round(cues[j][1], 3),
                                 'why': f'restart of "{" ".join(a1)}"'})
    cuts = [c for c in cuts if c['end'] > c['start']]
    cuts.sort(key=lambda c: c['start'])
    removed = sum(c['end'] - c['start'] for c in cuts)
    return {'duration': round(dur, 3), 'cuts': cuts, 'removed': round(removed, 3), 'out': round(max(0.0, dur - removed), 3)}


def attach(app):
    from fastapi import HTTPException

    @app.post('/yt/hook-score')
    def yt_hook_score(body: dict):
        text = str(body.get('text') or '').strip()
        if not text:
            raise HTTPException(400, 'Enter a hook line first.')
        return score_hook(text[:400])

    @app.post('/yt/title-lint')
    def yt_title_lint(body: dict):
        title = str(body.get('title') or '').strip()
        if not title:
            raise HTTPException(400, 'Enter a title first.')
        return lint_title(title[:200], str(body.get('thumb') or '')[:120] or None)

    @app.post('/yt/deadair')
    def yt_deadair(body: dict):
        words = body.get('words') or []
        try:
            floor = max(0.2, min(2.0, float(body.get('floor', 0.45))))
        except (TypeError, ValueError):
            raise HTTPException(400, 'Floor must be a number.')
        return analyze_deadair(words, floor=floor)
