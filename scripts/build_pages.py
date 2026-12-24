"""Build the public reader from the published corpus using only the standard library."""
import argparse
import json
import re
import shutil
from collections import defaultdict
from datetime import date
from hashlib import sha256
from html import escape
from math import ceil
from pathlib import Path
from string import Template
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
REPO = 'https://github.com/ivystopia/ramyaura-transcripts/blob/main/'


def records(name):
    with (ROOT / 'data' / name).open() as stream:
        return [json.loads(line) for line in stream if line.strip()]


def recording_label(source):
    opponents = [encounter['name'] for encounter in source['encounters']]
    if len(opponents) == 1:
        return 'Teemo vs. ' + opponents[0]
    if opponents:
        return 'Teemo vs. ' + ', '.join(opponents[:-1]) + ', then ' + opponents[-1]
    return source['title']


def in_encounter(passage, encounter):
    return passage['start_seconds'] >= encounter['start'] and passage['end_seconds'] <= encounter['end'] + .001


def clock(seconds):
    return f'{int(seconds)//60}:{int(seconds)%60:02}'


def paragraphs(text):
    """Break long audio chunks for reading without changing the transcript wording."""
    for line in text.strip().splitlines():
        buffer = []
        length = 0
        for sentence in re.split(r'(?<=[.!?])\s+', line.strip()):
            if not sentence:
                continue
            buffer.append(sentence)
            length += len(sentence)
            if length >= 420:
                yield ' '.join(buffer)
                buffer, length = [], 0
        if buffer:
            yield ' '.join(buffer)


def icon(name):
    return f'<svg aria-hidden="true"><use href="#ico-{name}"/></svg>'


def portraits(encounters):
    ids = [e['champion'] for e in encounters] or ['Teemo']
    images = ''.join(f'<span class="portrait {escape(key)}"></span>' for key in ids)
    return f'<div class="portraits" aria-hidden="true">{images}</div>'


def portrait_css():
    """Map stable Riot IDs to cells. Future champions fall back to the archive mark."""
    atlas = json.loads((SITE / 'portraits.json').read_text())
    w, h = len(atlas[0]), len(atlas)
    lines = [f'.portrait {{ background-size: {w * 100}% {h * 100}%; }}']
    for y, row in enumerate(atlas):
        for x, key in enumerate(row):
            if not re.fullmatch('[A-Za-z0-9]+', key):
                raise ValueError('Invalid portrait ID')
            lines.append(f'.portrait.{key} {{ --tile: {x/(w-1):.6%} {y/(h-1):.6%}; }}')
    return '\n'.join(lines) + '\n'


def render_transcript(template, source, item, passages):
    video_url = escape(source['url'])
    chapter_list = []
    headings = {}
    games = item['encounters']
    if len(games) > 1:
        for number, e in enumerate(games, 1):
            role = ' · ' + escape(e['role']) if e['role'] else ''
            heading = f'Game {number} · {escape(e["name"])}{role}'
            headings[e['first']] = f'<h3>{heading}</h3>'
            start = ceil(e['start'])
            chapter_list.append(
                f'<li><a href="#p-{e["first"]}">{heading}</a>'
                f'<a href="{video_url}&amp;t={start}s">Watch from {clock(start)} {icon("out")}</a></li>')
    chapters = ('<nav class="chapters" aria-label="Games in this video"><ol>' +
                ''.join(chapter_list) + '</ol></nav>') if chapter_list else ''
    section_name = 'Transcript'
    note = 'Machine transcript. Times are approximate and open the video on YouTube.'
    if item['coarse']:
        note = 'Machine transcript. Each timestamp opens the start of an audio segment that can cover several minutes.'
    if item.get('visual'):
        section_name = 'On-screen text'
        note = 'This silent guide contains automated readings of the screen. Some captions may repeat or contain errors.'
        for kind, heading in [('check', 'Selected frames · AI wording checks'), ('ocr', 'All captions · automatic text recognition')]:
            first = next((r for r in passages if r.get('kind') == kind), None)
            if first:
                headings[first['chunk_key']] = f'<h3>{heading}</h3>'

    blocks = []
    for r in passages:
        start = ceil(r['start_seconds'])
        body = ''.join(f'<p>{escape(p)}</p>' for p in paragraphs(r['text']))
        key = r['chunk_key']
        blocks.append(
            f'<div class="passage" id="p-{key}"><div class="passage-links">'
            f'<a href="{video_url}&amp;t={start}s" title="Watch on YouTube" aria-label="Watch from {clock(start)}">{clock(start)}</a>'
            f'<a class="permalink" href="#p-{key}" aria-label="Link to passage at {clock(start)}" title="Copy passage link">{icon("chain")}</a></div>'
            f'<div>{headings.get(key, "")}{body}</div></div>')
    published = date.fromisoformat(source['upload_date'])
    title = escape(source['title'])
    label = escape(item['title'])
    role = games[0]['role'] if len(games) == 1 else ''
    return template.substitute(
        label=label, portraits=portraits(games), role=f'<span>{icon("role")}{escape(role)}</span>' if role else '',
        date=source['upload_date'], display_date=f'{published.day} {published:%B %Y}',
        original_title=f'<p>{title}</p>' if title != label else '', video_url=video_url,
        duration=clock(item['duration']), source_url=escape(REPO + source['transcript_path']),
        chapters=chapters, section_name=section_name, note=note, passages='\n'.join(blocks))


