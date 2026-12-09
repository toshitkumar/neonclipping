"""Monetization helpers: affiliate/sponsor link injection and YouTube analytics feedback into learn.py."""
import json
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from fastapi import HTTPException

DEFAULTS = {
    'auto_append': False,
    'affiliate_links': [],
    'sponsor_disclosure': '',
    'cta_line': '',
}


def _file(data):
    return Path(data) / 'preferences' / 'monetize.json'


def _synced_file(data):
    return Path(data) / 'preferences' / 'monetize_synced.json'


def read(data):
    try:
        cfg = json.loads(_file(data).read_text(encoding='utf-8'))
    except (OSError, ValueError, TypeError):
        cfg = {}
    return {**DEFAULTS, **(cfg if isinstance(cfg, dict) else {})}


def _clean_url(raw, utm_source='', utm_campaign=''):
    url = str(raw or '').strip()
    if not url:
        return ''
    p = urlparse(url)
    if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password or len(url) > 500:
        raise ValueError(f'Invalid affiliate URL: {url[:80]}')
    query = dict(parse_qsl(p.query, keep_blank_values=True))
    if utm_source:
        query.setdefault('utm_source', utm_source)
    if utm_campaign:
        query.setdefault('utm_campaign', utm_campaign)
    return urlunparse((p.scheme, p.netloc, p.path, p.params, urlencode(query), p.fragment))


def validate(body):
    if not isinstance(body, dict):
        raise ValueError('Settings must be a JSON object.')
    out = {}
    if 'auto_append' in body:
        out['auto_append'] = bool(body.get('auto_append'))
    if 'sponsor_disclosure' in body:
        out['sponsor_disclosure'] = str(body.get('sponsor_disclosure') or '').strip()[:300]
    if 'cta_line' in body:
        out['cta_line'] = str(body.get('cta_line') or '').strip()[:300]
    if 'affiliate_links' in body:
        raw_links = body.get('affiliate_links') or []
        if not isinstance(raw_links, list):
            raise ValueError('affiliate_links must be a list.')
        cleaned = []
        for item in raw_links[:10]:
            if not isinstance(item, dict):
                continue
            label = str(item.get('label') or '').strip()[:80]
            utm_source = str(item.get('utm_source') or '').strip()[:60]
            utm_campaign = str(item.get('utm_campaign') or '').strip()[:60]
            url = _clean_url(item.get('url'), utm_source=utm_source, utm_campaign=utm_campaign)
            if url:
                cleaned.append({
                    'label': label or 'Link',
                    'url': url,
                    'utm_source': utm_source,
                    'utm_campaign': utm_campaign,
                })
        out['affiliate_links'] = cleaned
    return out


def save(data, body):
    cfg = {**read(data), **validate(body)}
    target = _file(data)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(cfg, indent=2), encoding='utf-8')
    return cfg


def apply_monetization(description, data, force=False):
    """Append configured affiliate links, sponsor disclosure, and CTA to a clip description."""
    base = str(description or '').strip()
    cfg = read(data)
    if not force and not cfg.get('auto_append'):
        return base
    blocks = []
    if cfg.get('cta_line') and cfg['cta_line'] not in base:
        blocks.append(cfg['cta_line'])
    links = [f"{item['label']}: {item['url']}" for item in (cfg.get('affiliate_links') or []) if item.get('url') and item['url'] not in base]
    if links:
        blocks.append('\n'.join(links))
    if cfg.get('sponsor_disclosure') and cfg['sponsor_disclosure'] not in base:
        blocks.append(cfg['sponsor_disclosure'])
    if not blocks:
        return base[:5000]
    joined = (base + '\n\n' if base else '') + '\n\n'.join(blocks)
    return joined[:5000]


def _performance_rating(stats):
    """Map YouTube video statistics (views, likes, comments) to a 1..5 rating for learn.py."""
    views = max(0, int(stats.get('views') or 0))
    likes = max(0, int(stats.get('likes') or 0))
    comments = max(0, int(stats.get('comments') or 0))
    if views < 20:
        return None
    engagement = (likes + 2 * comments) / max(1, views)
    score = 0.0
    score += 2.0 if views >= 10000 else (1.5 if views >= 2000 else (1.0 if views >= 500 else 0.5))
    score += 2.0 if engagement >= 0.06 else (1.5 if engagement >= 0.03 else (1.0 if engagement >= 0.015 else 0.5))
    return max(1, min(5, round(1 + score)))


def sync_youtube_performance(data):
    """Fetch live YouTube metrics for published clips and feed ratings into learn.py."""
    import learn
    import social

    try:
        synced = set(json.loads(_synced_file(data).read_text(encoding='utf-8')))
    except (OSError, ValueError, TypeError):
        synced = set()

    count = 0
    latest_summary = None
    with social.connect(data) as db:
        rows = db.execute(
            "SELECT clip, external FROM posts WHERE platform='youtube' AND status='published' AND external IS NOT NULL"
        ).fetchall()

    for row in rows:
        external = row['external']
        clip_id = row['clip']
        if not external or external in synced:
            continue
        stats = social.metrics('youtube', external)
        rating = _performance_rating(stats)
        if rating is None:
            continue
        rec_path = Path(data) / f'{clip_id}.json'
        if not rec_path.is_file():
            continue
        try:
            rec = json.loads(rec_path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        features = (rec.get('settings') or {}).get('features') or {}
        if not features:
            continue
        latest_summary = learn.record(
            data,
            clip_id,
            rating,
            features,
            extra={'source': 'youtube_analytics', 'external': external, 'views': stats.get('views', 0)},
        )
        synced.add(external)
        count += 1

    sf = _synced_file(data)
    sf.parent.mkdir(parents=True, exist_ok=True)
    sf.write_text(json.dumps(sorted(synced)), encoding='utf-8')
    return {'synced': count, 'summary': latest_summary}


def attach(app, data):
    @app.get('/monetize/settings')
    def monetize_get():
        return read(data)

    @app.post('/monetize/settings')
    def monetize_set(b: dict):
        try:
            return save(data, b)
        except ValueError as e:
            raise HTTPException(400, str(e))

    @app.post('/monetize/preview')
    def monetize_preview(b: dict):
        return {'description': apply_monetization(b.get('description', ''), data, force=True)}

    @app.post('/monetize/sync-analytics')
    def monetize_sync():
        try:
            return sync_youtube_performance(data)
        except Exception as e:
            raise HTTPException(400, str(e))
