import html
import os

from site_config import REPO_URL

E = html.escape

EVIDENCE_SLUGS = {'archive-lighttable', 'briefing-board', 'microscope', 'satellite-briefing', 'vintage-collage'}

IMAGE_MODELS = (
    ('gpt-image-2.5', 'GPT Image 2.5'),
    ('gpt-image-2.5-flare', 'GPT Image 2.5 Flare'),
    ('gpt-image-2.5-sunburst', 'GPT Image 2.5 Sunburst'),
    ('gpt-image-2.6-flare', 'GPT Image 2.6 Flare'),
    ('gpt-image-2.6-sunburst', 'GPT Image 2.6 Sunburst'),
)
DEFAULT_IMAGE_MODEL = 'gpt-image-2.6-flare'




def groups(styles):
    out = []
    seen = {}
    for style in styles:
        category = style.get('cat_en') or 'Other'
        if category not in seen:
            seen[category] = []
            out.append((category, seen[category]))
        seen[category].append(style)
    return out


def style_options(styles):
    rows = ['<option value="">No style — the agent suggests verified options</option>']
    for category, items in groups(styles):
        rows.append(f'<optgroup label="{E(category)}">')
        for style in items:
            needs = '1' if 'image-generation' in (style.get('needs') or []) else '0'
            evidence = '1' if category == 'Edit & Documentary' or style['slug'] in EVIDENCE_SLUGS else '0'
            mark = ' ✦' if needs == '1' else ''
            rows.append(
                f'<option value="{E(style["slug"])}" data-name="{E(style["en"])}" '
                f'data-cat="{E(category)}" data-needs="{needs}" data-evidence="{evidence}">'
                f'{E(style["en"])}{mark} — {E(style["slug"])}</option>'
            )
        rows.append('</optgroup>')
    return ''.join(rows)


def image_model_options():
    rows = []
    for model_id, name in IMAGE_MODELS:
        selected = ' selected' if model_id == DEFAULT_IMAGE_MODEL else ''
        label = f'{name} (default)' if model_id == DEFAULT_IMAGE_MODEL else name
        rows.append(f'<option value="{E(model_id)}"{selected}>{E(label)}</option>')
    return ''.join(rows)


def render(styles):
    count = len(styles)
    title = 'Composer · Lemo-Opuscar'
    desc = 'Describe a film in your own words and compose a ready-to-copy production prompt for the Lemo-Opuscar video skill. The prompt is text only; optional local narration runs through the local launcher after an explicit paid confirmation.'
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{E(title)}</title>
<meta name="description" content="{E(desc)}">
<meta name="theme-color" content="#ffffff">
<meta name="color-scheme" content="light">
<meta name="robots" content="noindex">
<link rel="preload" href="../fonts/source-serif-4.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="../fonts/source-sans-3.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="../assets/compose.css">
<link rel="stylesheet" href="../assets/studio.css">
<link rel="icon" href="../assets/favicon.svg" type="image/svg+xml">
</head>
<body>
<a class="cp-skip" href="#main">Skip to the composer</a>
<header class="cp-top">
  <div class="cp-top-inner">
    <a class="cp-brand" href="../">
      <span class="cp-brand-name">OPUSCAR</span>
      <span class="cp-brand-sub">Composer</span>
    </a>
    <div class="cp-tabbar">
      <div class="cp-tablist" id="workspace-tablist" role="tablist" aria-label="Composer workspace">
        <button class="cp-tab" id="tab-brief-tab" type="button" role="tab" aria-selected="true" aria-controls="tab-brief" tabindex="0">New brief</button>
        <button class="cp-tab" id="tab-narration-tab" type="button" role="tab" aria-selected="false" aria-controls="tab-narration" tabindex="-1">Local narration</button>
        <button class="cp-tab" id="tab-studio-tab" type="button" role="tab" aria-selected="false" aria-controls="tab-studio" tabindex="-1">Document Studio</button>
      </div>
    </div>
    <div class="cp-top-actions">
      <button class="cp-new" id="new-brief" type="button" aria-describedby="new-brief-help">Clear brief</button>
      <a class="cp-top-link" href="../">The Workbench</a>
    </div>
  </div>