def glossary_terms():
    """Use the published definitions, sub-anchors, aliases and evidence, without importing raw HTML."""
    text = (ROOT / 'GLOSSARY.md').read_text()
    concepts = json.loads((ROOT / 'data/concepts.json').read_text())['concepts']
    sections = re.split(r'<a id="([\w-]+)"></a>\s+## ', text)
    terms = []
    for key, body in zip(sections[1::2], sections[2::2]):
        title, *blocks = body.strip().split('\n\n')
        aliases = title.lower().split(' / ')
        ids = [key] + re.findall(r'<a id="([\w-]+)"></a>', body)
        for concept in concepts:
            if concept['glossary_anchor'] in ids and concept['id'] != 'lethal-tempo':
                aliases.extend(concept['aliases'])
        # The reset entry defines three linked subterms. Other entries open with one definition.
        definition = []
        for block in blocks:
            anchor = re.fullmatch(r'<a id="([\w-]+)"></a>', block)
            if anchor:
                definition.append(f'<span id="{anchor[1]}"></span>')
                continue
            if definition and not definition[-1].startswith('<span'):
                break
            block = block.partition(' Terminology reference:')[0]
            block = re.split(r'\s+\[[^\]]+\]\(transcripts/', block, maxsplit=1)[0]
            html = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', escape(block))
            html = re.sub(r'\[([^]]+)\]\(#([\w-]+)\)', r'<a href="#\2">\1</a>', html)
            definition.append(f'<p>{html}</p>')
        examples = re.findall(r'\[([^]]+)\]\(transcripts/([\w-]+)\.md#p-([a-f0-9]{64})\)', body)
        if not definition or not examples or len(examples) != body.count('](transcripts/'):
            raise ValueError(f'Check the definition and examples for {key}')
        terms.append(dict(id=key, title=title, aliases=sorted(set(aliases)), html=''.join(definition), examples=examples))
    if not terms:
        raise ValueError('No glossary entries found')
    return sorted(terms, key=lambda term: term['title'].casefold())


def render_glossary(terms, by_key, by_id):
    links, options, definitions = [], [], []
    for term in terms:
        key = term['id']
        title = escape(term['title'])
        short = title.split(' / ')[0]
        links.append(f'<a href="#{key}">{short}</a>')
        options.append(f'<option value="{key}">{short}</option>')
        examples = []
        for caption, video, passage in term['examples']:
            row = by_key[passage]
            if row['video_id'] != video or not row['text'].strip():
                raise ValueError(f'Incorrect glossary reference in {key}')
            source = by_id[video]
            game = next((e for e in source['encounters'] if in_encounter(row, e)), None)
            context = 'vs. ' + game['name'] if game else source['title']
            label = caption.rsplit(', ', 1)[0]
            if label == 'Transcript':
                label = 'Teemo ' + context if game else context
            examples.append(f'<a href="./transcripts/{video}.html#p-{passage}" title="{escape(context)} · {source["upload_date"]}">'
                            f'{escape(label)} <span>{clock(ceil(row["start_seconds"]))}</span></a>')
        lookup = {'shadowing': 'shadow', 'team-timing': 'overstay', 'shroom-setup': 'shroom',
                  'lane-control': 'wave management'}.get(key, short.lower())
        query = escape(urlencode({'q': lookup}))
        aliases = escape(' '.join(term['aliases']))
        definitions.append(
            f'<article id="{key}" data-aliases="{aliases}"><h2><a href="#{key}">{title}</a></h2>{term["html"]}'
            f'<div class="examples">{"".join(examples)}</div>'
            f'<div class="term-links"><a href="./index.html?{query}">{icon("search")}Search “{lookup}”</a>'
            f'<a href="{REPO}GLOSSARY.md#{key}">Full entry {icon("out")}</a></div></article>')
    return Template((SITE / 'glossary.html').read_text()).substitute(
        count=len(terms), links='\n'.join(links), options=''.join(options), definitions='\n'.join(definitions))


