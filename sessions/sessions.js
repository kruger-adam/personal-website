// Search and topic filters for /sessions/. Works on the server-rendered list;
// full-text search loads search.json on first use.
(function () {
  const input = document.getElementById('q');
  const list = document.getElementById('list');
  const count = document.getElementById('count');
  const buttons = Array.from(document.querySelectorAll('#topic-filters .topic'));
  if (!input || !list) return;

  const cards = Array.from(list.querySelectorAll('.session-card'));
  const meta = new Map(cards.map((c) => [c.dataset.slug, {
    topics: JSON.parse(c.dataset.topics || '[]'),
    text: c.textContent.toLowerCase(),
  }]));
  const selected = new Set();
  let fullText = null;

  function loadFullText() {
    if (fullText) return Promise.resolve();
    return fetch('/sessions/search.json')
      .then((r) => r.json())
      .then((rows) => { fullText = new Map(rows.map((r) => [r.slug, r.text])); })
      .catch(() => { fullText = new Map(); });
  }

  function apply() {
    const terms = input.value.toLowerCase().split(/\s+/).filter(Boolean);
    let shown = 0;
    cards.forEach((card) => {
      const m = meta.get(card.dataset.slug);
      const haystack = m.text + ' ' + ((fullText && fullText.get(card.dataset.slug)) || '');
      const topicOk = selected.size === 0 || m.topics.some((t) => selected.has(t));
      const textOk = terms.every((t) => haystack.includes(t));
      card.hidden = !(topicOk && textOk);
      if (!card.hidden) shown += 1;
    });
    count.textContent = shown === cards.length
      ? `${cards.length} session${cards.length === 1 ? '' : 's'}`
      : `${shown} of ${cards.length} sessions`;
    const params = new URLSearchParams();
    if (input.value) params.set('q', input.value);
    selected.forEach((t) => params.append('topic', t));
    const qs = params.toString();
    history.replaceState(null, '', qs ? `?${qs}` : location.pathname);
  }

  buttons.forEach((b) => b.addEventListener('click', () => {
    const t = b.dataset.topic;
    if (selected.has(t)) selected.delete(t); else selected.add(t);
    b.classList.toggle('active', selected.has(t));
    apply();
  }));

  input.addEventListener('input', () => { loadFullText().then(apply); apply(); });

  const params = new URLSearchParams(location.search);
  input.value = params.get('q') || '';
  params.getAll('topic').forEach((t) => {
    selected.add(t);
    buttons.filter((b) => b.dataset.topic === t).forEach((b) => b.classList.add('active'));
  });
  if (input.value) loadFullText().then(apply);
  apply();
})();