</header>
<p class="cp-sr-only" id="new-brief-help">Clears this topic, instructions, prompt, and attachments. Keeps your saved settings.</p>
<main id="main" class="cp-main">
  <h1 class="cp-sr-only">Lemo-Opuscar Composer</h1>
  <div class="cp-workspace">
  <section class="cp-tabpanel cp-tabpanel-brief" id="tab-brief" role="tabpanel" aria-labelledby="tab-brief-tab" tabindex="0">
  <div class="cp-stage" id="stage">
    <section class="cp-empty" id="empty-state" aria-labelledby="cp-h">
      <h2 class="cp-empty-title" id="cp-h">What film should we make?</h2>
      <p class="cp-empty-sub">Describe it in your own words. Your brief becomes one production prompt, with the catalog style, defaults, and approval gates intact.</p>
      <div class="cp-ideas" aria-label="Example briefs">
        <button class="cp-idea" type="button" data-idea="A two-minute film about how tides work.">How tides work</button>
        <button class="cp-idea" type="button" data-idea="The history of the pencil, told through its patents.">A history of the pencil</button>
        <button class="cp-idea" type="button" data-idea="My family’s coffee farm in the 1980s.">A family coffee farm</button>
      </div>
    </section>
    <section class="cp-transcript" id="transcript" aria-label="Your brief and prompt" hidden>
      <article class="cp-user">
        <h2 class="cp-sr-only">Your brief</h2>
        <p class="cp-user-text" id="user-brief"></p>
        <div class="cp-user-extra" id="user-extra" hidden>
          <p class="cp-user-extra-label">Instructions</p>
          <p class="cp-user-text" id="user-instructions"></p>
        </div>
      </article>
      <article class="cp-assistant" id="assistant-turn" aria-labelledby="assistant-h">
        <header class="cp-assistant-head">
          <span class="cp-avatar" aria-hidden="true">O</span>
          <div class="cp-assistant-title">
            <h2 id="assistant-h">Prompt</h2>
            <p>Ready to copy.</p>
          </div>
          <button class="cp-copy" id="copy-prompt" type="button" aria-describedby="copy-status copy-block">
            <svg viewBox="0 0 16 16" aria-hidden="true"><rect x="5" y="5" width="8" height="8" rx="1.2"/><path d="M3 10V3h7"/></svg>
            <span>Copy prompt</span>
          </button>
        </header>
        <p class="cp-block" id="copy-block" role="status" aria-live="polite" hidden></p>
        <pre class="cp-pre" id="prompt-preview" tabindex="0" aria-label="Composed prompt"></pre>
        <p class="cp-status" id="copy-status" role="status" aria-live="polite"></p>
      </article>
    </section>
  </div>
  <div class="cp-compose-zone">
    <form class="cp-form" id="compose-form" aria-label="Film brief" novalidate onsubmit="return false">
      <div class="cp-attach-tray" id="attach-tray" hidden>
        <div class="cp-attach-head">
          <h2 class="cp-attach-title">Attachments</h2>
          <p class="cp-attach-summary" id="attachment-summary" role="status" aria-live="polite"></p>
        </div>
        <ul class="cp-attach-list" id="attachment-list" aria-label="Attached files"></ul>
      </div>
      <div class="cp-composer">
        <label class="cp-sr-only" for="topic">Film brief</label>
        <textarea id="topic" name="topic" rows="1" placeholder="Describe the film you want to make. Add any details in your own words." autocomplete="off" aria-describedby="compose-hint"></textarea>
        <div class="cp-compose-foot">
          <div class="cp-tools">
            <details class="cp-settings" id="settings">
              <summary class="cp-settings-summary" id="settings-summary">
                <svg class="cp-icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M2 5h7M12 5h2M2 11h2M7 11h7"/><circle cx="10.2" cy="5" r="1.8"/><circle cx="5" cy="11" r="1.8"/></svg>
                <span>Settings</span>
                <span class="cp-settings-count" id="settings-count" hidden></span>
              </summary>
              <div class="cp-settings-body">
                <div class="cp-panel-head">
                  <h2 class="cp-panel-title">Brief settings</h2>
                  <button class="cp-save" id="save-settings" type="button" aria-describedby="settings-status">Save</button>
                </div>
                <p class="cp-save-status" id="settings-status" role="status" aria-live="polite">No saved settings yet.</p>
                <p class="cp-panel-sub">Optional. Saved preferences return on reload and on a new brief; your topic and instructions are not saved.</p>
                <div class="cp-fields">
                  <div class="cp-field cp-wide">
                    <label class="cp-label" for="style">Style</label>
                    <select id="style" name="style" aria-describedby="style-help style-match style-warning">{style_options(styles)}</select>
                    <p class="cp-help" id="style-help">{count} verified styles. The prompt carries the exact name and slug. <a class="cp-link" href="{E(REPO_URL)}/blob/main/styles/README.md" rel="noopener">Full style index</a></p>
                    <p class="cp-match" id="style-match" role="status">No style chosen. The prompt asks the agent to offer two or three verified options.</p>
                    <p class="cp-warn" id="style-warning" role="status" aria-live="polite" hidden></p>
                    <a class="cp-link" id="style-link" hidden>Open the style page</a>
                  </div>
                  <div class="cp-field">
                    <label class="cp-label" for="runtime">Video length</label>
                    <input id="runtime" name="runtime" type="text" placeholder="Auto — based on the story" aria-describedby="runtime-help">
                    <p class="cp-help" id="runtime-help">Optional target, like 2 minutes. Auto lets the story set the length; the estimate is shown before any paid generation.</p>
                  </div>
                  <div class="cp-field">
                    <label class="cp-label" for="language">Language</label>
                    <input id="language" name="language" type="text" list="languages" placeholder="From the request or topic" autocomplete="off">
                    <datalist id="languages">
                      <option value="English"></option>
                      <option value="Chinese (Mandarin)"></option>
                      <option value="Chinese (Cantonese)"></option>
                      <option value="Spanish"></option>
                      <option value="French"></option>
                      <option value="German"></option>
                      <option value="Portuguese"></option>
                      <option value="Japanese"></option>
                      <option value="Korean"></option>
                      <option value="Arabic"></option>
                      <option value="Hindi"></option>
                    </datalist>
                  </div>
                  <div class="cp-field cp-wide">
                    <label class="cp-label" for="voice">Voice</label>
                    <div class="cp-voice-row">
                      <select id="voice" name="voice" aria-describedby="voice-help voice-status voice-warning">
                        <option value="">Automatic — language default</option>
                      </select>
                      <button class="cp-retry" id="voice-retry" type="button" aria-label="Retry the live voice list" hidden>Retry</button>
                    </div>
                    <p class="cp-help" id="voice-help">All AI33 clone voices load from the local launcher. The prompt carries the exact name and id, and asks the agent to verify them before any paid voice call.</p>
                    <p class="cp-help" id="voice-status" role="status" aria-live="polite">Live voice list not loaded yet.</p>
                    <p class="cp-warn" id="voice-warning" role="status" aria-live="polite" hidden></p>
                    <label class="cp-check" for="narration"><input id="narration" name="narration" type="checkbox" value="off"> No narration</label>
                  </div>
                  <div class="cp-field">
                    <label class="cp-label" for="picture">Aspect</label>
                    <select id="picture" name="picture">
                      <option value="">Default (16:9)</option>
                      <option value="16:9">16:9 landscape</option>
                      <option value="9:16">9:16 vertical</option>
                      <option value="both">16:9 + 9:16</option>
                    </select>
                  </div>
                  <div class="cp-field">
                    <label class="cp-label" for="subtitles">Subtitles</label>
                    <select id="subtitles" name="subtitles" aria-describedby="subtitles-help">
                      <option value="">Captions + .srt (default)</option>
                      <option value="on">Captions + .srt</option>
                      <option value="off">No burned-in captions</option>
                    </select>
                    <p class="cp-help" id="subtitles-help">Off still writes the .srt sidecar whenever the film has narration.</p>
                  </div>
                  <div class="cp-field">
                    <label class="cp-label" for="images">Images</label>
                    <select id="images" name="images" aria-describedby="images-help image-warning">
                      <option value="">Style decides</option>
                      <option value="supplied">Use my images</option>
                      <option value="generated">Generated stills only if needed</option>
                      <option value="none">No generated stills</option>
                    </select>
                    <p class="cp-help" id="images-help">A preference, not a generation request. Stills are generated only when the style needs them or you ask.</p>
                    <p class="cp-warn" id="image-warning" role="status" aria-live="polite" hidden>This image choice conflicts with the chosen style.</p>
                  </div>
                  <div class="cp-field">
                    <label class="cp-label" for="image-model">Image model</label>
                    <select id="image-model" name="imageModel" aria-describedby="image-model-help">{image_model_options()}</select>
                    <p class="cp-help" id="image-model-help">Used only if stills are actually generated. Five verified A6 models; choosing one never starts generation.</p>
                  </div>
                  <div class="cp-field">
                    <label class="cp-label" for="music">Music</label>
                    <select id="music" name="music">
                      <option value="">Style score (default)</option>
                      <option value="supplied">I supply the music</option>
                      <option value="none">No music</option>
                    </select>
                  </div>
                  <div class="cp-field cp-wide">
                    <label class="cp-label" for="storyboard">Storyboard</label>
                    <select id="storyboard" name="storyboard" aria-describedby="storyboard-help">
                      <option value="" selected>Default — 6–9 key shots with approval</option>
                      <option value="no">No storyboard</option>
                    </select>
                    <p class="cp-help" id="storyboard-help">Default renders 6–9 key shots and stops for your approval before images and narration. No storyboard omits that deliverable and its approval gate; the paid-generation and visual-look approvals still apply.</p>
                  </div>
                  <div class="cp-field cp-wide">
                    <label class="cp-label" for="instructions">Extra instructions</label>
                    <textarea id="instructions" name="instructions" rows="2" placeholder="Tone, audience, facts, must-haves"></textarea>
                    <p class="cp-help">Leave blank to use the request and topic alone.</p>
                  </div>
                </div>
              </div>
            </details>
            <button class="cp-attach" id="attach-button" type="button" aria-label="Attach files" aria-describedby="attachment-summary voice-status">
              <svg class="cp-icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M10.6 4.3 6.2 8.7a2.2 2.2 0 0 0 3.1 3.1l4.8-4.8a3.6 3.6 0 0 0-5.1-5.1L4 6.8a5 5 0 0 0 7.1 7.1l3.2-3.2"/></svg>
              <span>Attach</span>
            </button>
            <input class="cp-file" id="attachments-input" type="file" multiple hidden>
          </div>
          <p class="cp-hint" id="compose-hint" role="status" aria-live="polite"></p>
          <div class="cp-send-wrap">
            <button class="cp-send" id="compose-submit" type="submit" aria-label="Send brief and compose prompt" title="Send brief (Enter)">
              <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 16V4M5 9l5-5 5 5"/></svg>
            </button>
          </div>
        </div>
      </div>
    </form>
    <details class="cp-scope-details">
      <summary>About provider use and data</summary>
      <p>Built locally, prompt text only: AI33 narration and A6 Sinhala translation run only through the local launcher, which holds the tokens; this page never receives them. AI33 is paid after you confirm the line count and voice; A6 translation may be paid, requires a disclosure confirmation on each request, is view-only and session-only; Document Studio writes only local versioned text files and never calls a provider.</p>
    </details>
  </div>
  </section>
  <section class="cp-tabpanel cp-tabpanel-narration" id="tab-narration" role="tabpanel" aria-labelledby="tab-narration-tab" tabindex="0" hidden>
    <div class="cp-narration" id="narration-panel">
      <div class="cp-narration-head">
        <div class="cp-narration-head-main">
          <h2 class="cp-narration-title">Narration workspace</h2>
          <p class="cp-narration-service" id="narration-service" role="status" aria-live="polite">Checking the local launcher…</p>
        </div>
        <p class="cp-narration-toolbar-count" id="narration-toolbar-count">Loading lines…</p>
      </div>
      <details class="cp-narration-utility" id="narration-utility">
        <summary class="cp-narration-utility-summary">
          <span class="cp-narration-utility-label">Project and translation</span>
          <span class="cp-narration-utility-meta" id="narration-utility-meta">Loading projects…</span>
          <span class="cp-narration-utility-state" id="narration-utility-state">Checking A6…</span>
        </summary>
        <div class="cp-narration-utility-body">
          <div class="cp-narration-toolbar cp-narration-toolbar-project" role="group" aria-label="Video project and voice">
            <div class="cp-field">
              <label class="cp-label" for="narration-project">Video project</label>
              <select id="narration-project" aria-describedby="narration-project-help">
                <option value="">Loading projects…</option>
              </select>
            </div>
            <button class="cp-mini cp-narration-toolbar-action" id="narration-refresh" type="button" aria-describedby="narration-project-help">Refresh</button>
            <div class="cp-field">
              <label class="cp-label" for="narration-voice">Voice</label>
              <select id="narration-voice" aria-describedby="narration-voice-help">
                <option value="clone_2698781" data-name="Aaron Ralby" selected>Aaron Ralby — clone_2698781</option>
              </select>
            </div>
          </div>
          <div class="cp-narration-toolbar cp-narration-toolbar-translate" role="group" aria-label="Sinhala translation controls">
            <div class="cp-field">
              <label class="cp-label" for="narration-translate-model">Translation model</label>
              <select id="narration-translate-model" aria-describedby="narration-translate-status narration-translate-help" disabled>
                <option value="">Checking A6 models…</option>
              </select>
            </div>
            <div class="cp-field">
              <label class="cp-label" for="narration-translate-language">Language</label>
              <select id="narration-translate-language" aria-describedby="narration-translate-status narration-translate-help" disabled>
                <option value="si" selected>Sinhala</option>
              </select>
            </div>
            <div class="cp-narration-translation-actions">
              <button class="cp-save" id="narration-translate" type="button" disabled>Translate</button>
              <button class="cp-mini" id="narration-translate-refresh" type="button" disabled>Refresh models</button>
            </div>
          </div>
          <p class="cp-help cp-narration-toolbar-help">
            <span id="narration-project-help">Projects are safe folders under videos/; only the selected project's voice/ directory is written.</span>
            <span id="narration-voice-help">Default voice: Aaron Ralby (clone_2698781).</span>
          </p>
          <p class="cp-narration-translation-status" id="narration-translate-status" role="status" aria-live="polite">Checking A6 translation…</p>
          <p class="cp-help" id="narration-translate-help">Sinhala only. The translation is view-only, stays in this browser session, and is never saved or sent to narration.</p>
        </div>
      </details>
      <div class="cp-narration-compare" aria-labelledby="narration-compare-title">
        <div class="cp-narration-compare-head">
          <div>
            <h3 class="cp-narration-compare-title" id="narration-compare-title">English / Sinhala</h3>
            <p class="cp-narration-compare-sub">Source and line-aligned translation</p>
          </div>
          <p class="cp-narration-compare-status" id="narration-compare-status" role="status" aria-live="polite">Loading saved source…</p>
        </div>
        <div class="cp-narration-audio-bar" id="narration-audio-bar" hidden>
          <audio class="cp-narration-audio" id="narration-audio" controls preload="metadata" aria-describedby="narration-audio-label" hidden></audio>
          <p class="cp-narration-audio-label" id="narration-audio-label" role="status" aria-live="polite">Choose a line to play.</p>
        </div>
        <div class="cp-narration-source-pair">
          <div class="cp-narration-source">
            <div class="cp-narration-lines-head">
              <h4 class="cp-narration-subtitle">English source</h4>
              <p class="cp-narration-source-status" id="narration-source-status" role="status" aria-live="polite">Loading saved source…</p>
              <button class="cp-mini" id="narration-save" type="button">Save source</button>
            </div>
            <label class="cp-sr-only" for="narration-source">English narration source</label>
            <textarea id="narration-source" rows="8" maxlength="200000" spellcheck="true" autocomplete="off" placeholder="Paste or write the English narration script. Blank lines separate paragraphs." aria-describedby="narration-source-help narration-source-meta narration-source-status"></textarea>
            <div class="cp-narration-source-foot">
              <p class="cp-narration-source-meta" id="narration-source-meta">Checking saved source…</p>
              <p class="cp-help" id="narration-source-help">Blank lines separate paragraphs. Short sentences are merged into lines of roughly 8–30 words; overlong text is split at clauses. English only.</p>
            </div>
            <p class="cp-warn" id="narration-source-warning" role="status" aria-live="polite" hidden></p>
          </div>
          <div class="cp-narration-translation" id="narration-translation">
            <div class="cp-narration-lines-head">
              <h4 class="cp-narration-subtitle">Sinhala translation</h4>
              <p class="cp-narration-source-status" id="narration-translation-state" role="status" aria-live="polite">Not translated yet.</p>
            </div>
            <div class="cp-narration-translation-output" id="narration-translation-output" role="region" aria-label="Sinhala translation" aria-busy="false" data-empty="true">
              <p class="cp-narration-translation-empty" id="narration-translation-empty">No translation yet. Use Translate in the toolbar to preview Sinhala here. View only; session only; not saved.</p>
              <ol class="cp-narration-translation-lines" id="narration-translation-lines" aria-label="Sinhala translation lines" hidden></ol>
              <pre class="cp-narration-translation-text" id="narration-translation-text" lang="si" tabindex="0" aria-label="Translated Sinhala text" hidden></pre>
            </div>
          </div>
        </div>
        <details class="cp-narration-segments" id="narration-segments-details">
          <summary>Preview saved lines <span class="cp-help" id="narration-segments-summary">Checking lines…</span></summary>
          <ol class="cp-narration-lines" id="narration-lines" aria-label="Saved narration lines"></ol>
        </details>
      </div>
      <section class="cp-narration-review" id="narration-review" aria-labelledby="narration-review-title" hidden>
        <div class="cp-narration-review-head">
          <h3 class="cp-narration-subtitle" id="narration-review-title">Listen and compare</h3>
          <p class="cp-narration-review-summary" id="narration-review-summary" role="status" aria-live="polite">No takes yet.</p>
          <button class="cp-mini" id="narration-takes-refresh" type="button">Refresh takes</button>
        </div>
        <ol class="cp-narration-takes" id="narration-takes" aria-label="Narration takes"></ol>
      </section>
      <p class="cp-warn cp-narration-warning" id="narration-warning" role="status" aria-live="polite" hidden></p>
      <details class="cp-narration-record" id="narration-recording">
        <summary class="cp-narration-record-summary">
          <span class="cp-narration-record-label">Recording</span>
          <span class="cp-help" id="narration-count" role="status" aria-live="polite">Checking saved source…</span>
        </summary>
        <div class="cp-narration-record-body">
          <label class="cp-check" for="narration-no-asr"><input id="narration-no-asr" type="checkbox"> Skip the local Whisper transcript and word timing (--no-asr; faster)</label>
          <p class="cp-narration-paid" id="narration-paid" role="status" aria-live="polite">Choose a project and save an English source.</p>
          <label class="cp-check cp-narration-confirm" for="narration-confirm">
            <input id="narration-confirm" type="checkbox">
            <span>I approve up to <strong id="narration-paid-count">0</strong> paid AI33 line <span id="narration-paid-noun">requests</span> with <strong id="narration-paid-voice">Aaron Ralby (clone_2698781)</strong>.</span>
          </label>
          <div class="cp-narration-actions">
            <button class="cp-save" id="narration-submit" type="button" disabled>Generate narration</button>
            <button class="cp-mini" id="narration-stop" type="button" hidden>Stop after current line</button>
            <button class="cp-mini" id="narration-retry" type="button" hidden>Retry unfinished</button>
          </div>
          <p class="cp-help cp-narration-recording-help" id="narration-lines-help">Each saved line is one paid AI33 request. Requests run one at a time with a short throttle; completed takes are reused on resume. Stop finishes the current line, then stops.</p>
          <div class="cp-narration-job" id="narration-job" hidden>
            <p class="cp-status" id="narration-status" role="status" aria-live="polite"></p>
            <progress class="cp-narration-progress" id="narration-progress" max="1" value="0" aria-label="Narration job progress" hidden></progress>
            <pre class="cp-pre cp-narration-log" id="narration-log" aria-label="Narration job log" hidden></pre>
          </div>
        </div>
      </details>
    </div>
  </section>
  <section class="cp-tabpanel cp-tabpanel-studio" id="tab-studio" role="tabpanel" aria-labelledby="tab-studio-tab" tabindex="0" hidden>
    <div class="cp-studio" id="studio-panel">
      <div class="cp-studio-head">
        <h2 class="cp-studio-title">Document Studio</h2>
        <p class="cp-studio-badge" id="studio-service" role="status" aria-live="polite" data-state="idle">Local only</p>
      </div>
      <div class="cp-studio-body">
        <p class="cp-panel-sub">Plan the channel research, spoken script, and metadata as separate handoffs. Save versioned documents under the selected video project, then copy a handoff into your agent chat. This section never calls YouTube MCP, Browser Neo, TinyFish, Keyword Planner, AI33, A6, or any paid service.</p>
        <div class="cp-studio-setup">
          <div class="cp-field cp-studio-project">
            <label class="cp-label" for="studio-project">Video project</label>
            <div class="cp-studio-project-row">
              <select id="studio-project">
                <option value="">Loading projects…</option>
              </select>
              <button class="cp-mini" id="studio-refresh-projects" type="button">Refresh projects</button>
            </div>
            <p class="cp-help">Only safe project folders under videos/ are listed. Project versions are appended under studio/; the pinned channel profile lives in the workspace channel store and is reused across video projects. Approved script export writes the narration source and its derived lines. No secrets are stored.</p>
          </div>
          <div class="cp-field cp-wide">
            <label class="cp-label" for="studio-channel">Channel profile</label>
            <textarea id="studio-channel" rows="3" maxlength="8000" placeholder="Who the channel is for, its promise, recurring formats, audience, and what makes it distinct."></textarea>
            <div class="cp-studio-profile-row">
              <button class="cp-mini" id="studio-pin-profile" type="button">Pin channel profile</button>
              <button class="cp-mini" id="studio-load-profile" type="button">Load pinned profile</button>
              <p class="cp-help" id="studio-profile-status" role="status" aria-live="polite">No pinned channel profile yet; it is reused across video projects.</p>
            </div>
          </div>
          <div class="cp-field cp-wide">
            <label class="cp-label" for="studio-brief">Video brief</label>
            <textarea id="studio-brief" rows="3" maxlength="8000" placeholder="The specific video: topic, angle, audience, promise, and any must-have facts. If blank, the Composer brief is used."></textarea>
          </div>
          <div class="cp-field cp-wide">
            <label class="cp-label" for="studio-runtime">Runtime or word count target</label>
            <input id="studio-runtime" type="text" maxlength="200" placeholder="e.g. 9 minutes or 1,350 words. Blank uses the Composer's Video length.">
            <p class="cp-help">Saved with the video brief. The script handoff asks the agent to estimate runtime at 150 words per minute and flag a mismatch over 10 percent.</p>
          </div>
          <div class="cp-field cp-wide">
            <label class="cp-label" for="studio-channel-research">Saved competitor research</label>
            <div class="cp-studio-project-row">
              <select id="studio-channel-research">
                <option value="">No pinned competitor research</option>
              </select>
              <button class="cp-mini" id="studio-pin-research" type="button" disabled>Pin research</button>
            </div>
            <p class="cp-help" id="studio-research-status" role="status" aria-live="polite">No saved competitor research pinned. Generate channel research, save the returned result, then pin a version for script and metadata handoffs.</p>
          </div>
          <div class="cp-field">
            <label class="cp-label" for="studio-competitors">Competitor URLs</label>
            <textarea id="studio-competitors" rows="4" placeholder="One channel or video URL per line. Use a recent and popular mix of 2–3 videos per competitor."></textarea>
            <p class="cp-help">The handoff tells the agent to use YouTube MCP first and to disclose unavailable transcripts or timestamps.</p>
          </div>
          <div class="cp-field">
            <label class="cp-label" for="studio-thumbnails">Attached thumbnail references</label>
            <textarea id="studio-thumbnails" rows="4" placeholder="One URL or local path per line. Only sent when you confirm below."></textarea>
            <p class="cp-help">Attach thumbnail files with the Composer’s Attach control, or paste their paths or URLs here. The handoff will not include these references unless you confirm the authorization below. Image generation stays optional and paid-gated.</p>
            <label class="cp-check" for="studio-thumbnail-authorized"><input id="studio-thumbnail-authorized" type="checkbox"> I confirm I may use these competitor thumbnails as reference only, never copying the artwork.</label>
            <label class="cp-check" for="studio-image-authorized"><input id="studio-image-authorized" type="checkbox"> I authorize at most one reference image for the optional paid A6 gate (handoff only).</label>
            <label class="cp-sr-only" for="studio-image-reference">Single image reference</label>
            <input id="studio-image-reference" type="text" list="studio-image-reference-options" placeholder="Choose a confirmed thumbnail reference or paste one saved path or URL (handoff only)" disabled>
            <datalist id="studio-image-reference-options"></datalist>
            <p class="cp-help">Only this exact reference is carried when the A6 gate is authorized; no still is generated.</p>
          </div>
        </div>
        <div class="cp-studio-actions" aria-label="Generate a studio handoff">
          <button class="cp-save" id="studio-generate-channel" type="button">Generate channel handoff</button>
          <button class="cp-save" id="studio-generate-script" type="button">Generate script handoff</button>
          <button class="cp-save" id="studio-generate-metadata" type="button">Generate metadata handoff</button>
        </div>
        <section class="cp-studio-handoff-wrap" aria-labelledby="studio-handoff-title">
          <div class="cp-studio-handoff-head">
            <h3 class="cp-studio-subtitle" id="studio-handoff-title">No handoff generated yet.</h3>
            <div class="cp-studio-handoff-actions">
              <button class="cp-mini" id="studio-copy" type="button" disabled>Copy handoff</button>
              <button class="cp-mini" id="studio-save" type="button" disabled>Save result version</button>
            </div>
          </div>
          <pre class="cp-pre cp-studio-handoff" id="studio-handoff" tabindex="0" aria-label="Generated studio handoff"></pre>
          <label class="cp-label" for="studio-result">Returned agent output</label>
          <textarea class="cp-studio-result" id="studio-result" rows="7" maxlength="200000" placeholder="Paste the agent's returned result here. Save result version stores this returned output, not the handoff prompt."></textarea>
          <p class="cp-help" id="studio-result-status" role="status" aria-live="polite">Run the handoff and paste the returned output here.</p>
          <p class="cp-help" id="studio-status" role="status" aria-live="polite">Generate a handoff to copy into the agent chat, then save the returned output as a versioned document.</p>
        </section>
        <section class="cp-studio-records-wrap" aria-labelledby="studio-records-title">
          <div class="cp-studio-records-head">
            <h3 class="cp-studio-subtitle" id="studio-records-title">Saved versions</h3>
            <p class="cp-help" id="studio-records-status" role="status" aria-live="polite">Choose a project to see saved versions.</p>
            <button class="cp-mini" id="studio-refresh-records" type="button">Refresh records</button>
          </div>
          <ol class="cp-studio-records" id="studio-records" aria-label="Saved studio document versions"></ol>
        </section>
        <section class="cp-studio-evidence" aria-labelledby="studio-evidence-title">
          <h3 class="cp-studio-subtitle" id="studio-evidence-title">Evidence appendix</h3>
          <p class="cp-help">Paste the Evidence appendix here, separately from the spoken script. This record keeps claim citations, provenance, source URLs, access dates, tool availability, and gaps; it is never imported or exported as narration.</p>
          <label class="cp-sr-only" for="studio-evidence">Evidence appendix</label>
          <textarea class="cp-studio-evidence-text" id="studio-evidence" rows="7" maxlength="200000" placeholder="Claim | source URL | access date | verification status | notes"></textarea>
          <div class="cp-studio-import-row">
            <button class="cp-mini" id="studio-save-evidence" type="button" disabled>Save Evidence appendix</button>
            <p class="cp-help" id="studio-evidence-status" role="status" aria-live="polite">Paste the Evidence appendix separately from the narration.</p>
          </div>
        </section>
        <section class="cp-studio-import" aria-labelledby="studio-import-title">
          <h3 class="cp-studio-subtitle" id="studio-import-title">Import and approve a script</h3>
          <p class="cp-help">Paste plain narration or a JSON array of complete sentences with only id and text. Export writes the approved sentences into the narration source consumed by Local narration and its derived sentence file; it does not start narration and makes no paid calls.</p>
          <label class="cp-sr-only" for="studio-import">Script to import</label>
          <textarea id="studio-import" rows="7" placeholder="Paste the spoken script, or a JSON array of complete id and text sentence objects."></textarea>
          <div class="cp-studio-import-row">
            <button class="cp-mini" id="studio-parse" type="button">Parse script</button>
            <p class="cp-help" id="studio-import-status" role="status" aria-live="polite">Nothing parsed yet.</p>
          </div>
          <ol class="cp-studio-import-preview" id="studio-import-preview" aria-label="Parsed complete sentences" hidden></ol>
          <label class="cp-check" for="studio-approve"><input id="studio-approve" type="checkbox" disabled> I approve this script as the spoken narration.</label>
          <div class="cp-studio-export-row">
            <button class="cp-save" id="studio-export" type="button" disabled>Export approved script to narration source</button>
            <span class="cp-help">Exports only complete id and text sentence objects into voice/source.json and its derived voice/composer-lines.json. Sources and metadata are never exported.</span>
          </div>
        </section>
      </div>
    </div>
  </section>
  </div>
  <noscript><p class="cp-noscript">This composer builds the prompt in your browser. Turn on JavaScript to use it.</p></noscript>
</main>
<dialog class="cp-dialog" id="discard-dialog" aria-labelledby="discard-title" aria-describedby="discard-desc">
  <h2 class="cp-dialog-title" id="discard-title">Discard unsaved settings?</h2>
  <p class="cp-dialog-text" id="discard-desc">A new brief keeps your last saved settings and clears the topic, instructions, prompt, and attachments.</p>
  <div class="cp-dialog-actions">
    <button class="cp-btn" id="discard-cancel" type="button" autofocus>Keep editing</button>
    <button class="cp-btn cp-btn-danger" id="discard-confirm" type="button">Start new brief</button>
  </div>
</dialog>
<script type="module" src="../assets/compose.js"></script>
<script type="module" src="../assets/studio.js"></script>
</body>
</html>
'''


def build_compose(out, styles):
    path = os.path.join(out, 'compose', 'index.html')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    page = render(styles)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(page)
    return path, len(page.encode())
