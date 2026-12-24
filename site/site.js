/* Enhancements only: every page works without this file. */
const moved = {'#organizations': '/watchlist/', '#methodology': '/about/'};
if (moved[location.hash]) location.replace(moved[location.hash]);

for (const button of document.querySelectorAll('[data-print]')) {
  button.hidden = false;
  button.addEventListener('click', () => print());
}

const bar = document.querySelector('.filters');
if (bar) {
  const scope = bar.parentElement;
  const status = scope.querySelector('.filter-status');
  const items = [...scope.querySelectorAll('.story, .headlines li')];
  bar.hidden = false;
  bar.addEventListener('click', event => {
    const chosen = event.target.closest('button');
    if (!chosen) return;
    const beat = chosen.dataset.filter;
    for (const b of bar.querySelectorAll('button')) b.setAttribute('aria-pressed', String(b === chosen));
    for (const item of items) item.hidden = Boolean(beat) && item.dataset.beat !== beat;
    for (const group of scope.querySelectorAll('.week-group')) group.hidden = !group.querySelector('.story:not([hidden]), .headlines li:not([hidden])');
    const count = items.filter(item => !item.hidden).length;
    status.textContent = beat ? `${count} ${count === 1 ? 'story' : 'stories'} on ${beat}` : '';
  });
}
