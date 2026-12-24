"""Conservative reading edits for new uploads, indexed into the original GPT text."""
from __future__ import annotations

from collections import defaultdict
import re

SAFE_RULES = {
    'champion-Naafiri-000', 'champion-Xerath-003', 'champion-Skarner-004',
    'champion-Cassiopeia-007', 'champion-Kassadin-008', 'champion-KSante-009',
    'champion-Sejuani-011', 'champion-XinZhao-012', 'champion-Tryndamere-016',
    'champion-Illaoi-019', 'champion-Wukong-022', 'champion-Veigar-024',
    'item-3041-040', 'item-2504-041', 'item-3137-042', 'item-4645-043',
    'item-3155-044', 'item-1052-045', 'player-Crownie-046', 'player-SkewMond-048',
    'player-BrokenBlade-049', 'expanded-Naafiri', 'expanded-RekSai',
    'expanded-MonkeyKing', 'expanded-Gangplank', 'expanded-Lissandra',
    'expanded-3157', 'expanded-4645', 'expanded-3077', 'expanded-1082',
    'item-leandry', 'item-nashers', 'rune-electricute', 'concept-cheater-recall',
}

GLOSSARY = 'https://github.com/ivystopia/ramyaura-transcripts/blob/main/GLOSSARY.md'
RIOT = 'https://ddragon.leagueoflegends.com/cdn/16.18.1/data/en_US/'
REFERENCES = {
    'champion': RIOT + 'champion.json',
    'item': RIOT + 'item.json',
    'rune': RIOT + 'runesReforged.json',
    'map_feature': 'https://www.leagueoflegends.com/en-us/news/game-updates/patch-26-1-notes/',
    'invis': GLOSSARY + '#passive-and-invis',
    'priority': GLOSSARY + '#priority',
    'krugs': 'https://wiki.leagueoflegends.com/en-us/Krug',
    'greed': GLOSSARY + '#team-timing',
    'Naak-Nako': 'https://liquipedia.net/leagueoflegends/Naak_Nako',
    'Geishuu': 'https://www.youtube.com/watch?v=lKF7_8MfeFs',
    'Arthur-Lanches': 'https://www.youtube.com/channel/UCRZG3K5lSo90em9yS88t99g',
    'RamyAura': 'https://www.youtube.com/@RamyAura',
    'Ramy': 'https://www.youtube.com/@RamyAura',
}

