'use strict';

const opponent = document.getElementById('opponent');
const role = document.getElementById('role');
const sort = document.getElementById('sort');
const results = document.getElementById('results');
const label = document.getElementById('results-label');
const pages = document.getElementById('pages');
const clear = document.getElementById('clear');
const term = document.getElementById('term');
const glossary = JSON.parse(document.getElementById('terms').textContent);
const editionQuery = new URL(document.currentScript.src).search;
const pageSize = 15;
const compactScreen = matchMedia('(max-width: 455px)');
const placeholder = searchBox.placeholder;
function fitSearch() {
  searchBox.placeholder = compactScreen.matches ? 'Search transcripts…' : placeholder;
}
compactScreen.addEventListener('change', fitSearch);
fitSearch();
let page = 1;
let catalog;
let passageLoad;
let revision = 0;
let timer;

function element(tag, content, className) {
  const node = document.createElement(tag);
  if (content !== undefined) node.textContent = content;
  if (className) node.className = className;
  return node;
}

function link(text, href, className) {
  const node = element('a', text, className);
  node.href = href;
  return node;
}

function timestamp(seconds) {
  return Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0');
}

const dateFormat = new Intl.DateTimeFormat('en-GB', {day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC'});

function transcript(video, key) {
  return './transcripts/' + video.id + '.html' + location.search + (key ? '#p-' + key : '');
}

function watch(video, seconds) {
  return 'https://www.youtube.com/watch?v=' + video.id + '&t=' + Math.ceil(seconds) + 's';
}

function excerpt(video, {passage, hit, game}, pattern) {
  const text = passage.text;
  const left = hit.index - 70;
  const right = hit.index + hit[0].length + 103;
  const start = left <= 0 ? 0 : text.lastIndexOf(' ', left) + 1;
  const space = text.indexOf(' ', right);
  const end = space < 0 ? text.length : space;
  const row = element('div', undefined, 'excerpt');
  const time = timestamp(Math.ceil(passage.start));
  const stamp = link(time, watch(video, passage.start), 'stamp');
  stamp.title = video.coarse ? 'Watch segment ' + time + '–' + timestamp(Math.ceil(passage.end)) : 'Watch from ' + time;
  stamp.setAttribute('aria-label', stamp.title);
  const passageLink = link(undefined, transcript(video, passage.key));
  if (video.encounters.length > 1 && game) passageLink.append(element('strong', game.name + ' · '));
  if (video.visual) passageLink.append(element('strong', 'On screen · '));
  addHighlights(passageLink, (start ? '…' : '') + text.slice(start, end) + (end < text.length ? '…' : ''), pattern);
  row.append(stamp, passageLink);
  return row;
}

function entry({video, games, hits, matchingGame}, pattern) {
  const article = element('article', undefined, 'entry');
  const row = element('div', undefined, 'entry-head');
  const avatar = element('div', undefined, 'portraits');
  avatar.setAttribute('aria-hidden', 'true');
  for (const id of games.length ? games.map(game => game.champion) : ['Teemo']) {
    avatar.append(element('span', undefined, 'portrait ' + id));
  }
  const game = games.length === 1 ? games[0] : matchingGame;
  const key = hits[0]?.passage.key || (video.encounters.length > 1 && game ? game.first : '');
  const info = element('div', undefined, 'summary');
  const heading = element('h3');
  const title = link(undefined, transcript(video, key), 'read');
  addHighlights(title, games.length === 1 ? 'Teemo vs. ' + game.name : video.title, pattern);
  heading.append(title);
  if (games.length === 1 && game.role) heading.append(element('span', game.role, 'role'));
  if (video.visual) heading.append(element('span', 'On screen', 'role'));
  info.append(heading);
  if (video.title !== video.original) {
    const original = element('p');
    addHighlights(original, video.original, pattern);
    info.append(original);
  }
  const date = element('time');
  date.dateTime = video.date;
  date.append(icon('calendar'), dateFormat.format(new Date(video.date)));
  const length = element('span', undefined, 'duration');
  length.append(icon('time'), timestamp(video.duration));
  const play = link(undefined, watch(video, game?.start || 0), 'watch');
  play.append(icon('yt'));
  play.title = 'Watch on YouTube';
  play.setAttribute('aria-label', 'Watch ' + title.textContent + ' on YouTube');
  row.append(avatar, info, date, length, play, icon('arrow'));
  article.append(row);
  if (hits.length) {
    article.append(excerpt(video, hits[0], pattern));
    if (hits.length > 1) {
      const more = element('details');
      more.append(element('summary', (hits.length - 1) + ' more ' + (hits.length === 2 ? 'passage' : 'passages')));
      more.addEventListener('toggle', () => {
        if (more.childElementCount === 1) {
          for (const hit of hits.slice(1)) more.append(excerpt(video, hit, pattern));
        }
      });
      article.append(more);
    }
  }
  return article;
}

async function loadJSON(name) {
  const inline = document.getElementById(name);
  if (inline) return JSON.parse(inline.textContent);
  const response = await fetch('./' + name + '.json' + editionQuery);
  if (!response.ok) throw new Error('Could not load ' + name);
  return response.json();
}

function readURL() {
  const saved = new URLSearchParams(location.search);
  for (const input of [opponent, role, sort]) {
    input.value = saved.get(input.name) || '';
    if (input.selectedIndex < 0) input.selectedIndex = 0;
  }
  searchBox.value = (saved.get('q') || '').slice(0, searchBox.maxLength);
  page = Math.max(1, Number.parseInt(saved.get('page'), 10) || 1);
}

function updateURL(push = false) {
  const url = new URL(location.href);
  url.search = '';
  for (const control of [searchBox, opponent, role, sort]) {
    if (control.value.trim()) url.searchParams.set(control.name, control.value.trim());
  }
  if (page > 1) url.searchParams.set('page', page);
  if (url.href !== location.href) history[push ? 'pushState' : 'replaceState'](null, '', url);
}

function showPages(count) {
  pages.replaceChildren();
  pages.hidden = count <= 1;
  if (pages.hidden) return;
  function button(number, title) {
    const item = element('button', title || number);
    item.disabled = number < 1 || number > count;
    if (number === page) item.setAttribute('aria-current', 'page');
    item.addEventListener('click', () => {
      page = number;
      updateURL(true);
      render().then(() => {
        label.tabIndex = -1;
        label.focus({preventScroll: true});
        document.getElementById('filters').scrollIntoView();
      });
    });
    pages.append(item);
  }
  button(page - 1, 'Previous');
  for (let i = 1; i <= count; i++) {
    if (i === 1 || i === count || Math.abs(i - page) <= 1) button(i);
    else if (Math.abs(i - page) === 2) pages.append(element('span', '…'));
  }
  button(page + 1, 'Next');
}

function relatedLink(pattern) {
  term.hidden = true;
  if (!pattern) return;
  const found = glossary.find(t => t.aliases.some(alias => pattern.exec(alias)?.[0].length === alias.length));
  if (found) {
    const a = link(found.title, './glossary.html#' + found.id);
    a.append(icon('arrow'));
    term.replaceChildren(icon('book'), 'Glossary', a);
    term.hidden = false;
  } else if (!opponent.value) {
    const name = [...opponent.options].map(o => o.value).find(n => n && pattern.exec(n)?.[0].length === n.length);
    if (!name) return;
    const button = element('button', 'Only show games against ' + name);
    button.append(icon('arrow'));
    button.onclick = () => { opponent.value = name; searchBox.value = ''; filter(); opponent.focus(); };
    term.replaceChildren(icon('swords'), button);
    term.hidden = false;
  }
}

function matchingVideos(passages, pattern) {
  const rows = new Map();
  const scoped = opponent.value || role.value;
  for (const video of catalog) {
    const games = video.encounters.filter(e => (!opponent.value || e.name === opponent.value) &&
      (!role.value || (e.role || 'unknown') === role.value));
    if (scoped && !games.length) continue;
    const matchingGame = pattern && games.find(e => pattern.test(e.name) || pattern.test(e.champion) || pattern.test('Teemo vs. ' + e.name));
    const titleMatch = pattern && (pattern.test(video.original) || (!scoped && pattern.test(video.title)));
    rows.set(video.id, {video, games, matchingGame, titleMatch, hits: []});
  }
  for (const passage of passages) {
    const row = rows.get(passage.id);
    if (!row) continue;
    const hit = pattern.exec(passage.text);
    if (!hit) continue;
    const game = row.games.find(e => passage.start >= e.start && passage.end <= e.end + 0.001);
    if (scoped && !game) continue;
    row.hits.push({passage, hit, game});
  }
  const matching = [...rows.values()].filter(row => !pattern || row.titleMatch || row.matchingGame || row.hits.length);
  matching.sort((a, b) => {
    if (sort.value === 'short') return a.video.duration - b.video.duration;
    if (sort.value === 'long') return b.video.duration - a.video.duration;
    const comparison = a.video.date.localeCompare(b.video.date);
    return sort.value === 'old' ? comparison : -comparison;
  });
  return matching;
}

async function render() {
  const current = ++revision;
  const pattern = phrase(searchBox.value);
  clear.hidden = !pattern && !opponent.value && !role.value;
  relatedLink(pattern);
  let passages = [];
  try {
    if (!catalog) {
      label.textContent = 'Loading transcripts…';
      catalog = await loadJSON('catalog');
    }
    if (current !== revision) return;
    if (pattern) {
      if (!passageLoad) {
        label.textContent = 'Searching transcripts…';
        results.replaceChildren();
        pages.hidden = true;
        passageLoad = loadJSON('passages').catch(error => { passageLoad = undefined; throw error; });
      }
      passages = await passageLoad;
    }
  } catch {
    if (current !== revision) return;
    label.textContent = 'Couldn’t load the archive';
    const p = element('p', undefined, 'empty');
    const retry = element('button', 'Try again');
    retry.onclick = render;
    p.append(retry, ' or ', link('browse transcripts on GitHub', 'https://github.com/ivystopia/ramyaura-transcripts/blob/main/TRANSCRIPTS.md'), '.');
    pages.hidden = true;
    results.replaceChildren(p);
    return;
  }
  if (current !== revision) return;
  const all = matchingVideos(passages, pattern);
  const count = all.length;
  const pageCount = Math.ceil(count / pageSize);
  page = Math.min(page, pageCount || 1);
  updateURL();
  const hits = all.reduce((n, row) => n + row.hits.length, 0);
  label.textContent = clear.hidden ? 'All transcripts' : count + (count === 1 ? ' video' : ' videos');
  if (hits) label.append(element('span', ' · ' + hits.toLocaleString('en-GB') + (hits === 1 ? ' passage' : ' passages')));
  const fragment = document.createDocumentFragment();
  for (const row of all.slice((page - 1) * pageSize, page * pageSize)) fragment.append(entry(row, pattern));
  if (!count) fragment.append(element('p', 'No matches. Try a shorter phrase or clear the filters.', 'empty'));
  results.replaceChildren(fragment);
  showPages(pageCount);
}

function filter() {
  clearTimeout(timer);
  page = 1;
  updateURL();
  render();
}

for (const control of [opponent, role, sort]) control.addEventListener('change', filter);
searchBox.addEventListener('input', () => {
  ++revision;
  clearTimeout(timer);
  timer = setTimeout(filter, 100);
});
clear.addEventListener('click', () => {
  searchBox.value = opponent.value = role.value = '';
  filter();
  searchBox.focus();
});
document.getElementById('filters').addEventListener('submit', event => { event.preventDefault(); filter(); });
window.addEventListener('popstate', () => { clearTimeout(timer); readURL(); render(); });
readURL();
render();
