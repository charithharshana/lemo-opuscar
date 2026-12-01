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

NARRATION_STYLE = '''
.cp-narration { width: 100%; max-width: 768px; margin: 0 auto 18px; border: 1px solid var(--cp-rule); border-radius: 16px; background: var(--cp-surface); }
.cp-narration[open] { position: fixed; z-index: 80; top: max(12px, env(safe-area-inset-top)); left: 50%; width: min(1680px, calc(100vw - 24px)); max-width: 1680px; max-height: calc(100dvh - 24px - env(safe-area-inset-bottom)); margin: 0; transform: translateX(-50%); overflow-y: auto; overscroll-behavior: contain; box-shadow: 0 24px 80px rgba(16,16,16,.24); }
.cp-narration[open] { scrollbar-width: thin; scrollbar-color: var(--cp-rule-2) transparent; }
.cp-narration[open]::-webkit-scrollbar { width: 10px; }
.cp-narration[open]::-webkit-scrollbar-thumb { border: 3px solid var(--cp-bg); border-radius: 10px; background: var(--cp-rule-2); }
.cp-narration-summary { display: flex; align-items: center; justify-content: flex-start; gap: 10px; padding: 13px 18px; font-size: 14px; font-weight: 600; }
.cp-narration-summary::before { content: ""; flex: none; width: 0; height: 0; border-top: 4px solid transparent; border-bottom: 4px solid transparent; border-left: 5px solid currentColor; transition: transform 140ms ease; }
.cp-narration[open] .cp-narration-summary::before { transform: rotate(90deg); }
.cp-narration-summary .cp-narration-badge { margin-left: auto; }
.cp-narration[open] .cp-narration-summary { position: sticky; top: 0; z-index: 1; border-bottom: 1px solid var(--cp-rule); background: var(--cp-surface); }
.cp-narration-badge { color: var(--cp-muted); font-size: 13px; font-weight: 400; }
.cp-narration-badge[data-state="ok"] { color: var(--cp-ok); }
.cp-narration-badge[data-state="error"] { color: var(--cp-bad); }
.cp-narration-body { padding: 0 18px 18px; }
.cp-narration-body > .cp-panel-sub { max-width: 100ch; }
.cp-narration-setup { display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; align-items: start; }
.cp-narration-setup-main, .cp-narration-controls { min-width: 0; }
#narration-panel .cp-help,
#narration-panel .cp-mini,
#narration-panel .cp-save,
#narration-panel .cp-check,
#narration-panel .cp-label { font-size: 0.75rem; }
.cp-narration-toolbar { display: flex; align-items: end; flex-wrap: wrap; gap: 10px 18px; margin: 2px 0 7px; padding: 0 0 11px; border-bottom: 1px solid var(--cp-rule); }
.cp-narration-toolbar-title { display: flex; flex-direction: column; gap: 1px; min-width: 140px; }
.cp-narration-toolbar-title .cp-narration-subtitle { margin: 0; }
.cp-narration-toolbar-count { margin: 0; color: var(--cp-muted); font-size: 0.72rem; line-height: 1.35; font-variant-numeric: tabular-nums; }
.cp-narration-toolbar-group { display: flex; align-items: end; flex-wrap: wrap; gap: 8px 10px; min-width: 0; }
.cp-narration-toolbar-translate { margin-left: auto; }
.cp-narration-toolbar .cp-field { flex: 0 1 auto; gap: 3px; }
#narration-panel .cp-narration-toolbar .cp-label { color: var(--cp-muted); font-size: 0.7rem; }
.cp-narration-toolbar .cp-field select { height: 34px; font-size: 0.78rem; }
.cp-narration-toolbar-project #narration-project { max-width: 230px; }
.cp-narration-toolbar-project #narration-voice { max-width: 210px; }
.cp-narration-toolbar-translate #narration-translate-model { max-width: 190px; }
.cp-narration-toolbar-translate #narration-translate-language { width: 94px; }
.cp-narration-toolbar-help { margin: -1px 0 5px; }
.cp-narration-toolbar-help span + span::before { content: " · "; color: var(--cp-faint); }
.cp-narration-translation-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; }
.cp-narration-translation-actions .cp-save,
.cp-narration-translation-actions .cp-mini { min-height: 34px; }
.cp-narration-translation-status { min-height: 1.35em; margin: 1px 0 4px; color: var(--cp-muted); font-size: 0.75rem; }
.cp-narration-translation-status[data-state="error"] { color: var(--cp-bad); }
.cp-narration-translation-status[data-state="ready"] { color: var(--cp-ok); }
.cp-narration-translation-status[data-state="dirty"] { color: var(--cp-ink-2); font-weight: 600; }
.cp-narration-audio-bar { display: grid; gap: 3px; margin: 10px 0 0; padding: 9px 12px 7px; border: 1px solid var(--cp-rule); border-radius: 12px; background: var(--cp-fill-2); }
.cp-narration-audio { display: block; width: 100%; height: 40px; margin: 0; }
.cp-narration-audio-label { min-height: 1.35em; margin: 0; color: var(--cp-muted); font-size: 0.75rem; }
.cp-narration-source-pair { display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; align-items: start; margin-top: 12px; }
.cp-narration-source, .cp-narration-translation { min-width: 0; }
.cp-narration-lines-head { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 12px; margin: 14px 0 7px; }
.cp-narration-subtitle { margin: 0; font-size: 14px; }
.cp-narration-lines-head #narration-save { margin-left: auto; }
.cp-narration-source textarea { display: block; width: 100%; min-height: 148px; max-height: 320px; padding: 10px 12px; border: 1px solid var(--cp-rule-2); border-radius: 12px; background: var(--cp-fill-2); color: var(--cp-ink); font-size: 0.86rem; line-height: 1.55; resize: vertical; }
.cp-narration-source textarea::placeholder { color: var(--cp-faint); opacity: 1; }
.cp-narration-source textarea:focus-visible { outline: 2px solid var(--cp-ink); outline-offset: 1px; }
.cp-narration-source textarea:disabled { opacity: 0.64; }
.cp-narration-source-foot { display: flex; align-items: baseline; justify-content: space-between; flex-wrap: wrap; gap: 4px 12px; margin: 6px 0 0; }
.cp-narration-source-meta { margin: 0; color: var(--cp-muted); font-size: 0.75rem; font-variant-numeric: tabular-nums; }
.cp-narration-source-status { margin: 0; color: var(--cp-muted); font-size: 0.75rem; }
.cp-narration-source-status[data-state="saved"] { color: var(--cp-ok); }
.cp-narration-source-status[data-state="dirty"] { color: var(--cp-ink-2); font-weight: 600; }
.cp-narration-source-status[data-state="error"] { color: var(--cp-bad); }
.cp-narration-translation-output { min-height: 0; max-height: 320px; padding: 12px; overflow: auto; border: 1px solid var(--cp-rule-2); border-radius: 12px; background: var(--cp-fill-2); }
.cp-narration-translation-output[data-empty="true"] { padding: 15px; border-style: dashed; }
.cp-narration-translation-output[data-empty="false"] { min-height: 148px; }
.cp-narration-translation-output[data-stale="true"] { border-style: dashed; }
.cp-narration-translation-lines { display: grid; gap: 0; margin: 0; padding: 0; list-style: none; }
.cp-narration-translation-lines[hidden] { display: none; }
.cp-narration-translation-line { padding: 5px 0; border-bottom: 1px solid var(--cp-rule); color: var(--cp-ink); font-family: "Iskoola Pota", "Noto Sans Sinhala", var(--cp-sans); font-size: 0.92rem; line-height: 1.7; overflow-wrap: anywhere; }
.cp-narration-translation-line:first-child { padding-top: 0; }
.cp-narration-translation-line:last-child { border-bottom: 0; padding-bottom: 0; }
.cp-narration-translation-text { margin: 0; color: var(--cp-ink); font-family: "Iskoola Pota", "Noto Sans Sinhala", var(--cp-sans); font-size: 0.92rem; line-height: 1.7; white-space: pre-wrap; overflow-wrap: anywhere; }
.cp-narration-translation-empty { max-width: 34ch; margin: 0; color: var(--cp-muted); font-size: 0.78rem; line-height: 1.55; }
.cp-narration-segments { margin: 6px 0 0; }
.cp-narration-segments summary { display: inline-flex; align-items: center; gap: 7px; min-height: 30px; color: var(--cp-muted); font-size: 0.75rem; font-weight: 600; }
.cp-narration-segments summary::before { content: ""; flex: none; width: 0; height: 0; border-top: 3px solid transparent; border-bottom: 3px solid transparent; border-left: 4px solid currentColor; transition: transform 140ms ease; }
.cp-narration-segments[open] summary::before { transform: rotate(90deg); }
.cp-narration-segments summary:hover { color: var(--cp-ink); }
.cp-narration-lines { display: grid; gap: 0; max-height: 210px; margin: 4px 0 0; padding: 0; overflow-y: auto; list-style: none; overscroll-behavior: contain; }
.cp-narration-line { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 9px; align-items: start; padding: 6px 0; border: 0; border-bottom: 1px solid var(--cp-rule); border-radius: 0; background: transparent; }
.cp-narration-line:last-child { border-bottom: 0; }
.cp-narration-line-id { color: var(--cp-muted); font-size: 0.75rem; font-variant-numeric: tabular-nums; line-height: 1.55; }
.cp-narration-line-text { margin: 0; color: var(--cp-ink-2); font-size: 0.76rem; line-height: 1.5; overflow-wrap: anywhere; }
.cp-narration-paid { margin: 12px 0 5px; color: var(--cp-ink-2); font-size: 0.77rem; }
.cp-narration-confirm { margin: 5px 0 10px; }
.cp-narration-controls { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 10px 18px; align-items: start; padding: 13px 16px; border: 1px solid var(--cp-rule); border-radius: 14px; background: var(--cp-fill-2); }
.cp-narration-controls-head { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 12px; min-width: 0; }
.cp-narration-controls-head .cp-narration-subtitle { margin: 0; }
.cp-narration-controls-head #narration-count { margin: 0; }
.cp-narration-controls-body { display: flex; grid-column: 1 / -1; align-items: flex-start; flex-wrap: wrap; gap: 8px 18px; }
.cp-narration-controls-body .cp-narration-paid { margin: 0; }
.cp-narration-controls-body .cp-narration-confirm { flex: 1 1 360px; margin: 0; }
.cp-narration-controls .cp-narration-actions { grid-column: 2; grid-row: 1; align-self: center; justify-self: end; }
.cp-narration-recording-help { grid-column: 1 / -1; max-width: 100ch; margin: 0; }
.cp-narration-controls .cp-warn { grid-column: 1 / -1; }
.cp-narration-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.cp-narration-actions .cp-save { min-height: 34px; }
.cp-narration-job { grid-column: 1 / -1; margin-top: 0; }
.cp-narration-progress { width: 100%; height: 6px; overflow: hidden; border: 0; border-radius: 999px; background: var(--cp-fill); accent-color: var(--cp-ink); }
.cp-narration-progress::-webkit-progress-bar { background: var(--cp-fill); }
.cp-narration-progress::-webkit-progress-value { background: var(--cp-ink); }
.cp-narration-progress::-moz-progress-bar { background: var(--cp-ink); }
.cp-narration-log { max-height: 132px; margin-top: 8px; padding: 2px 0 2px 10px; border: 0; border-left: 2px solid var(--cp-rule-2); border-radius: 0; background: transparent; font-size: 0.75rem; line-height: 1.5; }
#narration-submit:not(:disabled) { border-color: var(--cp-ink); background: var(--cp-ink); color: var(--cp-bg); }
#narration-submit:not(:disabled):hover { border-color: #000; background: #000; color: var(--cp-bg); }
#narration-submit:disabled,
#narration-save:disabled,
#narration-stop:disabled,
#narration-retry:disabled,
#narration-takes-refresh:disabled,
#narration-refresh:disabled { opacity: 0.42; cursor: default; }
#narration-submit:disabled:hover,
#narration-save:disabled:hover,
#narration-stop:disabled:hover,
#narration-retry:disabled:hover { border-color: var(--cp-rule-2); background: var(--cp-bg); color: var(--cp-ink-2); }
.cp-narration-review { margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--cp-rule); }
.cp-narration-review[hidden] { display: none; }
.cp-narration-review-head { display: flex; align-items: baseline; flex-wrap: wrap; gap: 6px 12px; margin-bottom: 7px; }
.cp-narration-review-summary { margin: 0; color: var(--cp-muted); font-size: 0.75rem; }
.cp-narration-takes { display: grid; gap: 0; max-height: 340px; margin: 7px 0 0; padding: 0; overflow-y: auto; list-style: none; overscroll-behavior: contain; }
.cp-take { padding: 8px 10px; border: 0; border-top: 1px solid var(--cp-rule); border-radius: 0; background: transparent; }
.cp-take:first-child { border-top: 0; padding-top: 0; }
.cp-take[data-current="1"] { background: var(--cp-fill-2); }
.cp-take-head { display: flex; align-items: center; flex-wrap: wrap; gap: 6px 9px; }
.cp-take-index { color: var(--cp-muted); font-size: 0.75rem; font-variant-numeric: tabular-nums; }
.cp-take-play { min-height: 28px; padding: 0 9px; border: 1px solid var(--cp-rule-2); border-radius: 7px; background: var(--cp-bg); color: var(--cp-ink-2); font-size: 0.75rem; font-weight: 600; }
.cp-take-play:hover { border-color: var(--cp-ink-2); color: var(--cp-ink); }
.cp-take-play:disabled { opacity: 0.42; cursor: default; }
.cp-take-meta { color: var(--cp-muted); font-size: 0.75rem; font-variant-numeric: tabular-nums; }
.cp-take-badge { padding: 1px 6px; border-radius: 999px; background: var(--cp-fill); color: var(--cp-ink-2); font-size: 0.75rem; font-weight: 600; }
.cp-take-badge[data-state="ok"] { background: #e9f5ee; color: var(--cp-ok); }
.cp-take-badge[data-state="warn"] { background: #fff3e6; color: #8a4b00; }
.cp-take-badge[data-state="error"] { background: #fdecea; color: var(--cp-bad); }
.cp-take-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px 12px; margin-top: 5px; }
.cp-take-script, .cp-take-sinhala, .cp-take-heard { margin: 0; color: var(--cp-ink-2); font-size: 0.8125rem; line-height: 1.55; overflow-wrap: anywhere; }
.cp-take-script { color: var(--cp-ink); }
.cp-take-script-words, .cp-take-sinhala-text { margin: 0; }
.cp-take-sinhala { font-family: "Iskoola Pota", "Noto Sans Sinhala", var(--cp-sans); }
.cp-take-heard { grid-column: 1 / -1; padding-top: 6px; border-top: 1px solid var(--cp-rule); }
.cp-take-label { display: block; margin-bottom: 1px; color: var(--cp-muted); font-size: 0.75rem; font-weight: 600; letter-spacing: 0.02em; text-transform: uppercase; }
.cp-word { border-radius: 3px; }
.cp-word.is-active { background: var(--cp-ink); color: var(--cp-bg); }
.cp-take-translation-line { border-radius: 3px; }
.cp-take-translation-line.is-active { background: var(--cp-ink); color: var(--cp-bg); }
.cp-take-empty { color: var(--cp-muted); font-size: 0.75rem; font-style: italic; }
@media (min-width: 1000px) {
  .cp-narration-source-pair { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (min-width: 1200px) {
  .cp-narration-summary { padding-inline: 28px; }
  .cp-narration-body { padding: 0 28px 28px; }
  .cp-narration-review-head { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 16px; }
  .cp-narration-review-summary { justify-self: start; }
  #narration-takes-refresh { justify-self: end; }
  .cp-narration-audio { height: 44px; }
  .cp-narration-takes { max-height: 460px; margin-top: 12px; }
  .cp-take { padding: 10px 12px; }
  .cp-take:first-child { padding-top: 0; }
  .cp-take-grid { gap: 0; }
  .cp-take-script { padding-right: 28px; }
  .cp-take-sinhala { border-left: 1px solid var(--cp-rule); padding-left: 28px; }
  .cp-take-heard { margin-top: 8px; padding-top: 8px; }
  .cp-take-script, .cp-take-sinhala, .cp-take-heard { font-size: 0.875rem; line-height: 1.6; }
}
@media (max-width: 1180px) {
  .cp-narration-toolbar-title { margin-right: 0; }
  .cp-narration-toolbar-project { flex: 1 1 auto; }
  .cp-narration-toolbar-translate { flex: 1 1 100%; margin-left: 0; }
  .cp-narration-toolbar .cp-field { flex: 1 1 150px; }
  .cp-narration-toolbar-project #narration-project,
  .cp-narration-toolbar-project #narration-voice,
  .cp-narration-toolbar-translate #narration-translate-model { max-width: none; }
  .cp-narration-toolbar-translate #narration-translate-language { width: auto; }
}
@media (pointer: coarse) {
  #narration-panel .cp-mini,
  #narration-panel .cp-save,
  #narration-panel .cp-take-play,
  #narration-panel .cp-field select,
  #narration-panel .cp-check,
  #narration-panel .cp-narration-audio { min-height: 40px; }
  #narration-source { font-size: 1rem; }
}
@media (max-width: 639px), (max-height: 720px) and (max-width: 1024px) {
  .cp-take-grid { grid-template-columns: minmax(0, 1fr); }
  .cp-take-sinhala { padding-top: 6px; border-top: 1px solid var(--cp-rule); }
  #narration-source { min-height: 132px; font-size: 1rem; }
  .cp-narration-actions .cp-save, .cp-take-play, .cp-narration-segments summary { min-height: 40px; }
  #narration-panel .cp-field select,
  #narration-panel .cp-check,
  #narration-panel .cp-narration-audio { min-height: 40px; }
  .cp-narration-lines, .cp-narration-takes { max-height: none; overflow: visible; }
  .cp-narration-translation-output { max-height: none; }
  .cp-narration-controls { grid-template-columns: minmax(0, 1fr); }
  .cp-narration-controls .cp-narration-actions { grid-column: 1; grid-row: auto; justify-self: start; }
  .cp-narration-summary { padding-inline: 16px; }
  .cp-narration-body { padding-inline: 16px; }
}
@media (max-width: 639px) {
  .cp-narration-toolbar .cp-field { flex-basis: 100%; }
  .cp-narration-translation-actions { width: 100%; }
  .cp-narration-translation-actions .cp-save, .cp-narration-translation-actions .cp-mini { min-height: 40px; }
}
'''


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
<link rel="icon" href="../assets/favicon.svg" type="image/svg+xml">
<style>{NARRATION_STYLE}</style>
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
    <details class="cp-narration" id="narration-panel">
      <summary class="cp-narration-summary">
        <span>Local narration</span>
        <span class="cp-narration-badge" id="narration-service" role="status" aria-live="polite">Checking the local launcher…</span>
      </summary>
      <div class="cp-narration-body">
        <p class="cp-panel-sub">Edit the English narration source, save it, then record. The launcher groups sentences into natural TTS lines, sends them serially through AI33 with a short throttle, and runs local Whisper afterwards. Sinhala translation runs through the local launcher's A6 adapter and stays in this browser session. This page never receives the AI33 or A6 token.</p>
        <div class="cp-narration-setup">
          <div class="cp-narration-setup-main">
            <div class="cp-narration-toolbar" role="group" aria-label="Sentence lines and Sinhala translation">
              <div class="cp-narration-toolbar-title">
                <h3 class="cp-narration-subtitle">Sentence lines</h3>
                <p class="cp-narration-toolbar-count" id="narration-toolbar-count">Loading lines…</p>
              </div>
              <div class="cp-narration-toolbar-group cp-narration-toolbar-project">
                <div class="cp-field">
                  <label class="cp-label" for="narration-project">Video project</label>
                  <select id="narration-project" aria-describedby="narration-project-help">
                    <option value="">Loading projects…</option>
                  </select>
                </div>
                <button class="cp-mini" id="narration-refresh" type="button" aria-describedby="narration-project-help">Refresh projects</button>
                <div class="cp-field">
                  <label class="cp-label" for="narration-voice">Voice</label>
                  <select id="narration-voice" aria-describedby="narration-voice-help">
                    <option value="clone_2698781" data-name="Aaron Ralby" selected>Aaron Ralby — clone_2698781</option>
                  </select>
                </div>
              </div>
              <div class="cp-narration-toolbar-group cp-narration-toolbar-translate" role="group" aria-label="Sinhala translation controls">
                <div class="cp-field">
                  <label class="cp-label" for="narration-translate-model">Translation model</label>
                  <select id="narration-translate-model" aria-describedby="narration-translate-status narration-translate-help" disabled>
                    <option value="">Checking A6 models…</option>
                  </select>
                </div>
                <div class="cp-field cp-narration-translation-field-language">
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
            </div>
            <p class="cp-help cp-narration-toolbar-help">
              <span id="narration-project-help">Projects are safe folders under videos/; only the selected project's voice/ directory is written.</span>
              <span id="narration-voice-help">Default voice: Aaron Ralby (clone_2698781).</span>
            </p>
            <p class="cp-narration-translation-status" id="narration-translate-status" role="status" aria-live="polite">Checking A6 translation…</p>
            <p class="cp-help" id="narration-translate-help">Sinhala only. The translation is view-only, stays in this browser session, and is never saved or sent to narration.</p>
            <div class="cp-narration-audio-bar" id="narration-audio-bar" hidden>
              <audio class="cp-narration-audio" id="narration-audio" controls preload="metadata" aria-describedby="narration-audio-label" hidden></audio>
              <p class="cp-narration-audio-label" id="narration-audio-label" role="status" aria-live="polite">Choose a line to play.</p>
            </div>
            <div class="cp-narration-source-pair">
              <div class="cp-narration-source">
                <div class="cp-narration-lines-head">
                  <h3 class="cp-narration-subtitle">English source</h3>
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
                  <h3 class="cp-narration-subtitle">Sinhala translation</h3>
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
          <div class="cp-narration-controls">
            <div class="cp-narration-controls-head">
              <h3 class="cp-narration-subtitle">Recording</h3>
              <p class="cp-help" id="narration-count" role="status" aria-live="polite">Checking saved source…</p>
            </div>
            <div class="cp-narration-controls-body">
              <label class="cp-check" for="narration-no-asr"><input id="narration-no-asr" type="checkbox"> Skip the local Whisper transcript and word timing (--no-asr; faster)</label>
              <p class="cp-narration-paid" id="narration-paid" role="status" aria-live="polite">Choose a project and save an English source.</p>
              <label class="cp-check cp-narration-confirm" for="narration-confirm">
                <input id="narration-confirm" type="checkbox">
                <span>I approve up to <strong id="narration-paid-count">0</strong> paid AI33 line <span id="narration-paid-noun">requests</span> with <strong id="narration-paid-voice">Aaron Ralby (clone_2698781)</strong>.</span>
              </label>
            </div>
            <div class="cp-narration-actions">
              <button class="cp-save" id="narration-submit" type="button" disabled>Generate narration</button>
              <button class="cp-mini" id="narration-stop" type="button" hidden>Stop after current line</button>
              <button class="cp-mini" id="narration-retry" type="button" hidden>Retry unfinished</button>
            </div>
            <p class="cp-help cp-narration-recording-help" id="narration-lines-help">Each saved line is one paid AI33 request. Requests run one at a time with a short throttle; completed takes are reused on resume. Stop finishes the current line, then stops.</p>
            <p class="cp-warn" id="narration-warning" role="status" aria-live="polite" hidden></p>
            <div class="cp-narration-job" id="narration-job" hidden>
              <p class="cp-status" id="narration-status" role="status" aria-live="polite"></p>
              <progress class="cp-narration-progress" id="narration-progress" max="1" value="0" aria-label="Narration job progress" hidden></progress>
              <pre class="cp-pre cp-narration-log" id="narration-log" aria-label="Narration job log" hidden></pre>
            </div>
          </div>
        </div>
        <section class="cp-narration-review" id="narration-review" aria-labelledby="narration-review-title" hidden>
          <div class="cp-narration-review-head">
            <h3 class="cp-narration-subtitle" id="narration-review-title">Listen and compare</h3>
            <p class="cp-narration-review-summary" id="narration-review-summary" role="status" aria-live="polite">No takes yet.</p>
            <button class="cp-mini" id="narration-takes-refresh" type="button">Refresh takes</button>
          </div>
          <ol class="cp-narration-takes" id="narration-takes" aria-label="Narration takes"></ol>
        </section>
      </div>
    </details>
    <p class="cp-scope">Built locally. Prompt text only. Local narration runs only through the local launcher, after an explicit paid line and voice confirmation; this page never receives the AI33 token. Sinhala translation runs through the local launcher's A6 adapter, is view-only, and stays in this browser session; the page never receives the A6 token.</p>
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