# Use established short forms where spoken. The entity ID, not extra words in
# the transcript, identifies the full champion, rune or item.
SPELLINGS = {
    'champion': {
        'Belveth': ("Bel'Veth", 'belveth'), 'Chogath': ("Cho'Gath", 'chogath'),
        'Velkoz': ("Vel'Koz", 'velkoz'), 'Khazix': ("Kha'Zix", 'khazix'),
        'Kaisa': ("Kai'Sa", 'kaisa'), 'KSante': ("K'Sante", 'ksante'),
        'Karthus': ('Karthus', 'carthus'), 'Viego': ('Viego', 'viago'),
        'Xayah': ('Xayah', 'zaya'), 'Tristana': ('Tristana', 'justana'),
        'Blitzcrank': ('Blitzcrank', 'blitz crank'),
        'Tryndamere': ('Trynd', 'trind'),
    },
    'item': {
        '3041': ("Mejai's", 'mejais'), '3115': ("Nashor's", 'nashors', "nash's"),
        '3089': ("Rabadon's", 'rabadons', 'rapidons'), '3157': ("Zhonya's", 'zhonyas'),
        '3118': ('Malignance', 'milignance'), '3083': ("Warmog's", 'warmogs'),
        '3142': ("Youmuu's", 'yomuus', 'youmuus'), '6653': ("Liandry's", 'liandrys'),
        '3742': ("Dead Man's", 'deadmans'), '8010': ("Bloodletter's", 'bloodletters'),
    },
    'player': {
        'Naak-Nako': ('Naak Nako', 'nack nako', 'knock knocko'),
        'Arthur-Lanches': ('Arthur Lanches', 'arthur lanchers'),
        'RamyAura': ('RamyAura', 'ramyura', 'remyaura'),
    },
    'rune': {'8230': ("Stormraider's", 'stormraiders')},
    'map_feature': {'Faelight': ('Faelight', 'fae light')},
}
# These forms can also refer to players, ordinary English or other champions.
# Require evidence of that champion elsewhere in the same upload as well as
# a local gameplay cue. Do not infer champions from other videos or the date.
HOMOPHONES = {
    'ivan': 'Ivern', 'echo': 'Ekko', 'kane': 'Kayn', 'diego': 'Viego',
    'action': 'Akshan', 'severe': 'Sivir', 'wei': 'Hwei', 'lok': 'Locke',
    'lock': 'Locke', 'niko': 'Neeko', 'neko': 'Neeko', 'scion': 'Sion',
    'jace': 'Jayce', 'silas': 'Sylas', 'lilia': 'Lillia', 'kiana': 'Qiyana',
    'zahan': 'Zaahen', 'zahn': 'Zaahen', 'zahen': 'Zaahen', 'jin': 'Jhin',
    'pant': 'Pantheon', 'trin': 'Tryndamere', 'zin': 'XinZhao',
}
SHORT_NAMES = {'Pantheon': 'Panth', 'Tryndamere': 'Trynd', 'XinZhao': 'Xin'}
# In ordinary English several of these are plurals. Limit the apostrophe
# correction to an item purchase, an item effect or the complete item name.
ITEM_SHORT_FORMS = {
    'banshees': ('3102', "Banshee's", 'veil'),
    'seekers': ('2420', "Seeker's", 'armguard'),
    'seraphs': ('3040', "Seraph's", 'embrace'),
    'serpents': ('6695', "Serpent's", 'fang'),
    'death cap': ('3089', 'Deathcap', None),
    'storm surge': ('4646', 'Stormsurge', None),
}
ALIASES = {alias: (kind, entity, name) for kind, group in SPELLINGS.items()
           for entity, (name, *variants) in group.items() for alias in variants}


def words(terms):
    alternatives = (re.escape(t).replace("'", "['’]") for t in sorted(set(terms), key=lambda t: (-len(t), t)))
    return re.compile(r"\b(?:" + '|'.join(alternatives) + r")\b", re.I)


TERMS = words([
    'static shift', 'static shiv', 'satic shiv', 'stattik shiv', 'stack shiv', 'static', 'satic', 'stattik',
    'mid jays', 'mid jace', 'pryo', 'eri', 'ahri', 'nefarious', 'crugs', 'geishu', 'greeting', 'rami', 'rammy',
    'the fury', 'fury', 'haunting guys', 'hunting guys', 'malignant', 'my legends', 'rel',
    *ALIASES, *HOMOPHONES, *ITEM_SHORT_FORMS,
])
VOCABULARY = words([*HOMOPHONES.values(), *SHORT_NAMES.values(), 'Xin Zhao', 'Rell', 'Naafiri',
                    'Dusk and Dawn', 'Dusk & Dawn', 'Statikk', 'Sett', 'Geishuu'])
CHAMP_BEFORE = re.compile(
    r"\b(?:vs\.?|versus|against|ban(?:ned|ning)?|gank(?:ed|ing)?|kill(?:ed|ing)?|blind(?:ed|ing)?|"
    r"kill on|die[ds]? to|ult(?:ed)?|outplay|dive|duel|beat|playing|(?:they|we) (?:have|picked)|"
    r"no flash|watch out for|well played,|flashed on)\s+(?:(?:the|a)\s+)?$", re.I)
