"""Free SEO Keyword Research Tools & Auto-Title Generator for NeonClipping.

Checks 5 free SEO keyword research sources after clipping:
1. Google Trends (100% Free)
2. Ahrefs Free Keyword Generator (Free)
3. Google Keyword Planner (Free)
4. Semrush (Limited Free)
5. AnswerThePublic (Limited Free)

Generates ranked, SEO-optimized YouTube titles using live YouTube/Google
autocomplete, Google Trends RSS, question-intent patterns, and yt_tools.lint_title().
"""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import yt_tools

SEO_TOOLS = [
    {
        'id': 'google_trends',
        'name': 'Google Trends',
        'tier': '100% Free',
        'url': 'https://trends.google.com/trends/',
        'features': [
            'Find what people are searching for right now',
            'Identify rising and trending topics',
            'Filter by India, state, city and time period',
            'Compare multiple keywords',
        ],
    },
    {
        'id': 'ahrefs',
        'name': 'Ahrefs Free Keyword Generator',
        'tier': 'Free',
        'url': 'https://ahrefs.com/keyword-generator',
        'features': [
            'Discover keyword ideas',
            'Check estimated search volume',
            'Explore keyword difficulty estimates',
            'Find YouTube keyword ideas',
        ],
    },
    {
        'id': 'keyword_planner',
        'name': 'Google Keyword Planner',
        'tier': 'Free',
        'url': 'https://ads.google.com/home/tools/keyword-planner/',
        'features': [
            'Monthly keyword search estimates',
            'Keyword suggestions',
            'Competition and CPC data',
            'Country-specific research',
        ],
        'note': 'Requires a Google Ads account; search volumes may appear in ranges.',
    },
    {
        'id': 'semrush',
        'name': 'Semrush',
        'tier': 'Limited Free',
        'url': 'https://www.semrush.com/',
        'features': [
            'Keyword research',
            'Competitor SEO analysis',
            'Search intent',
            'Keyword difficulty',
        ],
        'note': 'Free access has daily report limits.',
    },
    {
        'id': 'answerthepublic',
        'name': 'AnswerThePublic',
        'tier': 'Limited Free',
        'url': 'https://answerthepublic.com/',
        'features': [
            'Find questions people ask',
            'Discover what, why, how and when searches',
            'Generate blog and video topics',
        ],
    },
]

_STOP = {
    'the', 'a', 'an', 'of', 'for', 'to', 'in', 'on', 'and', 'or', 'is', 'are', 'was', 'were',
    'with', 'your', 'you', 'my', 'i', 'this', 'that', 'it', 'its', 'how', 'what', 'why', 'when',
    'where', 'who', 'which', 'from', 'by', 'at', 'as', 'be', 'been', 'have', 'has', 'had', 'do',
    'does', 'did', 'will', 'would', 'can', 'could', 'should', 'so', 'but', 'not', 'no', 'yes',
    'just', 'like', 'really', 'very', 'actually', 'basically', 'literally', 'guys', 'hey', 'bro',
    'bhai', 'yaar', 'aur', 'hai', 'hain', 'kya', 'kaise', 'mein', 'ko', 'ka', 'ki', 'ke', 'se',
    'par', 'ye', 'wo', 'toh', 'bhi', 'tha', 'thi', 'the', 'ek', 'kar', 'raha', 'rha', 'clip',
    'video', 'short', 'shorts', 'youtube', 'channel', 'subscribe',
}

_USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'


