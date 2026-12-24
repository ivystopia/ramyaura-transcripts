'use strict';

// One phrase matcher for the archive, the reader and glossary. Keep offsets in
// the original text so a result and its highlight always point to the same words.
const searchBox = document.getElementById('query');
const params = new URLSearchParams(location.search);
searchBox.value = (params.get('q') || '').slice(0, searchBox.maxLength);

function phrase(value) {
  const input = value.trim().replace(/^["“](.+)["”]$/, '$1');
  if (!input) return null;
  const literal = input.replace(/[.*+?^$(){}|[\]\\]/g, '\\$&')
    .replace(/['’]/g, "['’]")
    .replace(/\b(weak|strong)[\s-]?side\b/gi, '$1side')
    .replace(/\b(k|cho)(sante|gath)\b/gi, "$1['’]?$2")
    .replace(/\b(vs|dr)\s/gi, '$1[.]? ')
    .replace(/\blevel[\s-]+(?:1|one)\b/gi, 'level (?:one|1\\b)')
    .replace(/\bdusk\s+(?:and|&)\s+dawn\b/gi, 'dusk (?:and|&) dawn')
    .replace(/[\s–—-]+/g, '[\\s–—-]+')
    .replace(/\b(weak|strong)side\b/gi, '$1[\\s-]?side');
  return new RegExp(literal, 'i');
}

function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  const use = document.createElementNS(svg.namespaceURI, 'use');
  use.setAttribute('href', '#ico-' + name);
  svg.setAttribute('aria-hidden', 'true');
  svg.append(use);
  return svg;
}

function addHighlights(parent, text, pattern) {
  let offset = 0;
  if (pattern) {
    for (const hit of text.matchAll(new RegExp(pattern, 'gi'))) {
      const mark = document.createElement('mark');
      mark.textContent = hit[0];
      parent.append(text.slice(offset, hit.index), mark);
      offset = hit.index + hit[0].length;
    }
  }
  parent.append(text.slice(offset));
}

document.addEventListener('keydown', event => {
  if (event.key !== '/' || event.altKey || event.ctrlKey || event.metaKey ||
      event.target.closest('input, select, textarea, [contenteditable]')) return;
  event.preventDefault();
  searchBox.focus();
  searchBox.select();
});