def compact_json(value):
    # Safe both as JSON and inside a non-executable HTML script block.
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')


def build(destination, offline=False):
    edition = sha256((ROOT / 'manifest.json').read_bytes()).hexdigest()[:16]
    sources = records('sources.jsonl')
    passages = records('corpus.jsonl')
    by_key = {row['chunk_key']: row for row in passages}
    by_id = {row['video_id']: row for row in sources}
    grouped = defaultdict(list)
    for row in passages:
        if row['text'].strip():
            grouped[row['video_id']].append(row)
    # Captions and separate wording checks remain labelled and outside the speech corpus.
    for kind, filename in [('check', 'visual-caption-checks.jsonl'), ('ocr', 'visual-captions.jsonl')]:
        for row in records(filename):
            start = row.get('start_seconds', row.get('source_time_seconds'))
            grouped[row['video_id']].append(dict(
                text=row['text'], kind=kind, chunk_key=kind + '-' + row['frame_sha256'],
                start_seconds=start, end_seconds=row.get('end_seconds', start), quality_flags=[]))

    shell = Template((SITE / 'page.html').read_text())
    def page(script, title, description, content):
        current = 'aria-current="page"'
        return shell.substitute(
            script=script, base='..' if script == 'reader' else '.', edition=edition,
            title=escape(title), description=escape(description), content=content,
            archive_nav='' if script == 'glossary' else current, glossary_nav=current if script == 'glossary' else '')

    template = Template((SITE / 'transcript.html').read_text())
    reader = destination / 'transcripts'
    reader.mkdir(parents=True, exist_ok=True)
    catalog, search = [], []
    for source in sources:
        video = source['video_id']
        rows = grouped[video]
        encounters = []
        for encounter in source['encounters']:
            first = next(row for row in rows if in_encounter(row, encounter))
            role = '' if encounter['role'] == 'Lane unspecified' else encounter['role']
            encounters.append(dict(name=encounter['name'], champion=encounter['champion_id'], role=role,
                                   start=encounter['start'], end=encounter['end'], first=first['chunk_key']))
        item = dict(id=video, title=recording_label(source), date=source['upload_date'], original=source['title'],
                    duration=int(source['decoded_duration_seconds']), encounters=encounters,
                    coarse=any('coarse_api_chunk_timing' in r['quality_flags'] for r in rows))
        if source['kind'] == 'visual_guide':
            item['visual'] = True
        catalog.append(item)
        body = render_transcript(template, source, item, rows)
        html = page('reader', item['title'] + ' · ' + item['date'], 'RamyAura · ' + source['title'], body)
        (reader / f'{video}.html').write_text(html)
        for row in rows:
            search.append(dict(id=video, key=row['chunk_key'], start=row['start_seconds'],
                               end=row['end_seconds'], text=row['text']))

    for filename in ('library.js', 'reader.js', 'glossary.js', 'search.js', 'study.html', 'mark.svg',
                     'scout.webp', 'portraits.webp'):
        shutil.copyfile(SITE / filename, destination / filename)
    css = (SITE / 'style.css').read_text().replace('{{edition}}', edition)
    (destination / 'style.css').write_text(css + '\n' + portrait_css())
    terms = glossary_terms()
    glossary = render_glossary(terms, by_key, by_id)
    (destination / 'glossary.html').write_text(page('glossary', 'Glossary', 'Teemo terms with examples from RamyAura’s games.', glossary))

    inline = []
    for name, data in [('catalog', catalog), ('passages', search)]:
        payload = compact_json(data)
        (destination / (name + '.json')).write_text(payload)
        if offline:
            inline.append(f'<script type="application/json" id="{name}">{payload}</script>')
    opponents = {e['name'] for s in catalog for e in s['encounters']}
    roles = {e['role'] for s in catalog for e in s['encounters'] if e['role']}
    minutes = round(sum(s['decoded_duration_seconds'] for s in sources) / 60)
    home = Template((SITE / 'index.html').read_text()).substitute(
        videos=len(catalog), opponents=len(opponents), duration=f'{minutes // 60}h {minutes % 60}m',
        options=''.join(f'<option>{escape(o)}</option>' for o in sorted(opponents)),
        roles=''.join(f'<option>{escape(role)}</option>' for role in sorted(roles, key=lambda r: (r != 'Top', r))),
        offline='\n'.join(inline), terms=compact_json([{k: t[k] for k in ('id', 'title', 'aliases')} for t in terms]))
    (destination / 'index.html').write_text(page('library', 'Transcript archive',
        'Search RamyAura’s Teemo transcripts by phrase, video title, matchup and role.', home))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--offline', action='store_true', help='Embed search data for opening index.html directly from disk.')
    args = parser.parse_args()
    build(args.destination, args.offline)
