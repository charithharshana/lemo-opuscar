import unittest

import narration_source


class SentenceSplitTest(unittest.TestCase):
    def test_abbreviations_decimals_and_initials_do_not_end_sentences(self):
        text = (
            'Dr. Smith arrived at 3.14 p.m. with J. R. Tolkien. '
            'They said, "Hello." Then they left.'
        )
        lines = narration_source.segment_narration_source(text)
        self.assertEqual(len(lines), 1)
        self.assertIn('Dr. Smith arrived at 3.14 p.m.', lines[0])
        self.assertIn('J. R. Tolkien.', lines[0])

    def test_quotes_stay_with_their_sentence(self):
        lines = narration_source.segment_narration_source(
            'She asked, "Is it done?" He nodded. Nobody spoke after that.'
        )
        self.assertEqual(len(lines), 1)
        self.assertIn('"Is it done?"', lines[0])

    def test_tiny_sentences_are_not_one_request_each(self):
        text = ' '.join(['Go.'] * 120)
        lines = narration_source.segment_narration_source(text)
        self.assertGreater(len(lines), 1)
        self.assertLess(len(lines), 30)
        self.assertEqual(' '.join(lines).replace(' ', ''), 'Go.' * 120)

    def test_short_standalone_paragraphs_merge(self):
        lines = narration_source.segment_narration_source('Yes.\n\nNo.\n\nMaybe.')
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0], 'Yes. No. Maybe.')

    def test_long_sentence_splits_near_clauses(self):
        text = (
            'This is a deliberately long sentence, with many clauses, that keeps '
            'going and going, because we want to see whether the splitter keeps '
            'each line natural, rather than making a line that is far too long, '
            'and it should split somewhere sensible near a comma or another '
            'clause boundary, without creating a tiny last line.'
        )
        lines = narration_source.segment_narration_source(text)
        self.assertGreater(len(lines), 1)
        self.assertTrue(all(len(line) <= narration_source.MAX_SEGMENT_CHARS for line in lines))
        self.assertTrue(all(narration_source.word_count(line) > 1 for line in lines))

    def test_paragraph_boundaries_are_kept_when_lines_are_substantial(self):
        text = (
            'The first paragraph has enough words to stand as its own line today.\n\n'
            'The second paragraph also has enough words to stand as its own line.'
        )
        lines = narration_source.segment_narration_source(text)
        self.assertEqual(len(lines), 2)

    def test_source_limits_are_enforced(self):
        with self.assertRaises(narration_source.SourceError):
            narration_source.segment_narration_source('')
        with self.assertRaises(narration_source.SourceError):
            narration_source.segment_narration_source('x' * (narration_source.MAX_TOTAL_CHARS + 1))
        with self.assertRaises(narration_source.SourceError):
            narration_source.segment_narration_source('bad\x00text')


class SourceRecordTest(unittest.TestCase):
    def test_revision_changes_with_text_and_ids_are_stable(self):
        first = narration_source.build_narration_source(
            'First paragraph has enough words to stand alone.\n\n'
            'Second paragraph has enough words to stand alone.'
        )
        self.assertEqual(first['language'], 'en')
        self.assertEqual(len(first['lines']), 2)
        second = narration_source.build_narration_source(
            'First paragraph has enough words to stand alone.\n\n'
            'Second paragraph has enough words to stand alone.',
            previous=first['lines'],
        )
        self.assertEqual(second['revision'], first['revision'])
        self.assertEqual([line['id'] for line in second['lines']], [line['id'] for line in first['lines']])
        edited = narration_source.build_narration_source(
            'First paragraph has enough words to stand alone.\n\n'
            'A new middle paragraph has enough words to stand alone.\n\n'
            'Second paragraph has enough words to stand alone.',
            previous=first['lines'],
        )
        self.assertNotEqual(edited['revision'], first['revision'])
        self.assertEqual(edited['lines'][0]['id'], first['lines'][0]['id'])
        self.assertEqual(edited['lines'][-1]['id'], first['lines'][-1]['id'])
        self.assertNotIn(edited['lines'][1]['id'], {line['id'] for line in first['lines']})

    def test_duplicate_text_gets_distinct_ids(self):
        record = narration_source.build_narration_source(
            'A repeated sentence with enough words stands alone.\n\n'
            'A repeated sentence with enough words stands alone.'
        )
        self.assertEqual(len(record['lines']), 2)
        self.assertNotEqual(record['lines'][0]['id'], record['lines'][1]['id'])

    def test_canonical_source_recomputes_revision_and_rejects_bad_records(self):
        record = narration_source.build_narration_source(
            'One complete sentence with enough words to stand alone.'
        )
        canonical = narration_source.canonical_source(record)
        self.assertEqual(canonical['revision'], record['revision'])
        with self.assertRaises(narration_source.SourceError):
            narration_source.canonical_source({'schema': 1, 'text': 'x', 'lines': []})
        with self.assertRaises(narration_source.SourceError):
            narration_source.canonical_source({
                'schema': 1,
                'text': 'x',
                'lines': [{'id': '../bad', 'text': 'x'}],
            })
        tampered = dict(record)
        tampered['lines'] = [{'id': record['lines'][0]['id'], 'text': 'Different words.'}]
        with self.assertRaises(narration_source.SourceError):
            narration_source.canonical_source(tampered)


if __name__ == '__main__':
    unittest.main()
