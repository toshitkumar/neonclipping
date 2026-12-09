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


def _profiles_file(data):
    return Path(data) / 'preferences' / 'profiles.json'


def list_profiles(data):
    try:
        raw = json.loads(_profiles_file(data).read_text(encoding='utf-8'))
        return raw if isinstance(raw, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def save_profile(data, name, settings):
    clean_name = ' '.join(str(name or '').split())[:40]
    if not clean_name:
        raise ValueError('Enter a profile name.')
    if not isinstance(settings, dict):
        raise ValueError('Profile settings must be an object.')
    profiles = list_profiles(data)
    allowed_keys = ('layout', 'aspect', 'resolution', 'fps', 'top', 'caption_style', 'language', 'monetize')
    profiles[clean_name] = {k: settings[k] for k in allowed_keys if k in settings}
    fp = _profiles_file(data)
    fp.parent.mkdir(parents=True, exist_ok=True)
    fp.write_text(json.dumps(profiles, indent=2), encoding='utf-8')
    return {'name': clean_name, 'profiles': profiles}


def delete_profile(data, name):
    profiles = list_profiles(data)
    profiles.pop(name, None)
    fp = _profiles_file(data)
    fp.parent.mkdir(parents=True, exist_ok=True)
    fp.write_text(json.dumps(profiles, indent=2), encoding='utf-8')
    return {'profiles': profiles}


def build_media_kit(data, channel_name=''):
    """Build a sponsor media kit and suggested rate card from synced YouTube analytics & local library."""
    import learn
    data = Path(data)
    cfg = read(data)
    rows = [r for r in learn.ratings(data) if r.get('source') == 'youtube_analytics']
    clips_total = len(list(data.glob('*.json')))
    views = [int(r.get('views') or 0) for r in rows]
    total_views = sum(views)
    avg_views = round(total_views / len(views)) if views else 0
    low_rate = max(50, round((avg_views / 1000.0) * 15 / 10) * 10) if avg_views else 50
    high_rate = max(low_rate + 25, round((avg_views / 1000.0) * 35 / 10) * 10) if avg_views else 150
    return {
        'channel_name': str(channel_name or '').strip() or 'Creator Channel',
        'exported_clips': clips_total,
        'tracked_youtube_shorts': len(rows),
        'total_tracked_views': total_views,
        'avg_views_per_short': avg_views,
        'suggested_sponsor_rate_usd': {'min': low_rate, 'max': high_rate},
        'affiliate_links': cfg.get('affiliate_links') or [],
        'sponsor_disclosure': cfg.get('sponsor_disclosure') or '',
    }


def media_kit_html(kit):
    from html import escape
    links_html = ''.join(
        f"<li><b>{escape(x.get('label', 'Link'))}</b>: <a href=\"{escape(x.get('url', '#'))}\">{escape(x.get('url', ''))}</a></li>"
        for x in (kit.get('affiliate_links') or [])
    ) or '<li>No affiliate links configured yet.</li>'
    rate = kit.get('suggested_sponsor_rate_usd') or {'min': 50, 'max': 150}
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{escape(kit['channel_name'])} — Media Kit</title>
<style>body{{font-family:system-ui,sans-serif;background:#0e0d14;color:#f4f2ff;max-width:720px;margin:40px auto;padding:24px}}
.card{{background:#181624;border:1px solid #2e2a45;border-radius:14px;padding:20px;margin:16px 0}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}}
.stat{{background:#110f1a;padding:14px;border-radius:10px}} .stat b{{display:block;font-size:24px;color:#9d7bff}}
a{{color:#8ee8ff}}</style></head><body>
<h1>{escape(kit['channel_name'])} — Sponsor Media Kit</h1>
<div class="grid">
  <div class="stat"><b>{kit['exported_clips']}</b><span>Clips Produced</span></div>
  <div class="stat"><b>{kit['tracked_youtube_shorts']}</b><span>Tracked Shorts</span></div>
  <div class="stat"><b>{kit['total_tracked_views']:,}</b><span>Tracked Views</span></div>
  <div class="stat"><b>{kit['avg_views_per_short']:,}</b><span>Avg Views / Short</span></div>
</div>
<div class="card"><h2>Suggested Sponsor Integration Rate</h2>
<p><b>${rate['min']} – ${rate['max']} USD</b> per dedicated Short / pinned-link integration (based on $15–$35 CPM).</p></div>
<div class="card"><h2>Active Affiliate &amp; Partner Links</h2><ul>{links_html}</ul></div>
</body></html>"""


def _fmt_chapter(seconds):
    s = max(0, int(round(seconds)))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f'{h}:{m:02d}:{sec:02d}' if h else f'{m}:{sec:02d}'


def format_chapters(items):
    """Build YouTube-compatible chapter timestamps from [{title, duration}, ...]."""
    offset = 0.0
    lines = []
    for idx, item in enumerate(items):
        label = ' '.join(str(item.get('title') or f'Moment {idx + 1}').split())[:80]
        lines.append(f'{_fmt_chapter(offset)} {label}')
        offset += max(0.0, float(item.get('duration') or 0.0))
    return '\n'.join(lines)


def build_compilation(data, clip_ids, title='Best Moments Compilation', probe_fn=None):
    """Concatenate exported clips into one MP4 with auto-generated YouTube chapters."""
    import subprocess
    import time
    import uuid

    data = Path(data)
    clean_ids = [str(c).strip() for c in (clip_ids or []) if str(c).strip().isalnum()][:20]
    if len(clean_ids) < 2:
        raise ValueError('Select at least 2 exported clips to compile.')

    entries = []
    for cid in clean_ids:
        mp4 = data / f'{cid}.mp4'
        if not mp4.is_file():
            continue
        meta = probe_fn(mp4) if probe_fn else {'w': 1080, 'h': 1920, 'duration': 30.0}
        rec_path = data / f'{cid}.json'
        clip_title = f'Moment {len(entries) + 1}'
        if rec_path.is_file():
            try:
                rec = json.loads(rec_path.read_text(encoding='utf-8'))
                clip_title = (rec.get('settings') or {}).get('title') or clip_title
            except (OSError, ValueError):
                pass
        entries.append({'id': cid, 'path': mp4, 'w': int(meta.get('w') or 1080), 'h': int(meta.get('h') or 1920), 'duration': float(meta.get('duration') or 0.0), 'title': clip_title})

    if len(entries) < 2:
        raise ValueError('At least 2 valid exported MP4 clips are required.')

    w, h = entries[0]['w'], entries[0]['h']
    out_id = uuid.uuid4().hex
    out_mp4 = data / f'{out_id}.mp4'
    inputs = []
    filters = []
    concat_inputs = []
    for i, item in enumerate(entries):
        inputs.extend(['-i', str(item['path'])])
        filters.append(f'[{i}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p[v{i}]')
        filters.append(f'[{i}:a]aformat=sample_rates=48000:channel_layouts=stereo[a{i}]')
        concat_inputs.append(f'[v{i}][a{i}]')
    fc = ';'.join(filters) + f";{''.join(concat_inputs)}concat=n={len(entries)}:v=1:a=1[vout][aout]"
    cmd = ['ffmpeg', '-y', '-v', 'error', *inputs, '-filter_complex', fc, '-map', '[vout]', '-map', '[aout]',
           '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21', '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', str(out_mp4)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    if r.returncode or not out_mp4.is_file():
        out_mp4.unlink(missing_ok=True)
        raise RuntimeError('Compilation failed: ' + (r.stderr[-250:] if r.stderr else 'ffmpeg error'))

    final_meta = probe_fn(out_mp4) if probe_fn else {'w': w, 'h': h, 'duration': sum(x['duration'] for x in entries)}
    chapters = format_chapters(entries)
    comp_title = ' '.join(str(title or 'Best Moments Compilation').split())[:90]
    (data / f'{out_id}.json').write_text(json.dumps({
        'source': out_id,
        'created': time.time(),
        'settings': {'title': comp_title, 'layout': 'compilation', 'chapters': chapters, 'compiled_from': [x['id'] for x in entries]},
        'result': {'status': 'done', 'file': out_id, 'meta': final_meta},
    }, indent=2), encoding='utf-8')
    return {'file': out_id, 'title': comp_title, 'chapters': chapters, 'meta': final_meta, 'clips_used': len(entries)}


def attach(app, data, state=None, probe=None):
    from fastapi.responses import FileResponse, HTMLResponse
    import threading
    import uuid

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

    @app.get('/monetize/media-kit')
    def monetize_media_kit(channel: str = ''):
        return build_media_kit(data, channel_name=channel)

    @app.get('/monetize/media-kit/html', response_class=HTMLResponse)
    def monetize_media_kit_html(channel: str = ''):
        return HTMLResponse(media_kit_html(build_media_kit(data, channel_name=channel)))

    @app.post('/monetize/ab-variants')
    def monetize_ab_variants(b: dict):
        import cover
        job = str(b.get('job') or '').strip()
        titles = cover.ab_titles(b.get('title', ''), b.get('hook', ''))
        variants = []
        for idx, t in enumerate(titles):
            item = {'index': idx, 'title': t, 'cover_url': f'/cover/{job}/{idx}' if job and job.isalnum() else None}
            variants.append(item)
        return {'variants': variants}

    @app.get('/cover/{job}/{variant}')
    def cover_variant(job: str, variant: int):
        import cover
        if not job.isalnum() or variant not in (0, 1, 2):
            raise HTTPException(404)
        rec = Path(data) / f'{job}.json'
        info = json.loads(rec.read_text(encoding='utf-8')) if rec.is_file() else {}
        settings = info.get('settings') or {}
        titles = cover.ab_titles(settings.get('title', ''), settings.get('hook', ''))
        title = titles[variant] if variant < len(titles) else (settings.get('title') or '')
        try:
            out = cover.make_variant(data, job, variant, title=title, hook_visible=cover.hook_until(settings))
        except FileNotFoundError:
            raise HTTPException(404)
        return FileResponse(out, media_type='image/jpeg', filename=f'neonclipping-cover-{job}-v{variant + 1}.jpg')

    @app.get('/profiles')
    def profiles_get():
        return {'profiles': list_profiles(data)}

    @app.post('/profiles')
    def profiles_post(b: dict):
        try:
            return save_profile(data, b.get('name', ''), b.get('settings') or {})
        except ValueError as e:
            raise HTTPException(400, str(e))

    @app.delete('/profiles/{name}')
    def profiles_delete(name: str):
        return delete_profile(data, name)

    @app.post('/monetize/compile')
    def monetize_compile(b: dict):
        clip_ids = b.get('clips') or []
        title = b.get('title') or 'Best Moments Compilation'
        if state is None:
            try:
                return build_compilation(data, clip_ids, title=title, probe_fn=probe)
            except (ValueError, RuntimeError) as e:
                raise HTTPException(400, str(e))
        job = uuid.uuid4().hex
        state[job] = {'status': 'running', 'stage': f'Compiling {len(clip_ids)} clips…', 'progress': 0.2}

        def work():
            try:
                res = build_compilation(data, clip_ids, title=title, probe_fn=probe)
                state[job] = {'status': 'done', 'stage': 'Compilation ready', 'progress': 1.0, **res}
            except Exception as e:
                state[job] = {'status': 'error', 'error': str(e)}

        threading.Thread(target=work, daemon=True).start()
        return {'job': job}
