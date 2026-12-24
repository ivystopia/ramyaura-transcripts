'use strict';

const back = document.querySelector('.back');
const prev = document.getElementById('prev');
const next = document.getElementById('next');
const position = document.getElementById('position');
const finder = document.getElementById('finder');
const blocks = Array.from(document.querySelectorAll('.passage'), passage => {
  const paragraphs = Array.from(passage.querySelectorAll('p'));
  return {paragraphs, parts: paragraphs.map(p => p.textContent)};
});
let matches = [];
let index = -1;
let timer;

if (location.search) {
  back.href += location.search;
  back.lastChild.textContent = 'Back to results';
}
finder.hidden = false;

function selectMatch(i, scroll = true) {
  matches[index]?.classList.remove('active');
  index = matches.length ? (i + matches.length) % matches.length : -1;
  position.textContent = index < 0 ? (searchBox.value.trim() ? 'No matches' : '') : (index + 1) + ' / ' + matches.length;
  prev.disabled = next.disabled = matches.length < 2;
  if (index < 0) return;
  matches[index].classList.add('active');
  if (scroll) matches[index].scrollIntoView({block: 'center'});
}

function find(initial = false) {
  const pattern = phrase(searchBox.value);
  matches = [];
  for (const {paragraphs, parts} of blocks) {
    // A long audio segment can have display-only paragraph breaks inside a match.
    const text = parts.join(' ');
    const hits = pattern ? Array.from(text.matchAll(new RegExp(pattern, 'gi'))) : [];
    let start = 0;
    paragraphs.forEach((paragraph, i) => {
      const end = start + parts[i].length;
      let offset = start;
      paragraph.replaceChildren();
      for (const hit of hits) {
        if (hit.index >= end || hit.index + hit[0].length <= start) continue;
        const mark = document.createElement('mark');
        mark.textContent = text.slice(Math.max(start, hit.index), Math.min(end, hit.index + hit[0].length));
        paragraph.append(text.slice(offset, Math.max(start, hit.index)), mark);
        if (hit.index >= start) matches.push(mark);
        offset = hit.index + hit[0].length;
      }
      paragraph.append(text.slice(offset, end));
      start = end + 1;
    });
  }
  const target = initial && document.getElementById(location.hash.slice(1));
  const first = target ? matches.findIndex(mark => target.contains(mark)) : 0;
  selectMatch(Math.max(first, 0), !initial);
  // Browser fragment navigation runs after deferred scripts. Centre the words
  // after it finishes, even when a chunk contains an entire game.
  if (target && first >= 0) {
    window.addEventListener('load', () => {
      requestAnimationFrame(() => matches[first]?.scrollIntoView({block: 'center'}));
    }, {once: true});
  }
}

searchBox.addEventListener('input', () => {
  clearTimeout(timer);
  timer = setTimeout(() => find(), 100);
});
searchBox.addEventListener('keydown', event => {
  if (event.key !== 'Enter') return;
  event.preventDefault();
  selectMatch(index + (event.shiftKey ? -1 : 1));
});
prev.onclick = () => selectMatch(index - 1);
next.onclick = () => selectMatch(index + 1);

let feedback;
document.getElementById('text').addEventListener('click', async event => {
  const a = event.target.closest('.permalink');
  if (!a || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  const url = new URL(a.href);
  url.search = '';
  const status = document.getElementById('copy-status');
  try {
    await navigator.clipboard.writeText(url.href);
    status.textContent = 'Passage link copied';
  } catch {
    location.hash = url.hash;
    status.textContent = 'Copy the passage link from the address bar';
  }
  clearTimeout(feedback);
  feedback = setTimeout(() => { status.textContent = ''; }, 2600);
});

// A title-only result has no passage to highlight.
if (searchBox.value && location.hash.startsWith('#p-')) find(true);
else searchBox.value = '';