CHAMP_AFTER = re.compile(
    r"^(?:(?:['’]s|\s+(?:is|was|should be|will be|could be|might be))?\s+"
    r"(?:top(?:side)?|mid|bot(?:side)?|jg|jungle|gank(?:s|ed|ing)?|pushing|pathing|no flash|"
    r"recall(?:ed|ing)|ult(?:ed|ing)?|flashed|has (?:no|the most CS|\d+ kills)|matchup|main|OTP|"
    r"respawn(?:ed|ing)|going top|coming out of base|needs push|popped off|1v1|"
    r"on (?:Herald|Baron|Scuttle|Drake)|here|there|dead|alive|behind us)\b"
    r"|(?:['’]s)?\s+[QWER]s?\b)", re.I)
ITEM_PURCHASE = re.compile(r"\b(?:buy(?:ing)?|bought|sell(?:ing)?|sold|rush(?:ing)?|"
                            r"build(?:ing)?|afford|gold for|enough for)\s+(?:(?:my|our|a)\s+)?$", re.I)
ITEM_BEFORE = re.compile(ITEM_PURCHASE.pattern + r"|\b(?:into|go(?:ing)?|went|have|has|get|got|towards)"
                         r"\s+(?:(?:my|our|a)\s+)?$", re.I)
ITEM_AFTER = re.compile(r"^\s+(?:first|second|third|next|into|proc(?:s|ced)?|build|rush|hit|spike)\b", re.I)
ITEM_CONTEXT = re.compile(r"\b(?:items?|build(?:ing)?|gold|buy|Nashor['’]?s|Liandry['’]?s|Terminus|"
                          r"Shadowflame|shrooms?|waveclear|auto push(?:es)?|recurve bow|"
                          r"Dusk and Dawn|Nashor|Aether Wisp|Omni Vamp|Mejai['’]?s)\b", re.I)
INVIS = re.compile(
    r"\b(?P<verb>go(?:es|ing)?|went|gone|stay(?:s|ed|ing)?|sitting|was|be|I['’]m)\s+"
    r"(?P<term>in\s+this|in\s+vi[sz]|invs|inviz)\b", re.I)
# Reject noun phrases (e.g. “in this bush”) even when the same sentence
# mentions stealth. A chunk ending after “this” may continue with a noun.
INVIS_END = re.compile(r"^\s*(?:$|[.!?,…;:]|(?:here|there)(?=\s*(?:[.!?,…;:]|$))|(?:somewhere|the first time|cheesing him)\b"
                       r"|in the (?:bush|brush)\b|under (?:the )?(?:tower|turret)\b)", re.I)
INVIS_BEFORE = re.compile(r"\b(?:standing still[?!.]?\s+[^?!.]{0,65}|auto,?\s+Q,?\s+auto,?\s+(?:then\s+)?)$", re.I)
INVIS_AFTER = re.compile(
    r"^(?:\s+(?:in the (?:bush|brush)|under (?:the )?(?:tower|turret)|somewhere he won['’]t expect)"
    r"|[.?!]\s+(?:and (?:that )?I was invis(?:ible)?|\w+ ult reveals me|why did I hit the wave)"
    r"|,\s+cheesing him)\b", re.I)
INVASION = re.compile(r"\bgo invade(?= (?:in )?the (?:bush|brush)\b)", re.I)
GOING_THIS = re.compile(r"\bgoing this(?=(?: here)?(?:[.?!]|$))", re.I)
RESOURCE = re.compile(r"\b(?:bar|resource|meter|rage|full|stack|costs?|generate|build up|regen|Renekton|Trynd(?:amere)?)\b", re.I)
FURY_AFTER = re.compile(r"^\s+(?:just did Grubs|can just ult|went on me|not being here|"
                        r"is (?:probably )?(?:bot|top|here|dead|around)|was looking for me)\b", re.I)
SOUND = re.compile(r"\b(?:audio|microphone|mic|headset|noise|crackle|internet|connection|sound|speakers?)\b", re.I)