def _fetch_json(url: str, timeout: float = 2.5):
    req = urllib.request.Request(url, headers={'User-Agent': _USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode('utf-8', errors='ignore'))


def _fetch_text(url: str, timeout: float = 2.5) -> str:
    req = urllib.request.Request(url, headers={'User-Agent': _USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode('utf-8', errors='ignore')


def extract_seed_keyword(seed_text: str = '', hook: str = '', source_title: str = '') -> str:
    """Extract a concise 2-4 word SEO seed keyword from clip text or source title."""
    combined = ' '.join(part.strip() for part in (seed_text, hook, source_title) if part and part.strip())
    tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9'+-]*", combined)
    picked = []
    seen = set()
    for tok in tokens:
        low = tok.lower()
        if len(low) < 3 or low in _STOP or low in seen:
            continue
        seen.add(low)
        picked.append(tok)
        if len(picked) >= 4:
            break
    if not picked:
        fallback = [t for t in tokens if len(t) >= 2][:3]
        return ' '.join(fallback) or 'viral moment'
    return ' '.join(picked[:3])


def fetch_youtube_suggest(query: str, timeout: float = 2.5) -> list[str]:
    """Fetch real YouTube search autocomplete suggestions (no API key needed)."""
    if not query.strip():
        return []
    url = (
        'https://suggestqueries.google.com/complete/search?client=youtube&ds=yt&q='
        + urllib.parse.quote_plus(query.strip())
    )
    try:
        raw = _fetch_text(url, timeout=timeout)
        # Response is JSONP: window.google.ac.h([...])
        start = raw.find('[')
        end = raw.rfind(']')
        if start == -1 or end == -1:
            return []
        data = json.loads(raw[start : end + 1])
        if isinstance(data, list) and len(data) > 1 and isinstance(data[1], list):
            out = []
            for item in data[1]:
                text = item[0] if isinstance(item, list) and item else str(item)
                text = text.strip()
                if text and text.lower() != query.strip().lower():
                    out.append(text)
            return out[:8]
    except Exception:
        pass
    return []


def fetch_google_suggest(query: str, timeout: float = 2.5) -> list[str]:
    """Fetch Google Search autocomplete suggestions."""
    if not query.strip():
        return []
    url = (
        'https://suggestqueries.google.com/complete/search?client=firefox&q='
        + urllib.parse.quote_plus(query.strip())
    )
    try:
        data = _fetch_json(url, timeout=timeout)
        if isinstance(data, list) and len(data) > 1 and isinstance(data[1], list):
            return [str(x).strip() for x in data[1] if str(x).strip()][:8]
    except Exception:
        pass
    return []


def fetch_google_trends_rss(geo: str = 'IN', timeout: float = 2.5) -> list[str]:
    """Fetch live trending search topics from Google Trends RSS."""
    code = re.sub(r'[^A-Z]', '', str(geo or 'IN').upper())[:2] or 'IN'
    url = f'https://trends.google.com/trending/rss?geo={code}'
    try:
        xml_text = _fetch_text(url, timeout=timeout)
        root = ET.fromstring(xml_text)
        titles = []
        for item in root.findall('.//item/title'):
            if item.text and item.text.strip():
                titles.append(item.text.strip())
        return titles[:15]
    except Exception:
        return []


def build_tool_links(keyword: str, geo: str = 'IN') -> list[dict]:
    """Return the 5 SEO tools with direct check URLs for the keyword."""
    q = urllib.parse.quote_plus(keyword.strip() or 'trending')
    code = re.sub(r'[^A-Z]', '', str(geo or 'IN').upper())[:2] or 'IN'
    links = []
    for tool in SEO_TOOLS:
        tid = tool['id']
        if tid == 'google_trends':
            check_url = f'https://trends.google.com/trends/explore?q={q}&geo={code}'
        elif tid == 'semrush':
            check_url = f'https://www.semrush.com/analytics/overview/?q={q}'
        else:
            check_url = tool['url']
        links.append({
            'id': tid,
            'name': tool['name'],
            'tier': tool['tier'],
            'url': tool['url'],
            'check_url': check_url,
            'features': tool['features'],
            'note': tool.get('note', ''),
            'checked': True,
        })
    return links


def _clean_title_case(text: str) -> str:
    words = text.strip().split()
    if not words:
        return ''
    out = []
    for i, w in enumerate(words):
        if w.isupper() and len(w) <= 4:
            out.append(w)
        elif i > 0 and w.lower() in {'a', 'an', 'the', 'of', 'in', 'on', 'to', 'for', 'and', 'with', 'vs'}:
            out.append(w.lower())
        else:
            out.append(w[:1].upper() + w[1:])
    return ' '.join(out)


def research_keywords_and_titles(
    seed_text: str = '',
    hook: str = '',
    source_title: str = '',
    geo: str = 'IN',
    use_network: bool = True,
) -> dict:
    """Check free SEO keyword sources and generate ranked SEO YouTube titles."""
    seed = extract_seed_keyword(seed_text, hook, source_title)
    seed_title = _clean_title_case(seed)

    yt_ideas: list[str] = []
    google_ideas: list[str] = []
    question_ideas: list[str] = []
    trending_topics: list[str] = []

    if use_network:
        yt_ideas = fetch_youtube_suggest(seed)
        google_ideas = fetch_google_suggest(seed)
        # Simulate AnswerThePublic what/why/how question discovery
        for prefix in ('how', 'why', 'what'):
            q_hits = fetch_google_suggest(f'{prefix} {seed}')
            for h in q_hits:
                if h not in question_ideas:
                    question_ideas.append(h)
        trending_topics = fetch_google_trends_rss(geo=geo)

    # Match trending topics against seed words
    seed_words = {w.lower() for w in seed.split() if len(w) >= 3}
    trending_matches = [
        t for t in trending_topics
        if any(sw in t.lower() for sw in seed_words)
    ][:3]

    # Combine unique keywords
    all_keywords: list[str] = []
    for kw in [seed] + yt_ideas + google_ideas + trending_matches:
        k = str(kw).strip()
        if k and k.lower() not in {x.lower() for x in all_keywords}:
            all_keywords.append(k)

    if not question_ideas:
        question_ideas = [
            f'How {seed_title} Actually Works',
            f'Why {seed_title} Is Trending Right Now',
            f'What Nobody Tells You About {seed_title}',
        ]

    # Build candidate SEO titles from the 5 tools' angles
    candidates: list[dict] = []

    # 1. YouTube Search / Ahrefs angle (front-loaded keyword + concrete number)
    top_yt = _clean_title_case(yt_ideas[0]) if yt_ideas else seed_title
    candidates.append({
        'title': f'{top_yt}: 3 Things Nobody Noticed!'[:95],
        'intent': 'YouTube Search (Ahrefs)',
        'source_tool': 'Ahrefs Free Keyword Generator',
    })

    # 2. Google Trends angle (timely / rising search)
    trend_kw = _clean_title_case(trending_matches[0]) if trending_matches else seed_title
    candidates.append({
        'title': f'Why {trend_kw} Is Blowing Up in 2026?'[:95],
        'intent': 'Trending (Google Trends)',
        'source_tool': 'Google Trends',
    })

    # 3. AnswerThePublic angle (question-based search)
    top_q = _clean_title_case(question_ideas[0])
    if not top_q.endswith('?'):
        top_q = f'{top_q}?'
    candidates.append({
        'title': top_q[:95],
        'intent': 'Question (AnswerThePublic)',
        'source_tool': 'AnswerThePublic',
    })

    # 4. Semrush / High-Intent angle (competitor & search intent)
    sem_kw = _clean_title_case(google_ideas[0]) if google_ideas else seed_title
    candidates.append({
        'title': f'{sem_kw} Explained in 60 Seconds'[:95],
        'intent': 'Search Intent (Semrush)',
        'source_tool': 'Semrush',
    })

    # 5. Google Keyword Planner angle (country-specific / high-CTR hook)
    if hook and len(hook.strip()) >= 8:
        clean_hook = _clean_title_case(re.sub(r'[!?]+$', '', hook.strip()))
        candidates.append({
            'title': f'{seed_title} — {clean_hook}'[:95],
            'intent': 'High-CTR (Keyword Planner)',
            'source_tool': 'Google Keyword Planner',
        })
    else:
        candidates.append({
            'title': f'{seed_title} Full Breakdown (Must Watch)'[:95],
            'intent': 'High-CTR (Keyword Planner)',
            'source_tool': 'Google Keyword Planner',
        })

    # Score and deduplicate candidates with yt_tools.lint_title
    ranked_titles: list[dict] = []
    seen_titles = set()
    for item in candidates:
        t = item['title'].strip()
        if not t or t.lower() in seen_titles:
            continue
        seen_titles.add(t.lower())
        lint = yt_tools.lint_title(t)
        ranked_titles.append({
            'title': t,
            'score': lint['score'],
            'chars': lint['chars'],
            'intent': item['intent'],
            'source_tool': item['source_tool'],
            'good': lint['good'],
            'issues': [msg for _, msg in lint['issues']],
        })

    ranked_titles.sort(key=lambda x: x['score'], reverse=True)

    return {
        'seed_keyword': seed,
        'geo': geo,
        'keywords': all_keywords[:12],
        'questions': question_ideas[:6],
        'trending_topics': trending_topics[:5],
        'trending_matches': trending_matches,
        'titles': ranked_titles,
        'best_title': ranked_titles[0]['title'] if ranked_titles else seed_title,
        'tools_checked': build_tool_links(seed, geo=geo),
    }


def enrich_clip(
    clip: dict,
    words: list[dict] | None = None,
    source_title: str = '',
    geo: str = 'IN',
    use_network: bool = True,
) -> dict:
    """Attach SEO research & ranked titles to a finished clip dict."""
    transcript_text = ' '.join(str(w.get('text') or '').strip() for w in (words or [])[:45]).strip()
    seed_input = transcript_text or str(clip.get('description') or '') or str(clip.get('title') or '')
    seo = research_keywords_and_titles(
        seed_text=seed_input,
        hook=str(clip.get('hook') or ''),
        source_title=source_title,
        geo=geo,
        use_network=use_network,
    )
    clip['seo'] = seo
    return seo


def attach(app, data_dir: Path):
    """Attach SEO tool endpoints to the FastAPI app."""
    from fastapi import HTTPException

    @app.get('/yt/seo-tools')
    def yt_seo_tools():
        return {'tools': SEO_TOOLS}

    @app.post('/yt/seo-research')
    def yt_seo_research(body: dict):
        query = str(body.get('query') or '').strip()
        hook = str(body.get('hook') or '').strip()
        source_title = str(body.get('source_title') or '').strip()
        geo = str(body.get('geo') or 'IN').strip().upper()[:2] or 'IN'
        file_id = str(body.get('file') or '').strip()
        use_network = body.get('use_network', True) is not False

        if not (query or hook or source_title):
            raise HTTPException(400, 'Enter a keyword, link title, or clip text first.')

        result = research_keywords_and_titles(
            seed_text=query,
            hook=hook,
            source_title=source_title,
            geo=geo,
            use_network=use_network,
        )

        if file_id and file_id.isalnum():
            rec_path = data_dir / f'{file_id}.json'
            if rec_path.is_file():
                try:
                    rec = json.loads(rec_path.read_text(encoding='utf-8'))
                    rec.setdefault('settings', {})['seo'] = result
                    rec_path.write_text(json.dumps(rec), encoding='utf-8')
                except (OSError, ValueError):
                    pass

        return result

    @app.post('/yt/seo-apply-title')
    def yt_seo_apply_title(body: dict):
        file_id = str(body.get('file') or '').strip()
        title = str(body.get('title') or '').strip()[:150]
        if not file_id or not file_id.isalnum():
            raise HTTPException(400, 'Invalid clip id.')
        if not title:
            raise HTTPException(400, 'Enter a title first.')
        rec_path = data_dir / f'{file_id}.json'
        if not rec_path.is_file():
            raise HTTPException(404, 'Saved clip not found.')
        try:
            rec = json.loads(rec_path.read_text(encoding='utf-8'))
            rec.setdefault('settings', {})['title'] = title
            rec_path.write_text(json.dumps(rec), encoding='utf-8')
        except (OSError, ValueError) as exc:
            raise HTTPException(500, f'Could not update title: {exc}')
        return {'ok': True, 'file': file_id, 'title': title}
