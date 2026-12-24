"""Reading changes must be reversible and limited to the intended context."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from reading_rules import reading_decisions, video_vocabulary
from validate import check_transcript, check_uncertainties


def proposal(text, original, replacement, kind, entity, rule):
    start = text.index(original)
    return dict(start=start, end=start + len(original), original=original, replacement=replacement,
                entity_kind=kind, entity_id=entity, rule_id=rule,
                review='curated_terminology_rule_not_full_audio_review')


class ReadingRulesTest(unittest.TestCase):
    def check(self, text, expected, questions=(), proposals=(), vocabulary=()):
        edits, uncertain = reading_decisions(text, proposals, vocabulary)
        check_uncertainties(dict(text_original=text, terminology_uncertainties=uncertain,
                                 terminology_corrections=edits, chunk_key='test'))
        self.assertEqual([u['api'] for u in uncertain], list(questions))
        for u in uncertain:
            self.assertEqual(text[u['start']:u['end']], u['api'])
        result = text
        last = len(text)
        for e in reversed(edits):
            self.assertLessEqual(e['end'], last)
            last = e['start']
            self.assertEqual(text[e['start']:e['end']], e['original'])
            result = result[:e['start']] + e['replacement'] + result[e['end']:]
        self.assertEqual(result, expected)

    def test_yorick_clip_preserves_the_location(self):
        original = ("Why is Teemo standing still? He didn't realize I was trying to go in this. "
                    "And I was invisible. Could be in this bush.")
        self.check(original, original.replace('go in this.', 'go invis.'))
        self.check('Auto Q, auto, then go in this. Go in this under tower.',
                   'Auto Q, auto, then go invis. Go invis under tower.')
        self.check('I’ll go in this in the bush first. I was in Viz anyway.',
                   'I’ll go invis in the bush first. I was invis anyway.')

    def test_no_general_rewrite(self):
        for text in ("I’m in this game. Stay in this fight. Where do I go in this matchup?",
                     "Standing still. Go in this bush. I was in this lane.",
                     "Go invade. She can go invisible. I went invis. I'm going in this direction."):
            self.check(text, text)

    def test_weak_context_and_chunk_boundary_are_review_only(self):
        text = "I'm in this. Just go in this"
        self.check(text, text, ['in this', 'in this'])

    def test_preserves_an_existing_decision(self):
        text = 'Go in this under tower.'
        proposed = dict(start=3, end=10, original='in this', replacement='something', rule_id='review-only')
        self.check(text, text, ['in this'], [proposed])

    def test_going_this_and_invading_are_different_actions(self):
        self.check('He warded the bush, so he saw me going this here.',
                   'He warded the bush, so he saw me go invis here.')
        self.check("Going this. Wait. The tower's still spotting me.",
                   "Go invis. Wait. The tower's still spotting me.")
        text = 'Going this. I can go invade the bush.'
        self.check(text, text, ['Going this', 'go invade'])
        text = "I'm going this way. What am I going this game? Go invade red. Standing still. Go in this here bush."
        self.check(text, text)

    def test_vocabulary_uses_only_original_words_from_this_upload(self):
        rows = [
            dict(source=dict(video_id='first', title='Dusk & Dawn', description='Teemo vs Jayce top'), text='Ivern ganked.'),
            dict(source=dict(video_id='second', description=None), text='Ban Jace. Ivan is top.'),
            dict(source=dict(video_id='first'), text='Neeko is here.'),
        ]
        vocab = video_vocabulary(rows)
        self.assertEqual(vocab['first'], {'dusk and dawn', 'jayce', 'ivern', 'neeko'})
        self.assertEqual(vocab['second'], set())
        text = rows[1]['text']
        proposals = [proposal(text, 'Jace', 'Jayce', 'champion', 'Jayce', 'champion-Jayce-017')]
        self.check(text, 'Ban Jayce. Ivern is top.', proposals=proposals, vocabulary=vocab['first'])
        self.check(text, text, ['Jace'], proposals, vocab['second'])

    def test_homophones_need_gameplay_context(self):
        names = {'ivern', 'ekko', 'locke', 'akshan', 'sivir', 'jayce', 'neeko', 'pantheon', 'tryndamere'}
        self.check("Ivan's bot. Lock has no ult. Echo Q. Dodge the pant Q. I beat Trin.",
                   "Ivern's bot. Locke has no ult. Ekko Q. Dodge the Panth Q. I beat Trynd.", vocabulary=names)
        for text in ("Lock in, guys. I just lock my camera. The target lock is on.",
                     "I hear an echo on the mic. There is some action here. The delay is severe.",
                     "Hello, Ivan. Thanks, Jace. Naut, Neko. Rami Malek. It's a severe matchup issue.",
                     "We're going to lock in Teemo. I have no idea where the action is."):
            self.check(text, text, vocabulary=names)

    def test_longer_item_phrase_wins_over_one_word_proposal(self):
        text = 'They think static shift Teemo is too oppressive.'
        proposed = proposal(text, 'static', 'Statikk Shiv', 'item', '3087', 'item-3087-039')
        self.check(text, 'They think Statikk Shiv Teemo is too oppressive.', proposals=[proposed])
        self.check('Sometimes I really hate static shift. Lost half my health because of it.',
                   'Sometimes I really hate Statikk Shiv. Lost half my health because of it.')
        self.check('Buy Static, then stack Shiv. Get a Static Shiv.',
                   'Buy Statikk, then Statikk Shiv. Get a Statikk Shiv.')
        text = 'I have static on my mic. A static IP. Static noise. The camera is static.'
        self.check(text, text, vocabulary={'statikk'})
        text = 'It was a static shift in the audio.'
        self.check(text, text)

    def test_keep_conflicting_or_manually_reviewed_spans(self):
        text = 'We could buy Static Shiv now.'
        proposed = proposal(text, 'Static', 'Other', 'item', '9999', 'different-item')
        self.check(text, text, ['Static'], [proposed])
        proposed.update(entity_id='3087', review='manual')
        self.check(text, text, ['Static'], [proposed])
        text = 'Zhonyas then Warmogs.'
        safe = proposal(text, 'Zhonyas', "Zhonya's", 'item', '3157', 'expanded-3157')
        self.check(text, "Zhonya's then Warmog's.", proposals=[safe])
        self.assertEqual(reading_decisions(text, [safe])[0][0], safe)

    def test_duskblade_needs_the_dated_lexicon_proposal_and_corroboration(self):
        def item(text):
            return [proposal(text, 'Duskblade', 'Dusk and Dawn', 'item', '2510', 'item-2510-038')]
        text = "Let's recall and buy Duskblade."
        vocabulary = {'dusk and dawn'}
        self.check(text, "Let's recall and buy Dusk and Dawn.", proposals=item(text), vocabulary=vocabulary)
        self.check(text, text, vocabulary=vocabulary)
        self.check(text, text, ['Duskblade'], item(text))
        for text in ('I used to buy Duskblade.', 'Buy Duskblade of Draktharr.', 'Remember when we rushed Duskblade?',
                     'In Arena I would buy Duskblade.', 'I miss Duskblade.', 'Duskblade was removed.'):
            self.check(text, text, ['Duskblade'], item(text), vocabulary)

    def test_contextual_terms_and_unicode_offsets(self):
        self.check("I’ll sell mid Jays, buy Nash’s Tooth and build haunting guys. Ignite and Eri.",
                   "I’ll sell Mejai's, buy Nashor's Tooth and build Haunting Guise. Ignite and Aery.")
        self.check('Ramyura vs Belveth, Chogath, Velkoz. Lock in, Rami.',
                   "RamyAura vs Bel'Veth, Cho'Gath, Vel'Koz. Lock in, Ramy.")
        self.check("I have pryo. Taking the crugs. Try to get malignant first.",
                   "I have prio. Taking the Krugs. Try to get Malignance first.")
        self.check("I’m greeting for one extra wave. Let's stop greeting. Let's recall.",
                   "I’m greeding for one extra wave. Let's stop greeding. Let's recall.")
        for text in ("Greetings from Poland. Thanks for the greeting.", 'This is the greeting for our viewers.',
                     "John Nash's theory. They're hunting guys in the jungle.", "Hey, Eri. The mid Jays fan."):
            self.check(text, text)

    def test_real_names_and_resources_stay_intact(self):
        self.check('Ahri outvalue PTA in lane? Ahri procs on Q and on your auto attacks.',
                   'Aery outvalue PTA in lane? Aery procs on Q and on your auto attacks.')
        text = 'Ahri has no charm. I take Ignite and Aery into Ahri. Ahri has TP.'
        self.check(text, text, vocabulary={'aery'})
        self.check('The Fury is bot. Fury just did Grubs.', 'Naafiri is bot. Naafiri just did Grubs.',
                   vocabulary={'naafiri'})
        for text in ('Renekton has full Fury. Watch the Fury bar.', 'He has no Fury. He’s low on Fury.',
                     'His Fury is probably full. Tryndamere can build up Fury.'):
            self.check(text, text, vocabulary={'naafiri'})

    def test_possessives_in_item_names_and_ordinary_plurals(self):
        self.check('Buy Seekers. Go Banshees next. I prefer Serpents Fang.',
                   "Buy Seeker's. Go Banshee's next. I prefer Serpent's Fang.")
        self.check('Build Death cap. Finish Seraphs Embrace.', "Build Deathcap. Finish Seraph's Embrace.")
        text = 'Job seekers and treasure seekers. They saw three serpents. A storm surge warning.'
        self.check(text, text)


class PublicationConsistencyTests(unittest.TestCase):
    def test_markdown_quotes_and_flags_follow_each_passage(self):
        row = dict(chunk_key='clip', text="  He's invis & hidden.\nQ_1  ", terminology_uncertainties=[])
        doc = '<a id="p-clip"></a>\n\n> He\'s invis &amp; hidden.\n> Q\\_1\n'
        check_transcript(doc, [row])
        for wrong in (doc.replace('invis', 'in this'), doc.replace('clip', 'unknown'),
                      doc + '\n**Unresolved wording:** check this passage', doc + doc):
            with self.assertRaises(SystemExit):
                check_transcript(wrong, [row])

    def test_flags_refer_to_original_text_and_cannot_overlap(self):
        flag = dict(start=3, end=10, api='in this')
        row = dict(chunk_key='clip', text_original='Go in this.', terminology_uncertainties=[flag],
                   terminology_corrections=[])
        check_uncertainties(row)
        for bad in (dict(terminology_uncertainties=[dict(flag, api='invis')]),
                    dict(terminology_uncertainties=[flag, flag]),
                    dict(terminology_corrections=[dict(start=4, end=7)])):
            with self.assertRaises(SystemExit):
                check_uncertainties({**row, **bad})