def video_vocabulary(rows):
    """Collect exact terms from unedited speech and the creator's metadata."""
    result = defaultdict(set)
    for row in rows:
        source = row['source']
        terms = result[source['video_id']]
        for text in (source.get('title'), source.get('description'), row['text']):
            terms.update(m[0].lower().replace('&', 'and') for m in VOCABULARY.finditer(text or ''))
    return result


def question(start, end, original, replacement):
    return dict(api=original, start=start, end=end,
                target=f'Possible {replacement}; needs contextual review before correction.')


def contextual_term(match, vocabulary):
    text, start, end = match.string, match.start(), match.end()
    term = match[0].lower().replace('’', "'")
    left, right = text[max(0, start - 75):start], text[end:end + 75]
    if term in ALIASES:
        if term == 'zaya' and not (CHAMP_BEFORE.search(left) or CHAMP_AFTER.match(right)):
            return
        if term == "nash's" and not (ITEM_BEFORE.search(left) or ITEM_CONTEXT.search(left + ' ' + right)
                                   or re.search(r"\b(?:tooth|damage|dusk|teemo|first|riftmaker)\b", left + ' ' + right, re.I)):
            return
        return ALIASES[term]
    if term in ('rami', 'rammy') and (re.search(r"\block in,\s+$", left, re.I)
                                     or re.match(r"^,\s+(?:lock in|stop missing minions|don['’]t flash)\b", right, re.I)):
        return 'player', 'Ramy', 'Ramy'
    if term in ITEM_SHORT_FORMS:
        entity, name, suffix = ITEM_SHORT_FORMS[term]
        if ((suffix and re.match(r'^\s+' + suffix + r'\b', right, re.I)) or ITEM_PURCHASE.search(left)
                or re.search(r"\b(?:go|went|finish|proc|pop|into|buy|use)\s+(?:(?:the|my|a|their|his|our)\s+)?$", left, re.I)
                or ITEM_AFTER.match(right) or ITEM_CONTEXT.search(left + ' ' + right)):
            return 'item', entity, name
        return
    if term == 'geishu' and ('sett' in vocabulary or 'geishuu' in vocabulary):
        return 'player', 'Geishuu', 'Geishuu'
    if term in ('fury', 'the fury') and 'naafiri' in vocabulary:
        if (FURY_AFTER.match(right) and not RESOURCE.search(left[-36:] + ' ' + right[:36])
                and not re.search(r'\b(?:no|has|have|low on|more|zero|any|\d+)\s+$', left, re.I)):
            return 'champion', 'Naafiri', 'Naafiri'
    if term == 'rel' and 'rell' in vocabulary and CHAMP_AFTER.search(right):
        return 'champion', 'Rell', 'Rell'
    if term in HOMOPHONES:
        name = HOMOPHONES[term]
        short = SHORT_NAMES.get(name, name)
        if name.lower() not in vocabulary and short.lower() not in vocabulary:
            return
        if term == 'lock' and (re.match(r"^\s+(?:in|into|down|on|the|it|him|her|my|our|your|a)\b", right, re.I)
                               or re.search(r"\b(?:can|can['’]t|to|just|camera|target|will|should|must)\s+$", left, re.I)):
            return
        if term in ('action', 'echo', 'severe'):
            if term == 'severe' and not re.match(r"^(?:['’]s)?\s+(?:ult|[QWER]|flashed|has no flash)\b", right, re.I):
                return
            if re.search(r"\b(?:mic|audio|sound|voice|hear|some|any|more|much|delay|background)\b",
                         left[-24:] + ' ' + right[:24], re.I):
                return
            if re.match(r'^\s+(?:here|there|on|behind|going|main)\b', right, re.I):
                return
        if CHAMP_BEFORE.search(left) or CHAMP_AFTER.search(right):
            return 'champion', name, short
    if term in ('static shiv', 'static shift', 'stattik shiv', 'satic shiv', 'stack shiv'):
        if term == 'static shift' and SOUND.search(left[-40:] + ' ' + right[:40]):
            return
        if (term != 'static shift' or ITEM_CONTEXT.search(left + ' ' + right) or 'statikk' in vocabulary
                or re.match(r'^\s*(?:[.!?]\s+Lost [^.?!]{1,20} health|Teemo)\b', right, re.I)):
            return 'item', '3087', 'Statikk Shiv'
    if term in ('static', 'stattik', 'satic'):
        # Never expand a spoken nickname or edit a microphone complaint.
        if re.match(r"^\s+(?:noise|sound|shock|electricity|mic|audio|on|in|from|camera|IP|shift|field|position)\b", right, re.I):
            return
        if SOUND.search(left[-40:] + ' ' + right[:40]):
            return
        if ITEM_PURCHASE.search(left) or ((ITEM_BEFORE.search(left) or ITEM_AFTER.match(right)) and (
                'statikk' in vocabulary or ITEM_CONTEXT.search(left + ' ' + right))):
            return 'item', '3087', 'Statikk'
    if term in ('mid jays', 'mid jace') and re.search(r"\b(?:sell|selling|sold|buy|bought|rush|stack|stacks on)\s+$", left, re.I):
        return 'item', '3041', "Mejai's"
    if term in ('haunting guys', 'hunting guys') and (
            ITEM_BEFORE.search(left) or ITEM_AFTER.match(right)
            or re.search(r"\b(?:gold|Liandry['’]?s?|Bloodletter['’]?s|Fated Ashes|procs?|extra)\b", left + ' ' + right, re.I)):
        return 'item', '3147', 'Haunting Guise'
    if term in ('malignant', 'my legends') and re.search(r'\b(?:buy|build|farm for|rush|get|finish)\s+$', left, re.I):
        if re.match(r'^(?:[.!?,]|$|\s+(?:first|second|and then|into)\b)', right, re.I):
            return 'item', '3118', 'my Malignance' if term == 'my legends' and not left.lower().endswith('farm for ') else 'Malignance'
    if term == 'pryo' and re.search(r"\b(?:lost|have|with|get|got|lane|mid|top|bot)\s+$", left, re.I):
        return 'concept', 'priority', 'prio'
    if term == 'eri' and re.search(r"\b(?:runes?|ignite|comet|PTA|grasp|scorch|TP|aery)\b", left + ' ' + right, re.I):
        return 'rune', '8214', 'Aery'
    # Ahri is a real champion. Require rune-specific phrasing rather than
    # changing her name whenever someone mentions a rune in the same game.
    if term == 'ahri' and (re.match(r"^\s+(?:outvalue(?:s)? (?:PTA|Comet|Grasp)|procs on Q and on (?:your )?auto)\b", right, re.I)
                           or re.search(r"\btype of rune,? then I(?: would|['’]d) go\s+$", left, re.I)):
        return 'rune', '8214', 'Aery'
    if term == 'nefarious' and re.match(r"^\s+(?:is |was )?(?:pathing|recalling|ganking|bot side|top side)\b", right, re.I):
        return 'champion', 'Naafiri', 'Naafiri' if re.match(r'^\s+(?:is|was)\b', right, re.I) else "Naafiri's"
    if term == 'crugs' and re.search(r"\b(?:my|their|the|these|our|little|farm|taking|his|her|no)\s+$", left, re.I):
        return 'concept', 'krugs', 'Krugs'
    if term == 'greeting':
        if (re.match(r"^\s+(?:a little bit\s+)?for\s+(?:(?:just|one|an?|the|this|more|extra|another)\s+)*"
                     r"(?:waves?|plates?|CS|gold|Gromp|Krugs|camps?|cannon|towers?|kills?)\b", right, re.I)
                or (re.search(r"\bstop\s+$", left, re.I) and re.match(r"^[.!]\s+Let['’]s recall\b", right, re.I))):
            return 'concept', 'greed', 'greeding'


