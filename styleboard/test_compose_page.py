import hashlib
import json
import os
import re
import tempfile
import unittest
from unittest import mock

import compose


HERE = os.path.dirname(os.path.abspath(__file__))


def css_block(css, selector):
    start = css.index(selector)
    opening = css.index('{', start)
    depth = 0
    for index in range(opening, len(css)):
        if css[index] == '{':
            depth += 1
        elif css[index] == '}':
            depth -= 1
            if depth == 0:
                return css[opening:index + 1]
    raise AssertionError('unclosed CSS block: %s' % selector)


class ComposePageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(HERE, 'catalog.json'), encoding='utf-8') as handle:
            cls.styles = json.load(handle)
        cls.html = compose.render(cls.styles)

    def stylesheet_href(self, name, page=None):
        match = re.search(r'<link rel="stylesheet" href="([^"]*%s[^"]*)">' % re.escape(name), page or self.html)
        self.assertIsNotNone(match, name)
        return match.group(1)

    def test_lists_every_published_style(self):
        slugs = re.findall(r'<option value="([a-z0-9-]+)" data-name=', self.html)
        self.assertEqual(len(slugs), len(self.styles))
        self.assertEqual(set(slugs), {style['slug'] for style in self.styles})

    def option_for(self, slug):
        marker = '<option value="%s"' % slug
        start = self.html.index(marker)
        end = self.html.index('</option>', start)
        return self.html[start:end + len('</option>')]

    def test_style_options_carry_name_category_needs_and_evidence(self):
        self.assertIn('data-name="%s"' % compose.E(self.styles[0]['en']), self.html)
        self.assertIn('data-cat="%s"' % compose.E(self.styles[0]['cat_en']), self.html)
        image_style = next(style for style in self.styles if 'image-generation' in (style.get('needs') or []))
        option = self.option_for(image_style['slug'])
        self.assertIn('data-needs="1"', option)
        self.assertIn('✦', option)
        evidence_style = next(style for style in self.styles if style['cat_en'] == 'Edit & Documentary')
        self.assertIn('data-evidence="1"', self.option_for(evidence_style['slug']))
        self.assertIn('data-evidence="1"', self.option_for('archive-lighttable'))
        self.assertIn('data-evidence="1"', self.option_for('vintage-collage'))
        code_style = next(style for style in self.styles if style['cat_en'] not in ('Edit & Documentary', 'Instruments & Evidence', 'Print & Printmaking'))
        self.assertIn('data-evidence="0"', self.option_for(code_style['slug']))

    def test_runtime_is_explained_as_video_length(self):
        self.assertIn('for="runtime">Video length</label>', self.html)
        self.assertIn('placeholder="Auto — based on the story"', self.html)
        self.assertIn('Optional target, like 2 minutes.', self.html)
        self.assertIn('Auto lets the story set the length', self.html)

    def test_image_model_offers_exactly_the_five_verified_models(self):
        select = re.search(r'<select id="image-model".*?</select>', self.html, re.S).group(0)
        ids = re.findall(r'<option value="(gpt-image-[^"]+)"', select)
        self.assertEqual(ids, [
            'gpt-image-2.5',
            'gpt-image-2.5-flare',
            'gpt-image-2.5-sunburst',
            'gpt-image-2.6-flare',
            'gpt-image-2.6-sunburst',
        ])
        self.assertIn('<option value="gpt-image-2.6-flare" selected>', select)
        self.assertNotIn('<option value="gpt-image-2.6"', select)
        labels = re.findall(r'<option value="(gpt-image-[^"]+)"[^>]*>([^<]+)</option>', select)
        self.assertEqual([label for _, label in labels], [
            'GPT Image 2.5',
            'GPT Image 2.5 Flare',
            'GPT Image 2.5 Sunburst',
            'GPT Image 2.6 Flare (default)',
            'GPT Image 2.6 Sunburst',
        ])
        for _, label in labels:
            self.assertNotIn('gpt-image', label)
        self.assertIn('Five verified A6 models', self.html)
        self.assertIn('choosing one never starts generation', self.html)

    def test_voice_is_a_native_dropdown_that_waits_for_the_local_launcher(self):
        select = re.search(r'<select id="voice".*?</select>', self.html, re.S).group(0)
        self.assertIn('Automatic — language default', select)
        self.assertEqual(len(re.findall(r'<option ', select)), 1)
        self.assertNotIn('clone_', select)
        self.assertIn('id="voice-status"', self.html)
        self.assertIn('id="voice-warning"', self.html)
        self.assertIn('id="voice-retry"', self.html)
        self.assertIn('All AI33 clone voices load from the local launcher', self.html)
        self.assertIn('exact name and id', self.html)

    def test_save_settings_sits_next_to_the_brief_settings_title(self):
        head = re.search(r'<div class="cp-panel-head">.*?</div>', self.html, re.S).group(0)
        self.assertIn('Brief settings', head)
        self.assertIn('id="save-settings"', head)
        self.assertIn('type="button"', head)
        self.assertIn('id="settings-status"', self.html)
        self.assertIn('Saved preferences return on reload and on a new brief', self.html)
        self.assertIn('name="storyboard"', self.html)
        self.assertIn('id="storyboard"', self.html)

    def test_storyboard_is_a_dropdown_with_a_default_and_no_option(self):
        select = re.search(r'<select id="storyboard".*?</select>', self.html, re.S).group(0)
        self.assertIn('name="storyboard"', select)
        self.assertIn('<option value="" selected>Default — 6–9 key shots with approval</option>', select)
        self.assertIn('<option value="no">No storyboard</option>', select)
        self.assertIn('Default renders 6–9 key shots and stops for your approval', self.html)
        self.assertIn('No storyboard omits that deliverable and its approval gate', self.html)
        self.assertIn('paid-generation and visual-look approvals still apply', self.html)
        self.assertNotIn('Always on: 6–9 key shots', self.html)
        self.assertNotIn('value="yes">Yes, with approval', self.html)

    def test_attach_control_is_near_settings_and_accepts_multiple_files(self):
        foot = self.html[self.html.index('<div class="cp-compose-foot">'):self.html.index('<p class="cp-hint"')]
        self.assertIn('id="settings"', foot)
        self.assertIn('id="attach-button"', foot)
        self.assertIn('aria-label="Attach files"', foot)
        self.assertIn('id="attachments-input"', foot)
        self.assertIn('type="file"', foot)
        self.assertIn('multiple', foot)
        self.assertNotIn('fakepath', self.html)
        self.assertIn('id="attachment-list"', self.html)
        self.assertIn('id="attachment-summary"', self.html)
        self.assertIn('id="attach-tray"', self.html)

    def test_new_brief_and_discard_dialog_are_present(self):
        self.assertIn('id="new-brief"', self.html)
        self.assertIn('type="button"', self.html)
        self.assertIn('id="discard-dialog"', self.html)
        self.assertIn('Discard unsaved settings?', self.html)
        self.assertIn('keeps your last saved settings', self.html)
        self.assertIn('id="discard-cancel"', self.html)
        self.assertIn('id="discard-confirm"', self.html)

    def test_image_controls_do_not_offer_contradictions(self):
        self.assertIn('value="generated"', self.html)
        self.assertIn('Generated stills only if needed', self.html)
        self.assertIn('A preference, not a generation request.', self.html)
        self.assertIn('aria-describedby="images-help image-warning"', self.html)
        self.assertIn('id="image-warning"', self.html)

    def test_music_offers_the_style_score_supplied_music_and_no_music(self):
        music = re.search(r'<select id="music".*?</select>', self.html, re.S).group(0)
        self.assertIn('<option value="">Style score (default)</option>', music)
        self.assertIn('<option value="supplied">I supply the music</option>', music)
        self.assertIn('<option value="none">No music</option>', music)

    def test_subtitles_and_narration_are_explicit(self):
        self.assertIn('No burned-in captions', self.html)
        self.assertIn('sidecar whenever the film has narration', self.html)
        self.assertIn('id="narration"', self.html)
        self.assertIn('name="narration"', self.html)

    def test_every_brief_field_stays_inside_the_form(self):
        start = self.html.index('<form class="cp-form" id="compose-form"')
        form = self.html[start:self.html.index('</form>', start)]
        for name in ('topic', 'instructions', 'style', 'runtime', 'language', 'voice', 'narration',
                     'picture', 'subtitles', 'images', 'music', 'storyboard', 'imageModel'):
            self.assertIn('name="%s"' % name, form)
        self.assertIn('id="attachments-input"', form)

    def test_the_full_style_index_is_linked(self):
        self.assertIn('Full style index', self.html)
        self.assertIn('styles/README.md', self.html)
        self.assertNotIn('paste the full list', self.html)

    def test_page_is_english_only_and_noindex(self):
        self.assertIn('<html lang="en">', self.html)
        self.assertIn('content="noindex"', self.html)
        self.assertNotIn('hreflang="zh-CN"', self.html)
        self.assertNotIn('lang="zh', self.html)

    def test_page_has_the_chat_surface_and_no_media(self):
        for needle in ('id="compose-form"', 'id="prompt-preview"', 'id="copy-prompt"', 'id="copy-status"',
                       'id="copy-block"', 'id="empty-state"', 'id="transcript"', 'id="user-brief"',
                       'id="compose-submit"', 'id="settings"', 'id="topic"', 'id="instructions"',
                       'id="save-settings"', 'id="settings-status"', 'id="attach-button"', 'id="new-brief"',
                       'id="voice"', 'id="voice-status"', 'id="voice-warning"', 'id="image-model"',
                       'id="storyboard"', 'id="storyboard-help"',
                       'id="attachment-list"', 'id="discard-dialog"', 'role="status"'):
            self.assertIn(needle, self.html)
        self.assertIn('<section class="cp-transcript" id="transcript" aria-label="Your brief and prompt" hidden>', self.html)
        self.assertIn('<details class="cp-settings" id="settings">', self.html)
        self.assertIn('<textarea id="topic" name="topic"', self.html)
        self.assertIn('<textarea id="instructions" name="instructions"', self.html)
        self.assertNotIn('<video', self.html)
        self.assertNotIn('<iframe', self.html)
        for src in re.findall(r'<script[^>]+src="([^"]+)"', self.html):
            self.assertTrue(src.startswith('../assets/'), src)

    def test_the_old_intro_copy_is_gone(self):
        for line in ('Write the brief', 'Copy the prompt.', 'Pick a real catalog style',
                     'This page writes text', 'Prompt only'):
            self.assertNotIn(line, self.html)

    def test_provider_footer_is_removed(self):
        self.assertNotIn('cp-scope-details', self.html)
        self.assertNotIn('About provider use and data', self.html)
        self.assertNotIn('Built locally, prompt text only', self.html)
        self.assertNotIn('provider use and data', self.html.lower())
        self.assertNotIn('<footer', self.html)
        self.assertEqual(self.html.count('<h1'), 1)
        with open(os.path.join(HERE, 'assets', 'compose.css'), encoding='utf-8') as handle:
            css = handle.read()
        self.assertNotIn('.cp-scope-details', css)

    def test_header_keeps_original_brand_new_brief_and_workbench(self):
        start = self.html.index('<header class="cp-top">')
        header = self.html[start:self.html.index('</header>', start)]
        self.assertIn('class="cp-brand"', header)
        self.assertIn('>OPUSCAR</span>', header)
        self.assertIn('>Composer</span>', header)
        self.assertIn('id="new-brief"', header)
        self.assertIn('>New brief</button>', header)
        self.assertIn('The Workbench', header)
        self.assertNotIn('role="tab"', header)
        self.assertNotIn('cp-tab', header)
        with open(os.path.join(HERE, 'assets', 'compose.css'), encoding='utf-8') as handle:
            css = handle.read()
        top = css_block(css, '.cp-top-inner {')
        self.assertIn('display: flex;', top)
        self.assertIn('justify-content: space-between;', top)
        self.assertIn('max-width: 1120px;', top)
        self.assertIn('border-radius: 999px;', css_block(css, '.cp-new {'))

    def test_original_centered_hero_and_lower_composer_are_preserved(self):
        stage = self.html.index('<div class="cp-stage" id="stage">')
        compose_zone = self.html.index('<div class="cp-compose-zone">')
        empty = self.html.index('<section class="cp-empty"', stage)
        self.assertLess(stage, empty)
        self.assertLess(empty, compose_zone)
        hero = self.html[empty:compose_zone]
        self.assertIn('What film should we make?', hero)
        self.assertIn('How tides work', hero)
        self.assertIn('A family coffee farm', hero)
        self.assertIn('<div class="cp-composer">', self.html[compose_zone:])
        with open(os.path.join(HERE, 'assets', 'compose.css'), encoding='utf-8') as handle:
            css = handle.read()
        empty_block = css_block(css, '.cp-empty {')
        self.assertIn('max-width: min(100%, 720px);', empty_block)
        self.assertIn('margin: auto;', empty_block)
        self.assertIn('text-align: center;', empty_block)
        self.assertIn('width: min(100%, var(--cp-chat));', css_block(css, '.cp-form {'))

    def test_local_narration_panel_has_explicit_paid_confirmation(self):
        for needle in (
            'id="narration-panel"',
            'id="narration-project"',
            'id="narration-voice"',
            'class="cp-narration-utility"',
            'class="cp-narration-utility-body"',
            'class="cp-narration-record"',
            '>Recording<',
            'id="narration-source"',
            'id="narration-save"',
            'id="narration-source-status"',
            'id="narration-source-meta"',
            'id="narration-source-warning"',
            'id="narration-segments-details"',
            'id="narration-lines"',
            'id="narration-refresh"',
            'id="narration-count"',
            'id="narration-no-asr"',
            'id="narration-warning"',
            'id="narration-paid"',
            'id="narration-paid-count"',
            'id="narration-paid-noun"',
            'id="narration-paid-voice"',
            'id="narration-confirm"',
            'id="narration-submit"',
            'id="narration-stop"',
            'id="narration-retry"',
            'id="narration-status"',
            'id="narration-progress"',
            'id="narration-log"',
            'id="narration-review"',
            'id="narration-audio"',
            'id="narration-takes"',
            'id="narration-takes-refresh"',
            'id="narration-translate-model"',
            'id="narration-translate-language"',
            'id="narration-translate"',
            'id="narration-translate-refresh"',
            'id="narration-translate-status"',
            'id="narration-translation"',
            'id="narration-translation-state"',
            'id="narration-translation-output"',
            'id="narration-translation-text"',
        ):
            self.assertIn(needle, self.html)
        self.assertIn('I approve', self.html)
        self.assertIn('paid AI33 line <span id="narration-paid-noun">requests</span> with', self.html)
        self.assertIn('Stop finishes the current line', self.html)
        self.assertIn('view-only, stays in this browser session', self.html)
        self.assertIn('never saved or sent to narration', self.html)
        self.assertIn('Skip the local Whisper transcript and word timing', self.html)
        self.assertIn('--no-asr', self.html)
        self.assertIn('id="narration-confirm" type="checkbox"', self.html)
        self.assertIn('<audio class="cp-narration-audio" id="narration-audio" controls preload="metadata"', self.html)
        self.assertIn('id="narration-audio" controls preload="metadata" aria-describedby="narration-audio-label" hidden', self.html)
        self.assertIn('placeholder="Paste or write the English narration script.', self.html)
        self.assertIn('Sinhala only.', self.html)
        self.assertIn('view-only, stays in this browser session', self.html)
        self.assertNotIn('<video', self.html)

    def test_sinhala_translation_is_a_side_by_side_view_only_control(self):
        self.assertIn('class="cp-narration-source-pair"', self.html)
        self.assertIn('class="cp-narration-translation" id="narration-translation"', self.html)
        select = re.search(
            r'<select id="narration-translate-language".*?</select>', self.html, re.S
        ).group(0)
        self.assertEqual(re.findall(r'<option value="([^"]+)"', select), ['si'])
        self.assertIn('>Sinhala</option>', select)
        self.assertIn('id="narration-translate-model"', self.html)
        self.assertIn('id="narration-translate" type="button" disabled>Translate</button>', self.html)
        self.assertIn('id="narration-translate-refresh"', self.html)
        self.assertIn('never saved or sent to narration', self.html)
        self.assertIn('role="region" aria-label="Sinhala translation"', self.html)
        self.assertIn('id="narration-translation-text" lang="si"', self.html)
        self.assertIn('Loading saved source', self.html)
        self.assertNotIn('No source saved.', self.html)

    def test_translation_line_blocks_are_inspectable(self):
        self.assertIn('class="cp-narration-translation-lines"', self.html)
        self.assertIn('id="narration-translation-lines"', self.html)
        self.assertIn('aria-label="Sinhala translation lines"', self.html)
        self.assertLess(
            self.html.index('id="narration-translation-lines"'),
            self.html.index('id="narration-translation-text"'),
        )
        with open(os.path.join(HERE, 'assets', 'compose.css'), encoding='utf-8') as handle:
            css = handle.read()
        self.assertIn('.cp-take-grid {', css)
        self.assertIn('grid-template-columns: repeat(2, minmax(0, 1fr));', css)
        self.assertIn('.cp-take-heard {', css)
        self.assertIn('grid-column: 1 / -1;', css)
        self.assertIn('.cp-take-sinhala', css)
        self.assertIn('.cp-narration-translation-line', css)
        self.assertIn('counter(cp-line, decimal-leading-zero)', css)

    def test_translation_controls_live_in_a_compact_utility_panel(self):
        start = self.html.index('<details class="cp-narration-utility"')
        end = self.html.index('</details>', start)
        utility = self.html[start:end]
        for needle in (
            'id="narration-project"',
            'id="narration-refresh"',
            'id="narration-voice"',
            'id="narration-translate-model"',
            'id="narration-translate-language"',
            'id="narration-translate"',
            'id="narration-translate-refresh"',
            'id="narration-translate-status"',
        ):
            self.assertIn(needle, utility)
        self.assertIn('Project and translation', utility)
        self.assertLess(self.html.index('id="narration-audio-bar"'), self.html.index('class="cp-narration-source-pair"'))
        self.assertLess(self.html.index('class="cp-narration-source-pair"'), self.html.index('id="narration-review"'))
        self.assertLess(self.html.index('id="narration-review"'), self.html.index('class="cp-narration-record"'))

    def test_workspace_modes_are_one_horizontal_row_of_details(self):
        self.assertNotIn('role="tablist"', self.html)
        self.assertNotIn('role="tabpanel"', self.html)
        self.assertNotIn('role="tab"', self.html)
        for old_id in ('workspace-tablist', 'tab-brief', 'tab-narration', 'tab-studio'):
            self.assertNotIn('id="%s"' % old_id, self.html)

        start = self.html.index('<div class="cp-workspaces"')
        row = self.html[start:self.html.index('<noscript>', start)]
        self.assertLess(self.html.index('</form>'), start)
        self.assertEqual(row.count('<details class="cp-workspace-card"'), 2)
        self.assertIn('id="narration-panel"', row)
        self.assertIn('id="studio-panel"', row)
        self.assertIn('>Local narration</span>', row)
        self.assertIn('>Document Studio</span>', row)
        self.assertIn('id="narration-service"', row)
        self.assertIn('id="studio-service"', row)
        self.assertLess(row.index('id="narration-panel"'), row.index('id="studio-panel"'))
        self.assertIn('<details class="cp-workspace-card" id="narration-panel">', row)
        self.assertIn('<details class="cp-workspace-card" id="studio-panel">', row)
        studio_start = row.index('<details class="cp-workspace-card" id="studio-panel">')
        self.assertIn('id="narration-lines"', row[:studio_start])
        self.assertIn('id="studio-export"', row[studio_start:])

        with open(os.path.join(HERE, 'assets', 'compose.css'), encoding='utf-8') as handle:
            css = handle.read()
        workspaces = css_block(css, '.cp-workspaces {')
        self.assertIn('display: grid;', workspaces)
        self.assertIn('grid-template-columns: repeat(2, minmax(0, 1fr));', workspaces)
        self.assertIn('width: min(100%, var(--cp-chat));', workspaces)
        self.assertIn('position: fixed;', css_block(css, '.cp-workspace-card[open] {'))
        mobile = css_block(css, '@media (max-width: 639px) {')
        self.assertIn('.cp-workspaces { grid-template-columns: minmax(0, 1fr); gap: 8px; }', mobile)

        with open(os.path.join(HERE, 'assets', 'compose.js'), encoding='utf-8') as handle:
            script = handle.read()
        self.assertNotIn('workspace-tablist', script)
        self.assertNotIn('lemo-opuscar.composer.workspace.v1', script)
        self.assertNotIn('activateWorkspace', script)
        self.assertIn("querySelectorAll('.cp-workspace-card')", script)
        self.assertIn("card.addEventListener('toggle'", script)

    def test_document_studio_keeps_its_workspace_dom_inside_its_details(self):
        start = self.html.index('id="studio-panel"')
        panel = self.html[start:self.html.index('</main>', start)]
        for needle in (
            'id="studio-panel"',
            'id="studio-project"',
            'id="studio-refresh-projects"',
            'id="studio-channel"',
            'id="studio-profile-status"',
            'id="studio-pin-profile"',
            'id="studio-load-profile"',
            'id="studio-brief"',
            'id="studio-runtime"',
            'id="studio-channel-research"',
            'id="studio-pin-research"',
            'id="studio-research-status"',
            'id="studio-competitors"',
            'id="studio-thumbnails"',
            'id="studio-thumbnail-authorized"',
            'id="studio-image-authorized"',
            'id="studio-image-reference"',
            'id="studio-image-reference-options"',
            'id="studio-generate-channel"',
            'id="studio-generate-script"',
            'id="studio-generate-metadata"',
            'id="studio-handoff"',
            'id="studio-copy"',
            'id="studio-save"',
            'id="studio-result"',
            'id="studio-result-status"',
            'id="studio-records"',
            'id="studio-refresh-records"',
            'id="studio-evidence"',
            'id="studio-save-evidence"',
            'id="studio-evidence-status"',
            'id="studio-import"',
            'id="studio-import-preview"',
            'id="studio-parse"',
            'id="studio-approve"',
            'id="studio-export"',
            'id="studio-status"',
        ):
            self.assertIn(needle, panel)
        self.assertIn('Document Studio', panel)
        self.assertIn('Copy handoff', panel)
        self.assertIn('Save result version', panel)
        self.assertIn('Returned agent output', panel)
        self.assertIn('Evidence appendix', panel)
        self.assertIn('Refresh records', panel)
        self.assertIn('Parse script', panel)
        self.assertIn('Pin channel profile', panel)
        self.assertIn('Load pinned profile', panel)
        self.assertIn('I approve this script as the spoken narration', panel)
        self.assertIn('Export approved script to narration source', panel)
        self.assertRegex(self.html, r'href="\.\./assets/studio\.css\?v=[0-9a-f]{12,}"')
        self.assertIn('../assets/studio.js', self.html)
        self.assertTrue(os.path.isfile(os.path.join(HERE, 'assets', 'studio.css')))
        self.assertTrue(os.path.isfile(os.path.join(HERE, 'assets', 'studio.js')))

    def test_studio_fields_publish_the_backend_maxlength_limits(self):
        for element_id, limit in (
            ('studio-channel', 8000),
            ('studio-brief', 8000),
            ('studio-runtime', 200),
            ('studio-result', 200000),
            ('studio-evidence', 200000),
        ):
            tag = re.search(r'<(?:textarea|input)\b[^>]*\bid="%s"[^>]*>' % element_id, self.html)
            self.assertIsNotNone(tag, element_id)
            self.assertIn('maxlength="%d"' % limit, tag.group(0), element_id)
        narration = re.search(r'<textarea id="narration-source"[^>]*>', self.html).group(0)
        self.assertIn('maxlength="200000"', narration)

    def test_studio_status_helpers_and_badge_publish_data_state(self):
        with open(os.path.join(HERE, 'assets', 'studio.js'), encoding='utf-8') as handle:
            script = handle.read()
        self.assertRegex(script, r"const setBadge = \(text, kind = 'idle'\) =>")
        for node in ('status', 'importStatus', 'recordsStatus', 'resultStatus',
                     'evidenceStatus', 'researchStatus', 'profileStatus', 'badge'):
            self.assertIn('%s.dataset.state = kind;' % node, script)
        with open(os.path.join(HERE, 'assets', 'studio.css'), encoding='utf-8') as handle:
            css = handle.read()
        for selector in (
            '.cp-studio .cp-help[data-state="ok"]',
            '.cp-studio .cp-help[data-state="error"]',
            '.cp-studio .cp-help[data-state="working"]',
            '.cp-studio-badge[data-state="ok"]',
            '.cp-studio-badge[data-state="error"]',
            '.cp-studio-badge[data-state="working"]',
            '#studio-panel .cp-mini:disabled',
            '#studio-panel .cp-save:disabled',
        ):
            self.assertIn(selector, css)
        self.assertEqual(css.count('#studio-result,\n  #studio-evidence { font-size: 1rem; }'), 2)

    def test_comparison_is_the_primary_surface_and_controls_are_secondary(self):
        compare = self.html[self.html.index('class="cp-narration-compare"'):self.html.index('class="cp-narration-record"')]
        self.assertIn('id="narration-source"', compare)
        self.assertIn('id="narration-translation-lines"', compare)
        self.assertIn('id="narration-audio-bar"', compare)
        self.assertIn('id="narration-review"', compare)
        self.assertLess(compare.index('id="narration-audio-bar"'), compare.index('class="cp-narration-source-pair"'))
        with open(os.path.join(HERE, 'assets', 'compose.css'), encoding='utf-8') as handle:
            css = handle.read()
        self.assertIn('.cp-narration-compare {', css)
        self.assertIn('grid-template-columns: repeat(2, minmax(0, 1fr));', css)
        self.assertIn('.cp-narration-source-pair {', css)
        self.assertIn('grid-template-columns: minmax(0, 1fr);', css)
        self.assertIn('width: min(100% - 32px, 1440px);', css)
        self.assertIn('.cp-narration-utility {', css)
        self.assertIn('.cp-narration-record {', css)
        self.assertIn('.cp-workspaces {', css)

    def test_no_paid_provider_hosts_or_generation_endpoints(self):
        for needle in ('api.a6api', 'media.a6api', 'api.ai33', 'images/generations', 'text-to-speech'):
            self.assertNotIn(needle, self.html.lower())

    def test_copy_button_exposes_the_stale_status(self):
        self.assertIn('aria-describedby="copy-status copy-block"', self.html)
        self.assertIn('id="copy-block" role="status" aria-live="polite"', self.html)
        self.assertIn('id="copy-status" role="status" aria-live="polite"', self.html)

    def test_settings_panel_stays_visible_on_short_and_mobile_viewports(self):
        with open(os.path.join(HERE, 'assets', 'compose.css'), encoding='utf-8') as handle:
            css = handle.read()
        marker = '@media (max-width: 639px), (max-height: 720px) {'
        self.assertIn(marker, css)
        start = css.index(marker)
        opening = css.index('{', start)
        depth = 0
        for index in range(opening, len(css)):
            if css[index] == '{':
                depth += 1
            elif css[index] == '}':
                depth -= 1
                if depth == 0:
                    block = css[opening:index + 1]
                    break
        self.assertIn('position: fixed;', block)
        self.assertIn('top: max(8px, env(safe-area-inset-top));', block)
        self.assertIn('bottom: auto;', block)
        self.assertIn('max-height: calc(100dvh - 16px - env(safe-area-inset-top) - env(safe-area-inset-bottom));', block)
        self.assertIn('position: sticky;', block)
        self.assertIn('z-index: 50;', block)
        self.assertIn('.cp-panel-head {', block)
        self.assertIn('background: var(--cp-bg);', block)

    def test_stylesheets_are_fingerprinted_from_their_bytes(self):
        for name in ('compose.css', 'studio.css'):
            href = self.stylesheet_href(name)
            path, separator, query = href.partition('?')
            self.assertEqual(path, '../assets/' + name)
            self.assertEqual(separator, '?')
            match = re.fullmatch(r'v=([0-9a-f]+)', query)
            self.assertIsNotNone(match, href)
            fingerprint = match.group(1)
            self.assertGreaterEqual(len(fingerprint), 12)
            with open(os.path.join(HERE, 'assets', name), 'rb') as handle:
                digest = hashlib.sha256(handle.read()).hexdigest()
            self.assertTrue(digest.startswith(fingerprint))
            self.assertTrue(os.path.isfile(os.path.join(HERE, 'assets', name)))

    def test_stylesheet_fingerprints_are_deterministic_and_change_only_with_css_bytes(self):
        def stylesheets(page):
            return {name: self.stylesheet_href(name, page) for name in ('compose.css', 'studio.css')}

        with tempfile.TemporaryDirectory() as temp:
            assets = os.path.join(temp, 'assets')
            os.makedirs(assets)
            for name in ('compose.css', 'studio.css'):
                with open(os.path.join(assets, name), 'wb') as handle:
                    handle.write(('/* %s */\n' % name).encode('ascii'))
            with mock.patch.object(compose, 'ASSETS', assets):
                first = stylesheets(compose.render(self.styles))
                second = stylesheets(compose.render(self.styles))
                self.assertEqual(first, second)
                with open(os.path.join(assets, 'compose.css'), 'ab') as handle:
                    handle.write(b'/* changed */\n')
                changed = stylesheets(compose.render(self.styles))
        self.assertEqual(changed['studio.css'], first['studio.css'])
        self.assertNotEqual(changed['compose.css'], first['compose.css'])

    def test_javascript_entries_stay_unversioned_for_module_identity(self):
        sources = re.findall(r'<script type="module" src="([^"]+)"></script>', self.html)
        self.assertEqual(sources, ['../assets/compose.js', '../assets/studio.js'])
        with open(os.path.join(HERE, 'assets', 'studio.js'), encoding='utf-8') as handle:
            self.assertIn("from './compose.js'", handle.read())

    def test_build_writes_only_the_composer(self):
        with tempfile.TemporaryDirectory() as out:
            path, size = compose.build_compose(out, self.styles)
            self.assertTrue(os.path.isfile(path))
            self.assertGreater(size, 0)
            self.assertEqual(path, os.path.join(out, 'compose', 'index.html'))
            with open(path, encoding='utf-8') as handle:
                self.assertEqual(handle.read(), self.html)


if __name__ == '__main__':
    unittest.main()
