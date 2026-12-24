'use strict';

const jump = document.getElementById('jump');
const statusLine = document.getElementById('term-status');
const definitions = Array.from(document.querySelectorAll('.definitions article'), article => ({
  article,
  option: jump.querySelector('option[value="' + article.id + '"]'),
  link: document.querySelector('.jump a[href="#' + article.id + '"]'),
  text: [article.dataset.aliases, article.querySelector('h2').textContent,
    ...Array.from(article.querySelectorAll('p'), p => p.textContent)].join(' ')
}));

function filter() {
  const pattern = phrase(searchBox.value);
  let count = 0;
  for (const {article, link, option, text} of definitions) {
    article.hidden = link.hidden = option.hidden = !!pattern && !pattern.test(text);
    if (!article.hidden) count++;
  }
  statusLine.textContent = count ? count + (count === 1 ? ' term' : ' terms') : 'No entries found. Try a shorter word or clear the search.';
  statusLine.className = count ? 'sr' : 'empty';
  jump.value = '';
  jump.hidden = !count;
}

function followAnchor() {
  const target = document.getElementById(location.hash.slice(1))?.closest('article');
  if (target?.hidden) {
    searchBox.value = '';
    filter();
    target.scrollIntoView();
  }
  for (const {article, link} of definitions) {
    if (article === target) link.setAttribute('aria-current', 'location');
    else link.removeAttribute('aria-current');
  }
}

searchBox.addEventListener('input', () => {
  filter();
  if (location.hash || location.search) history.replaceState(null, '', location.pathname);
  followAnchor();
  if (window.scrollY > document.querySelector('.glossary').offsetTop) document.querySelector('.glossary').scrollIntoView();
});
jump.addEventListener('change', () => { if (jump.value) location.hash = jump.value; });
window.addEventListener('hashchange', followAnchor);
filter();
followAnchor();