def reading_decisions(text, proposed, vocabulary=()):
    """All offsets are in immutable text. Explicit archive decisions win."""
    edits, uncertain = [], []

    def taken(start, end):
        return any(start < e['end'] and end > e['start'] for e in edits + uncertain)

    def add(start, end, kind, entity, replacement):
        original = text[start:end]
        if original == replacement or taken(start, end):
            return
        url = REFERENCES[entity if kind in ('concept', 'player') else kind]
        edits.append(dict(start=start, end=end, original=original, replacement=replacement,
                          entity_kind=kind, entity_id=entity, rule_id='reading-' + kind + '-' + entity,
                          source_url=url, basis='League terminology in the surrounding speech or a distinctive spelling variant.',
                          review='curated_terminology_rule_not_full_audio_review'))

    # An ambiguous lexicon match is promoted only when this rule agrees on
    # the entity. A longer match may include a misheard adjacent word.
    candidates = []
    for match in TERMS.finditer(text):
        choice = contextual_term(match, vocabulary)
        if choice:
            candidates.append((match.start(), match.end(), *choice))
    for e in proposed:
        if e['rule_id'] in SAFE_RULES:
            edits.append(e)
            continue
        if (e['rule_id'] == 'item-2510-038' and e.get('entity_id') == '2510'
                and 'dusk and dawn' in vocabulary):
            # Keep the source lexicon's date gate. Duskblade is itself an
            # item, so require a contemporary purchase and corroboration.
            left = text[max(0, e['start'] - 80):e['start']]
            right = text[e['end']:e['end'] + 80]
            if ((ITEM_BEFORE.search(left) or ITEM_AFTER.match(right))
                    and not re.search(r"\b(?:old|removed|used to|miss|remember|before they|back then|"
                                      r"lethality|Draktharr|Arena|unlike|instead of|replaced|buffed|nerfed|"
                                      r"season \d+|last season|years? ago|back when|before it|back in)\b",
                                      left + ' ' + right, re.I)):
                add(e['start'], e['end'], 'item', '2510', 'Dusk and Dawn')
                continue
        if e.get('review') == 'curated_terminology_rule_not_full_audio_review' and any(
                a <= e['start'] and b >= e['end'] and (kind, entity) == (e['entity_kind'], e['entity_id'])
                for a, b, kind, entity, _ in candidates):
            continue
        uncertain.append(question(e['start'], e['end'], e['original'], e['replacement']))
    for candidate in candidates:
        add(*candidate)
    for match in GOING_THIS.finditer(text):
        if taken(*match.span()):
            continue
        left = text[max(0, match.start() - 80):match.start()]
        right = text[match.end():match.end() + 80]
        if re.search(r"\b(?:bush|brush)\b.*\bsaw me $", left, re.I):
            add(*match.span(), 'concept', 'invis', 'go invis')
        elif not left.strip() or re.search(r'[.!?]\s+$', left):
            if re.search(r"\b(?:tower|turret)['’]s still spotting me\b", right, re.I):
                add(*match.span(), 'concept', 'invis', 'Go invis')
            else:
                uncertain.append(question(*match.span(), match[0], 'Go invis'))
    for match in INVASION.finditer(text):
        if not taken(*match.span()):
            uncertain.append(question(match.start(), match.end(), match[0], 'go invis'))
    for match in INVIS.finditer(text):
        start, end = match.span('term')
        original = match['term']
        if taken(start, end):
            continue
        if re.fullmatch(r'in\s+this', original, re.I):
            after = text[end:end + 100]
            if not INVIS_END.match(after):
                continue
            before = text[max(0, match.start() - 96):match.start()]
            if not after.strip() or not (INVIS_BEFORE.search(before) or INVIS_AFTER.match(after)):
                uncertain.append(question(start, end, original, 'invis'))
                continue
        add(start, end, 'concept', 'invis', 'invis')
    return sorted(edits, key=lambda e: e['start']), sorted(uncertain, key=lambda e: e['start'])
