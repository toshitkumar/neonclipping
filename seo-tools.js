(() => {
  const clipSeoCache = new Map();

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function renderToolCatalog(tools) {
    const host = document.getElementById('seo-tools-grid');
    if (!host) return;
    host.replaceChildren();
    (tools || []).forEach(tool => {
      const card = el('article', 'seo-tool-card');
      const head = el('div', 'seo-tool-head');
      head.append(el('b', '', tool.name));
      const tier = el('span', 'seo-tier' + (String(tool.tier).toLowerCase().includes('limited') ? ' limited' : ''), tool.tier);
      head.append(tier);
      card.append(head);

      const ul = el('ul');
      (tool.features || []).forEach(f => ul.append(el('li', '', f)));
      card.append(ul);

      if (tool.note) {
        card.append(el('div', 'seo-tool-note', tool.note));
      }

      const link = el('a', 'seo-tool-link', 'Open ' + tool.name + ' ↗');
      link.href = tool.url;
      link.target = '_blank';
      link.rel = 'noopener';
      card.append(link);
      host.append(card);
    });
  }

  function renderSeoResultBox(container, seo, fileId, onTitleApplied) {
    if (!container || !seo) return;
    container.replaceChildren();

    const head = el('div', 'seo-clip-head');
    head.append(el('b', '', '🔍 SEO Ranked Titles · Seed: "' + (seo.seed_keyword || '') + '"'));
    const recheckBtn = el('button', 'mini-btn', 'Re-check 5 tools');
    recheckBtn.type = 'button';
    recheckBtn.onclick = async () => {
      recheckBtn.disabled = true;
      recheckBtn.textContent = 'Checking…';
      try {
        const geoEl = document.getElementById('seo-geo');
        const geo = geoEl ? geoEl.value : (seo.geo || 'IN');
        const resp = await fetch('/yt/seo-research', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            query: seo.seed_keyword || '',
            geo,
            file: fileId || '',
          }),
        });
        if (!resp.ok) throw new Error('SEO check failed');
        const updated = await resp.json();
        if (fileId) clipSeoCache.set(fileId, updated);
        renderSeoResultBox(container, updated, fileId, onTitleApplied);
      } catch (e) {
        recheckBtn.textContent = 'Retry SEO';
      } finally {
        recheckBtn.disabled = false;
      }
    };
    head.append(recheckBtn);
    container.append(head);

    const badges = el('div', 'seo-badges');
    (seo.tools_checked || []).forEach(t => {
      const a = el('a', 'seo-badge-link', t.name.replace(' Free Keyword Generator', '') + ' ✓');
      a.href = t.check_url || t.url;
      a.target = '_blank';
      a.rel = 'noopener';
      a.title = 'Open ' + t.name + ' for "' + (seo.seed_keyword || '') + '"';
      badges.append(a);
    });
    container.append(badges);

    if (seo.keywords && seo.keywords.length) {
      container.append(el('div', 'seo-kw-strip', 'Keywords: ' + seo.keywords.slice(0, 6).join(' · ')));
    }

    const list = el('div', 'seo-title-list');
    (seo.titles || []).slice(0, 4).forEach(item => {
      const row = el('div', 'seo-title-row');
      const meta = el('div', 'seo-title-meta');
      meta.append(el('span', 'seo-title-text', item.title));
      meta.append(el('span', 'seo-title-sub', 'Score ' + item.score + '/100 · ' + item.intent + ' · ' + item.chars + ' chars'));

      const actions = el('div', 'seo-title-actions');
      const copyBtn = el('button', 'mini-btn', 'Copy');
      copyBtn.type = 'button';
      copyBtn.onclick = async () => {
        try {
          await navigator.clipboard.writeText(item.title);
          copyBtn.textContent = 'Copied!';
          setTimeout(() => { copyBtn.textContent = 'Copy'; }, 1200);
        } catch {}
      };
      actions.append(copyBtn);

      if (fileId) {
        const useBtn = el('button', 'mini-btn', 'Use Title');
        useBtn.type = 'button';
        useBtn.onclick = async () => {
          useBtn.disabled = true;
          try {
            const resp = await fetch('/yt/seo-apply-title', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ file: fileId, title: item.title }),
            });
            if (resp.ok) {
              useBtn.textContent = 'Applied ✓';
              if (onTitleApplied) onTitleApplied(item.title);
              try { await navigator.clipboard.writeText(item.title); } catch {}
              setTimeout(() => { useBtn.textContent = 'Use Title'; }, 1600);
            }
          } finally {
            useBtn.disabled = false;
          }
        };
        actions.append(useBtn);
      }

      row.append(meta, actions);
      list.append(row);
    });
    container.append(list);
  }

  function attachSeoToCard(card, seo, fileId) {
    if (!card || !seo) return;
    let box = card.querySelector('.seo-clip-box');
    if (!box) {
      box = el('div', 'seo-clip-box');
      card.append(box);
    }
    renderSeoResultBox(box, seo, fileId, newTitle => {
      const titleNode = card.querySelector('b');
      if (titleNode && !titleNode.parentElement?.classList.contains('viral')) {
        titleNode.textContent = newTitle;
      }
    });
  }

  // Intercept /make/* and /library responses so clip SEO data is cached immediately
  const origFetch = window.fetch.bind(window);
  window.fetch = async function (input, init) {
    const res = await origFetch(input, init);
    try {
      const url = typeof input === 'string' ? input : (input?.url || '');
      if (url.includes('/make/') || url.endsWith('/library')) {
        const cloned = res.clone();
        cloned.json().then(data => {
          if (Array.isArray(data)) {
            data.forEach(item => {
              if (item?.id && item?.settings?.seo) {
                clipSeoCache.set(item.id, item.settings.seo);
              }
            });
          } else if (data && Array.isArray(data.clips)) {
            data.clips.forEach(c => {
              if (c?.file && c?.seo) {
                clipSeoCache.set(c.file, c.seo);
                const card = document.querySelector('.mk[data-file="' + c.file + '"]');
                if (card) attachSeoToCard(card, c.seo, c.file);
              }
            });
          }
        }).catch(() => {});
      }
    } catch {}
    return res;
  };

  function observeMakeGrid() {
    const grid = document.getElementById('make-grid');
    if (!grid) return;
    const obs = new MutationObserver(() => {
      grid.querySelectorAll('.mk[data-file]').forEach(card => {
        const fileId = card.dataset.file;
        if (fileId && clipSeoCache.has(fileId) && !card.querySelector('.seo-clip-box')) {
          attachSeoToCard(card, clipSeoCache.get(fileId), fileId);
        }
      });
    });
    obs.observe(grid, { childList: true, subtree: false });
  }

  async function initSeoPanel() {
    try {
      const resp = await origFetch('/yt/seo-tools');
      if (resp.ok) {
        const data = await resp.json();
        renderToolCatalog(data.tools || []);
      }
    } catch {}

    const runBtn = document.getElementById('seo-run');
    const queryInput = document.getElementById('seo-query');
    const geoSelect = document.getElementById('seo-geo');
    const outBox = document.getElementById('seo-manual-results');
    const statusEl = document.getElementById('seo-status');

    if (runBtn && queryInput && outBox) {
      runBtn.onclick = async () => {
        const q = queryInput.value.trim() || document.getElementById('clip-title')?.value.trim() || '';
        if (!q) {
          if (statusEl) statusEl.textContent = 'Enter a keyword, topic, or clip title first.';
          return;
        }
        runBtn.disabled = true;
        if (statusEl) statusEl.textContent = 'Checking Google Trends, YouTube Suggest, Ahrefs, Keyword Planner, Semrush & AnswerThePublic…';
        try {
          const resp = await origFetch('/yt/seo-research', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              query: q,
              geo: geoSelect ? geoSelect.value : 'IN',
            }),
          });
          const data = await resp.json();
          if (!resp.ok) throw new Error(data.detail || 'SEO research failed');
          outBox.hidden = false;
          renderSeoResultBox(outBox, data, '', null);
          if (statusEl) statusEl.textContent = 'Done · ' + (data.titles || []).length + ' SEO titles ranked.';
        } catch (e) {
          if (statusEl) statusEl.textContent = e.message;
        } finally {
          runBtn.disabled = false;
        }
      };
    }

    observeMakeGrid();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initSeoPanel);
  } else {
    initSeoPanel();
  }
})();
