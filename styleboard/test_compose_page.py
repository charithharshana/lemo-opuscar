import json
import os
import re
import tempfile
import unittest

import compose


HERE = os.path.dirname(os.path.abspath(__file__))


class ComposePageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(HERE, 'catalog.json'), encoding='utf-8') as handle:
            cls.styles = json.load(handle)
        cls.html = compose.render(cls.styles)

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

    def test_page_states_its_scope_in_a_compact_disclosure(self):
        start = self.html.index('<details class="cp-scope-details">')
        end = self.html.index('</details>', start)
        scope = self.html[start:end]
        self.assertIn('<summary>About provider use and data</summary>', scope)
        for needle in ('prompt text only', 'AI33 narration', 'A6 Sinhala translation',
                       'never receives them', 'line count and voice', 'may be paid',
                       'disclosure confirmation', 'view-only and session-only',
                       'Document Studio writes only local versioned text files'):
            self.assertIn(needle, scope)
        self.assertTrue(scope.startswith('<details class="cp-scope-details">'))
        self.assertNotIn('<p class="cp-scope">', self.html)
        brief_start = self.html.index('id="tab-brief"')
        brief_end = self.html.index('id="tab-narration"')
        self.assertIn('cp-scope-details', self.html[brief_start:brief_end])
        self.assertEqual(self.html.count('cp-scope-details'), 1)
        self.assertEqual(self.html.count('<h1'), 1)
        with open(os.path.join(HERE, 'assets', 'compose.css'), encoding='utf-8') as handle:
            css = handle.read()
        self.assertIn('.cp-scope-details {', css)
        self.assertIn('.cp-scope-details > summary {', css)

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
        self.assertIn('this page never receives them', self.html)
        self.assertIn('view-only and session-only', self.html)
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

    def test_workspace_uses_one_tablist_and_restores_the_selected_workspace(self):
        start = self.html.index('<div class="cp-tablist"')
        end = self.html.index('</div>', start)
        tablist = self.html[start:end]
        self.assertIn('role="tablist"', tablist)
        self.assertEqual(tablist.count('role="tab"'), 3)
        for tab_id, panel_id, label in (
            ('tab-brief-tab', 'tab-brief', 'New brief'),
            ('tab-narration-tab', 'tab-narration', 'Local narration'),
            ('tab-studio-tab', 'tab-studio', 'Document Studio'),
        ):
            self.assertIn('id="%s"' % tab_id, tablist)
            self.assertIn('aria-controls="%s"' % panel_id, tablist)
            self.assertIn('>%s</button>' % label, tablist)
        self.assertIn('id="tab-brief" role="tabpanel" aria-labelledby="tab-brief-tab" tabindex="0"', self.html)
        self.assertIn('id="tab-narration" role="tabpanel" aria-labelledby="tab-narration-tab" tabindex="0" hidden', self.html)
        self.assertIn('id="tab-studio" role="tabpanel" aria-labelledby="tab-studio-tab" tabindex="0" hidden', self.html)
        self.assertNotIn('<details class="cp-narration"', self.html)
        self.assertNotIn('<details class="cp-studio"', self.html)
        with open(os.path.join(HERE, 'assets', 'compose.js'), encoding='utf-8') as handle:
            script = handle.read()
        self.assertIn('workspace-tablist', script)
        self.assertIn("'ArrowRight'", script)
        self.assertIn("'ArrowLeft'", script)
        self.assertIn("'Home'", script)
        self.assertIn("'End'", script)
        self.assertIn('lemo-opuscar.composer.workspace.v1', script)
        self.assertIn('activateWorkspace(readWorkspaceTab()', script)

    def test_document_studio_keeps_its_workspace_dom_inside_its_tab(self):
        start = self.html.index('id="tab-studio"')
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
        self.assertIn('../assets/studio.css', self.html)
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
        self.assertIn('.cp-tablist {', css)
        self.assertIn('overflow-x: auto;', css)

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

    def test_build_writes_only_the_composer(self):
        with tempfile.TemporaryDirectory() as out:
            path, size = compose.build_compose(out, self.styles)
            self.assertTrue(os.path.isfile(path))
            self.assertGreater(size, 0)
            self.assertEqual(path, os.path.join(out, 'compose', 'index.html'))


if __name__ == '__main__':
    unittest.main()
