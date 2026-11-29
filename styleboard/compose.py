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
    desc = 'Describe a film in your own words and compose a ready-to-copy production prompt for the Lemo-Opuscar video skill. Text only; no paid video, image, or voice call.'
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
    <div class="cp-top-actions">
      <button class="cp-new" id="new-brief" type="button" aria-describedby="new-brief-help">New brief</button>
      <a class="cp-top-link" href="../">The Workbench</a>
    </div>
  </div>
</header>
<p class="cp-sr-only" id="new-brief-help">Clears this topic, instructions, result, and attachments. Keeps your saved settings.</p>
<main id="main" class="cp-main">
  <h1 class="cp-sr-only">Lemo-Opuscar Composer</h1>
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
    <p class="cp-scope">Built locally. Prompt text only. This page never calls a paid image or voice API; live voices and uploads need the local launcher.</p>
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
