const one = s => String(s ?? '').trim().replace(/\s+/g, ' ');
const exact = s => String(s ?? '').trim();
const block = s => String(s ?? '').replace(/\r\n?/g, '\n').trim();

const EVIDENCE_SLUGS = new Set(['archive-lighttable', 'briefing-board', 'microscope', 'satellite-briefing', 'vintage-collage']);

export const DEFAULT_IMAGE_MODEL = 'gpt-image-2.6-flare';

export const IMAGE_MODELS = Object.freeze([
  { id: 'gpt-image-2.5', name: 'GPT Image 2.5' },
  { id: 'gpt-image-2.5-flare', name: 'GPT Image 2.5 Flare' },
  { id: 'gpt-image-2.5-sunburst', name: 'GPT Image 2.5 Sunburst' },
  { id: 'gpt-image-2.6-flare', name: 'GPT Image 2.6 Flare', default: true },
  { id: 'gpt-image-2.6-sunburst', name: 'GPT Image 2.6 Sunburst' }
]);

const IMAGE_MODEL_IDS = new Set(IMAGE_MODELS.map(model => model.id));

export const MAX_ATTACHMENT_BYTES = 100 * 1024 * 1024;

export const SETTINGS_KEY = 'lemo-opuscar.composer.settings.v1';
export const SETTINGS_VERSION = 1;

export const API = Object.freeze({
  catalog: '/api/composer/catalog',
  session: '/api/composer/session',
  attachments: '/api/composer/attachments'
});

const SETTING_ENUMS = {
  narration: ['', 'off'],
  picture: ['', '16:9', '9:16', 'both'],
  subtitles: ['', 'on', 'off'],
  images: ['', 'supplied', 'generated', 'none'],
  music: ['', 'supplied', 'none'],
  storyboard: ['', 'no']
};

export const DEFAULT_SETTINGS = Object.freeze({
  style: '',
  runtime: '',
  language: '',
  voice: Object.freeze({ id: '', name: '' }),
  narration: '',
  picture: '',
  subtitles: '',
  images: '',
  music: '',
  storyboard: '',
  imageModel: DEFAULT_IMAGE_MODEL
});

export function defaultSettings() {
  return { ...DEFAULT_SETTINGS, voice: { ...DEFAULT_SETTINGS.voice } };
}

export function normalizeImageModel(value) {
  const id = one(value);
  return IMAGE_MODEL_IDS.has(id) ? id : DEFAULT_IMAGE_MODEL;
}

function styleDetails(style) {
  if (!style) return null;
  const cat = style.cat || style.cat_en || '';
  return {
    name: style.name || style.en || style.slug,
    slug: style.slug,
    cat,
    needsImage: Array.isArray(style.needs) ? style.needs.includes('image-generation') : !!style.needsImage,
    evidence: style.evidence === true || style.evidence === '1' || cat === 'Edit & Documentary' || EVIDENCE_SLUGS.has(style.slug)
  };
}

export const isEnglish = language => {
  const value = one(language);
  return !!value && /^en(?:glish)?\b/i.test(value);
};

function voiceParts(values = {}) {
  const raw = values.voice;
  if (raw && typeof raw === 'object') {
    return { id: one(raw.id), name: exact(raw.name) };
  }
  return { id: one(raw), name: exact(values.voiceName) };
}

function isNoNarration(values) {
  const voice = voiceParts(values);
  return values.narration === 'off' || /^(none|no narration|silent)$/i.test(voice.id) || /^(none|no narration|silent)$/i.test(voice.name);
}

export function imageChoiceConflict(value, style) {
  if (!style) return false;
  if (style.needsImage) return value === 'supplied' || value === 'none';
  if (style.evidence) return value === 'generated';
  return false;
}

export function imageConflictMessage(style) {
  if (!style) return '';
  if (style.needsImage) return 'This style needs generated images; “Use my images” and “No generated stills” conflict with it.';
  if (style.evidence) return 'This evidence-driven style uses real material; generated stills conflict with it.';
  return '';
}

export function copyStatusStale(shown, current, copied) {
  return !!shown && current !== copied;
}

export function sentPromptStale(sent, currentSignature, sentSignature, currentAttachments = '', sentAttachments = '') {
  return !!sent && (currentSignature !== sentSignature || currentAttachments !== sentAttachments);
}

export function runtimeLine(value) {
  const target = one(value);
  if (!target || /^(auto|content[- ]led)$/i.test(target)) {
    return 'Video length: Auto — based on the story; no fixed target. Estimate narration and picture runtime before the paid gate, then measure both after voice audio exists.';
  }
  return `Video length: target ${target} (a constraint). Shape the story to fit it; estimate narration and picture runtime before the paid gate and revise before more paid work if the target cannot fit.`;
}

function languageLine(value) {
  const language = one(value);
  return language
    ? `Language: ${language}.`
    : 'Language: follow my request and the topic; if they do not settle the language, ask me once. Use English only when the request and topic are English.';
}

export function voiceLine(values = {}) {
  if (isNoNarration(values)) return 'Voice: no narration; skip narration and the AI33 calls.';
  const { id, name } = voiceParts(values);
  const language = one(values.language);
  if (id) {
    const label = name || 'Saved AI33 clone';
    const check = values.voiceState === 'missing'
      ? 'The live catalog check in this browser did not list this voice. Verify the exact name and id in the AI33 clone catalog before any AI33 call; if either is absent, stop and ask me.'
      : values.voiceState === 'unverified'
        ? 'This browser could not check the live catalog. Verify the exact name and id in the AI33 clone catalog before any AI33 call; if either is absent, stop and ask me.'
        : 'Verify the exact name and id in the live AI33 clone catalog before any AI33 call; if either is absent, stop and ask me.';
    const quoted = JSON.stringify(label);
    const helper = id === 'clone_2698781'
      ? `Use the video-production narration helper with --voice-name ${quoted} (or omit the voice for this verified default); do not use a different id or voice.`
      : `Use the video-production narration helper with --voice-name ${quoted}; do not pass the id as --voice-id (that helper accepts only the verified default id).`;
    return `Voice: ${label} (${id}), an existing AI33 clone. ${check} ${helper} Never substitute another voice.`;
  }
  if (isEnglish(language)) {
    return 'Voice: Aaron Ralby (clone_2698781), the verified English default. Use the narration helper default or --voice-name "Aaron Ralby"; the wrapper resolves it to clone_2698781. Verify the exact name and id in the live AI33 clone catalog before any AI33 call and never substitute another voice.';
  }
  if (language) {
    return `Voice: an existing verified AI33 clone that fits ${language}. List the live catalog's exact names and ids, ask me to choose, and use --voice-name with the exact name; do not default to Aaron Ralby or another voice.`;
  }
  return 'Voice: match the language of my request and topic. Use Aaron Ralby (clone_2698781) only for an English film; for another language, ask me to choose from the live catalog’s exact names and ids and do not default to Aaron Ralby.';
}

function pictureLine(value) {
  if (value === 'both') return 'Picture: 1920×1080 at 24 fps (or STYLE.md), plus a 1080×1920 vertical version that reuses the mix.';
  if (value === '9:16') return 'Picture: 1080×1920 vertical at 24 fps (or STYLE.md); no landscape version.';
  if (value === '16:9') return 'Picture: 1920×1080 at 24 fps (or STYLE.md); no vertical version.';
  return 'Picture: 1920×1080 at 24 fps (or STYLE.md); no vertical version.';
}

function subtitleLine(value) {
  return value === 'off'
    ? 'Subtitles: no burned-in captions; still write the matching .srt sidecar whenever the film has narration, using Lemo’s naming rule.'
    : 'Subtitles: burned-in captions plus a matching .srt.';
}

function imageLine(value, style) {
  if (value === 'supplied') {
    if (style && style.needsImage) return 'Images: I will supply images, but this style needs generated stills; stop and ask me to change the style or the image plan.';
    if (style && style.evidence) return 'Images: use the real material I will supply; never generate, code-render, or fabricate documentary evidence.';
    return 'Images: use the images I will supply first; never substitute generated stills for real material.';
  }
  if (value === 'none') {
    if (style && style.needsImage) return 'Images: no generated stills were requested, but this style needs image generation; stop and ask me to change the style or the image plan.';
    if (style && style.evidence) return 'Images: no generated stills; use the real material the style requires and never generate, code-render, or fabricate documentary evidence.';
    return style ? 'Images: no generated stills; keep the film code-rendered.' : 'Images: no generated stills; follow the chosen style’s native path.';
  }
  if (value === 'generated') {
    if (style && style.evidence) return 'Images: generated stills conflict with this evidence-driven style; stop and ask me to change the style or the image plan.';
    if (style && style.needsImage) return 'Images: this style needs generated stills; use the image model below for those stills and include the image count in the paid gate. Supplied images still come first when present.';
    return 'Images: generated stills are allowed but this preference alone never starts generation; generate only the stills I explicitly ask for, and include them in the paid gate. Supplied images still come first when present.';
  }
  if (style && style.needsImage) return 'Images: this style needs generated stills; plan the image count and include it in the paid gate.';
  if (style && style.evidence) return 'Images: use the real material this evidence-driven style requires; never generate, code-render, or fabricate documentary evidence.';
  return style
    ? 'Images: follow the chosen style; no image generation unless I ask. The style draws in code.'
    : 'Images: follow the chosen style; no image generation unless I ask.';
}

export function imageModelLine(value) {
  const raw = one(value);
  const id = normalizeImageModel(raw);
  const note = raw && raw !== id ? ' The supplied value is not a verified model, so the default is used instead.' : '';
  return `Image model: ${id}${id === DEFAULT_IMAGE_MODEL ? ' (default)' : ''}.${note} Use this exact model only for generated stills that the style or this brief permits or needs; choosing the model never starts generation. Never use a bare gpt-image-2.6 or any model outside the five verified A6 IDs.`;
}

function musicLine(value) {
  if (value === 'supplied') return 'Music: use the music I supply; keep the original and convert or trim it for the mix if needed.';
  if (value === 'none') return 'Music: no music — no score, no soundtrack, no foley. Add no music bed, and do not use foley or other added sound design as a substitute. Keep only the diegetic sound effects the picture itself requires (for example a door or a tool); if I ask for silence, remove those too.';
  return 'Music: Lemo’s score and foley in the style’s palette; no assumed track.';
}

function storyboardLine(style, storyboardNo) {
  if (storyboardNo) {
    if (style && style.needsImage) return 'Storyboard: no (storyboard=no; my explicit “No storyboard” choice). Omit the separate 6–9 key-shot storyboard deliverable and its approval gate; still plan the shot list and image coverage, include the planned image count in the paid-generation approval, and keep the visual-look approval.';
    if (style && style.evidence) return 'Storyboard: no (storyboard=no; my explicit “No storyboard” choice). Omit the separate storyboard deliverable and its approval gate; still plan the shot list and coverage from the real material, and keep the paid-generation and visual-look approvals.';
    return 'Storyboard: no (storyboard=no; my explicit “No storyboard” choice). Omit the separate 6–9 key-shot storyboard deliverable and its approval gate; still plan the shot list and coverage, and keep the paid-generation and visual-look approvals.';
  }
  if (style && style.needsImage) return 'Storyboard: yes. This style needs generated images, so render its 6–9 key shots inside the initial paid batch, then show the sheet and wait for approval before the rest.';
  if (style && style.evidence) return 'Storyboard: yes. Render 6–9 key shots from the real material and wait for approval before images and narration. This is an additional gate.';
  return 'Storyboard: yes. Render 6–9 key shots with the real drawing code and wait for approval before images and narration. This is an additional gate.';
}

function visualLookLine(style) {
  const frames = style && style.needsImage
    ? 'three generated stills or a contact sheet built from them'
    : style && style.evidence
      ? 'three frames built from the real material'
      : 'three style frames or a contact sheet made with the real drawing code';
  return `Visual look (always required, after the real frames exist and before the full render): show ${frames}, then ask Render now / Change something / Stop. Never skip this approval, even after a paid-gate opt-out, a storyboard approval, or a storyboard opt-out.`;
}

function gateLines(style, storyboardNo) {
  const lines = ['Gates (stop and wait):'];
  let n = 1;
  const paid = 'Paid generation: before any paid image or voice call, show the brief, runtime estimate, shot list with planned image count, and line count, then wait for my explicit go-ahead. “Looks good” is not a go-ahead.';
  if (!storyboardNo && style && style.needsImage) {
    lines.push(`${n++}. Paid generation (storyboard frames only): before generating the storyboard’s key shots, show the brief, runtime estimate, shot count, and line count, then wait for my explicit go-ahead; this approves only the frames.`);
    lines.push(`${n++}. Storyboard: show the generated sheet with the logline and what you are least sure about, and wait for my approval before the rest.`);
    lines.push(`${n++}. Paid generation (rest): after storyboard approval, show the full brief, runtime estimate, remaining image count, and line count, then wait for my explicit go-ahead before the remaining image and voice calls.`);
  } else {
    if (!storyboardNo) {
      lines.push(`${n++}. Storyboard: render 6–9 key shots with the real drawing code (real material for an evidence-driven style) and wait for my approval before images and narration.`);
    }
    lines.push(`${n++}. ${paid}`);
  }
  lines.push(`${n++}. ${visualLookLine(style)}`);
  return lines;
}

export function hasLocalPaths(values = {}) {
  const text = [block(values.topic), block(values.instructions)].filter(Boolean).join('\n');
  return /(?:^|[\s"'(=])(?:[A-Za-z]:[\\/]|\\\\[^\\\s]+\\|file:\/\/|~\/|\/(?:Users|home|mnt|Volumes|var|tmp)\/)/.test(text);
}

function localPathLine() {
  return 'Local paths: if my topic or instructions contain a path on my machine, treat it exactly as written and access it locally. Do not fetch, upload, copy, or rewrite that path, and do not treat it as an uploaded asset.';
}

function safeProject(value) {
  const slug = one(value).toLowerCase();
  return /^[a-z0-9][a-z0-9._-]{0,63}$/.test(slug) && !slug.endsWith('.') ? slug : '';
}

function attachmentList(values = {}) {
  const list = Array.isArray(values.attachments) ? values.attachments : [];
  return list
    .filter(item => item && exact(item.path) && exact(item.name))
    .map(item => ({
      name: exact(item.name),
      path: exact(item.path),
      size: Number.isFinite(Number(item.size)) ? Number(item.size) : 0,
      project: one(item.project)
    }));
}

export function formatBytes(bytes) {
  const value = Number(bytes);
  if (!Number.isFinite(value) || value <= 0) return '0 B';
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(value < 10240 ? 1 : 0)} KB`;
  return `${(value / (1024 * 1024)).toFixed(value < 10 * 1024 * 1024 ? 1 : 0)} MB`;
}

function attachmentLines(values = {}) {
  const list = attachmentList(values);
  if (!list.length) return [];
  const slug = safeProject(values.projectSlug) || safeProject(list[0].project);
  const directory = slug ? `videos/${slug}/` : 'the film’s project folder';
  const lines = [
    `Project directory: ${directory} — use this folder for the film. The local launcher already copied the files below into it.`,
    'Uploaded assets (absolute paths on my machine):'
  ];
  for (const item of list) {
    lines.push(`- ${item.path} (${item.name}, ${formatBytes(item.size)})`);
  }
  lines.push('Use these supplied assets; do not ask me to re-upload them, and do not substitute generated files for them.');
  return lines;
}

export function composePrompt(values = {}, rawStyle = null) {
  const style = styleDetails(rawStyle);
  const topic = block(values.topic);
  const instructions = block(values.instructions);
  const storyboardNo = one(values.storyboard) === 'no';
  const lines = ['Make one Lemo-Opuscar film with the video-production skill.', ''];
  lines.push(`Topic: ${topic || 'not set. Ask me for the film’s topic before planning.'}`);
  if (style) {
    lines.push(`Style: ${style.name} (${style.slug}). Read styles/${style.slug}/STYLE.md and keep its invariants fixed.`);
    if (style.needsImage) lines.push('This style needs generated images; include the image count in the paid gate.');
    if (style.evidence) lines.push('This is an evidence-driven style: use real material, never generated stills or fabricated evidence.');
  } else {
    lines.push('Style: not chosen. Offer two or three verified catalog styles as Name (slug), point me to the full index (styles/README.md) and the custom path, and wait for my choice unless I say “you decide”.');
  }
  if (instructions) {
    lines.push('');
    lines.push('Additional instructions:');
    lines.push(instructions);
  }
  const assets = attachmentLines(values);
  if (assets.length) {
    lines.push('');
    lines.push(...assets);
  }
  if (hasLocalPaths(values)) {
    lines.push('');
    lines.push(localPathLine());
  }
  lines.push('');
  lines.push(runtimeLine(values.runtime));
  lines.push(languageLine(values.language));
  lines.push(voiceLine(values));
  lines.push(pictureLine(values.picture));
  lines.push(subtitleLine(values.subtitles));
  lines.push(imageLine(values.images, style));
  lines.push(imageModelLine(values.imageModel));
  lines.push(musicLine(values.music));
  lines.push(storyboardLine(style, storyboardNo));
  lines.push('');
  lines.push(...gateLines(style, storyboardNo));
  lines.push('');
  const nativePath = style && style.evidence
    ? 'gather and use real material for this evidence-driven style; never generate, code-render, or fabricate its evidence'
    : style && style.needsImage
      ? 'generate the stills and render the film through the style’s native path'
      : style
        ? 'render the film in code as the skill describes'
        : 'render the film through the style’s native path as the skill describes';
  lines.push(`Use the video-production skill defaults for anything this brief leaves unset. Keep every text artifact on the Kilo model, and ${nativePath}.`);
  lines.push('If a material setting is still open, ask once with recommendations before the treatment; do not ask me to restate anything above.');
  return lines.join('\n');
}

export function briefParts(values = {}) {
  const topic = block(values.topic);
  const instructions = block(values.instructions);
  return { topic, instructions, hasBrief: !!one(topic) };
}

export function activeSettingCount(values = {}) {
  let n = ['instructions', 'style', 'runtime', 'language', 'picture', 'subtitles', 'images', 'music', 'storyboard']
    .filter(key => one(values[key])).length;
  if (voiceParts(values).id) n += 1;
  if (values.narration) n += 1;
  if (one(values.imageModel) && normalizeImageModel(values.imageModel) !== DEFAULT_IMAGE_MODEL) n += 1;
  return n;
}

export function composeTurn(values = {}, rawStyle = null) {
  const brief = briefParts(values);
  if (!brief.hasBrief) return { ok: false, hint: 'Add a brief first.', prompt: '', brief };
  return { ok: true, hint: '', prompt: composePrompt(values, rawStyle), brief };
}

export function projectSlugFor(topic, options = {}) {
  const now = Number.isFinite(options.now) ? options.now : Date.now();
  const random = typeof options.random === 'function' ? options.random() : Math.random();
  const text = one(topic).normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const base = text.replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40).replace(/-+$/g, '');
  const stamp = Math.max(0, Math.floor(now)).toString(36).slice(-6).padStart(6, '0');
  const rand = Math.max(0, Math.min(1679615, Math.floor(random * 1679616))).toString(36).padStart(4, '0');
  const unique = `${stamp}${rand}`.slice(-10);
  const date = new Date(now);
  const pad = n => String(n).padStart(2, '0');
  const fallback = `brief-${date.getUTCFullYear()}${pad(date.getUTCMonth() + 1)}${pad(date.getUTCDate())}-${pad(date.getUTCHours())}${pad(date.getUTCMinutes())}${pad(date.getUTCSeconds())}`;
  const stem = base || fallback;
  return `${stem.slice(0, Math.max(1, 63 - unique.length))}-${unique}`;
}

export function attachmentsBlockSend(items = []) {
  return (Array.isArray(items) ? items : []).some(item => item && item.status !== 'done');
}

export function attachmentBlockMessage(items = []) {
  const list = Array.isArray(items) ? items : [];
  if (list.some(item => item && (item.status === 'queued' || item.status === 'uploading'))) {
    return 'Wait for the uploads to finish before sending or copying.';
  }
  if (list.some(item => item && item.status === 'error')) {
    return 'Retry or remove the failed attachments before sending or copying.';
  }
  return '';
}

export function attachmentStatusText(item) {
  if (!item) return '';
  if (item.status === 'queued') return 'Waiting to upload';
  if (item.status === 'uploading') return 'Uploading…';
  if (item.status === 'done') return 'Uploaded';
  if (item.status === 'error') return item.error || 'Upload failed';
  return '';
}

export function attachmentUrl(project, filename, origin = '') {
  const params = new URLSearchParams();
  params.set('project', one(project));
  params.set('filename', String(filename ?? ''));
  const base = one(origin) || (typeof location !== 'undefined' ? location.origin : '');
  return `${base}${API.attachments}?${params.toString()}`;
}

export function uploadErrorMessage(status, error = '') {
  if (status === 0) return 'Can’t reach the local launcher. Start it and retry.';
  if (status === 401 || status === 403) return 'The local launcher rejected the upload token. Retry to get a new session.';
  if (status === 404) return 'The local launcher is required for uploads. Start it and retry.';
  if (status === 413) return 'This file is over the 100 MiB limit.';
  if (status === 415) return 'The local launcher did not accept the file upload format.';
  if (status === 400) return error || 'The local launcher rejected the file.';
  return error || `Upload failed (HTTP ${status}).`;
}

function settingsEnum(key, value) {
  const text = one(value);
  return SETTING_ENUMS[key].includes(text) ? text : '';
}

export function settingsFromValues(values = {}) {
  const voice = voiceParts(values);
  return {
    style: one(values.style),
    runtime: one(values.runtime),
    language: one(values.language),
    voice: { id: voice.id, name: voice.name },
    narration: settingsEnum('narration', values.narration),
    picture: settingsEnum('picture', values.picture),
    subtitles: settingsEnum('subtitles', values.subtitles),
    images: settingsEnum('images', values.images),
    music: settingsEnum('music', values.music),
    storyboard: settingsEnum('storyboard', values.storyboard),
    imageModel: normalizeImageModel(values.imageModel)
  };
}

export function settingsEqual(a, b) {
  return JSON.stringify(settingsFromValues(a)) === JSON.stringify(settingsFromValues(b));
}

function readSavedString(settings, key) {
  if (settings[key] == null) return '';
  if (typeof settings[key] !== 'string') throw new Error(`Saved settings field ${key} is not a string.`);
  return settings[key].trim();
}

function readSavedEnum(settings, key) {
  if (settings[key] == null) return '';
  if (typeof settings[key] !== 'string' || !SETTING_ENUMS[key].includes(settings[key].trim())) {
    throw new Error(`Saved settings field ${key} is not valid.`);
  }
  return settings[key].trim();
}

export function sanitizeSettings(raw) {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) throw new Error('Saved settings must be an object.');
  const settings = defaultSettings();
  settings.style = readSavedString(raw, 'style');
  settings.runtime = readSavedString(raw, 'runtime');
  settings.language = readSavedString(raw, 'language');
  settings.narration = readSavedEnum(raw, 'narration');
  settings.picture = readSavedEnum(raw, 'picture');
  settings.subtitles = readSavedEnum(raw, 'subtitles');
  settings.images = readSavedEnum(raw, 'images');
  settings.music = readSavedEnum(raw, 'music');
  settings.storyboard = readSavedEnum(raw, 'storyboard');
  if (raw.imageModel != null) {
    if (typeof raw.imageModel !== 'string' || !IMAGE_MODEL_IDS.has(raw.imageModel.trim())) {
      throw new Error('Saved image model is not verified.');
    }
    settings.imageModel = raw.imageModel.trim();
  }
  if (raw.voice != null) {
    if (typeof raw.voice !== 'object' || Array.isArray(raw.voice)) throw new Error('Saved voice is not valid.');
    const id = raw.voice.id == null ? '' : raw.voice.id;
    const name = raw.voice.name == null ? '' : raw.voice.name;
    if (typeof id !== 'string' || typeof name !== 'string') throw new Error('Saved voice id and name must be strings.');
    const voice = { id: id.trim(), name: name.trim() };
    if (!voice.id !== !voice.name) throw new Error('Saved voice needs both an id and a name.');
    settings.voice = voice;
  }
  return settings;
}

export function savedSettingsPayload(values = {}) {
  return { version: SETTINGS_VERSION, settings: settingsFromValues(values) };
}

export function loadSavedSettings(storage) {
  if (!storage || typeof storage.getItem !== 'function') {
    return { status: 'unavailable', settings: defaultSettings(), message: 'Saved settings are not available in this browser.' };
  }
  let raw;
  try {
    raw = storage.getItem(SETTINGS_KEY);
  } catch (e) {
    return { status: 'unavailable', settings: defaultSettings(), message: 'Saved settings are not available in this browser.' };
  }
  if (raw == null) return { status: 'empty', settings: defaultSettings(), message: '' };
  let parsed;
  try {
    parsed = JSON.parse(raw);
  } catch (e) {
    try { storage.removeItem(SETTINGS_KEY); } catch (ignored) {}
    return { status: 'error', settings: defaultSettings(), message: 'Saved settings could not be read; using defaults.' };
  }
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed) || parsed.version !== SETTINGS_VERSION) {
    try { storage.removeItem(SETTINGS_KEY); } catch (ignored) {}
    return { status: 'error', settings: defaultSettings(), message: 'Saved settings have an unsupported version; using defaults.' };
  }
  try {
    return { status: 'loaded', settings: sanitizeSettings(parsed.settings), message: '' };
  } catch (e) {
    try { storage.removeItem(SETTINGS_KEY); } catch (ignored) {}
    return { status: 'error', settings: defaultSettings(), message: 'Saved settings could not be read; using defaults.' };
  }
}

export function saveSavedSettings(storage, values = {}) {
  const settings = settingsFromValues(values);
  if (!storage || typeof storage.setItem !== 'function') {
    return { ok: false, settings, message: 'Settings could not be saved in this browser.' };
  }
  try {
    storage.setItem(SETTINGS_KEY, JSON.stringify({ version: SETTINGS_VERSION, settings }));
    return { ok: true, settings, message: 'Saved.' };
  } catch (e) {
    return { ok: false, settings, message: 'Settings could not be saved in this browser.' };
  }
}

export function newBriefPlan(savedSettings = null) {
  const settings = savedSettings ? sanitizeSettings(savedSettings) : defaultSettings();
  return {
    topic: '',
    instructions: '',
    prompt: '',
    attachments: [],
    projectSlug: '',
    emptyState: true,
    transcript: false,
    settings
  };
}

export async function copyPrompt(text, env = {}) {
  const nav = env.navigator ?? (typeof navigator !== 'undefined' ? navigator : undefined);
  const doc = env.document ?? (typeof document !== 'undefined' ? document : undefined);
  try {
    if (nav && nav.clipboard && typeof nav.clipboard.writeText === 'function') {
      await nav.clipboard.writeText(text);
      return true;
    }
  } catch (e) {}
  if (!doc || typeof doc.createElement !== 'function') return false;
  let area;
  try {
    area = doc.createElement('textarea');
    area.value = text;
    area.setAttribute('readonly', '');
    area.style.cssText = 'position:fixed;top:0;left:-9999px;opacity:0';
    const host = doc.body || doc.documentElement;
    host.appendChild(area);
    if (typeof area.select === 'function') area.select();
    if (typeof area.setSelectionRange === 'function') area.setSelectionRange(0, text.length);
    return !!(typeof doc.execCommand === 'function' && doc.execCommand('copy'));
  } catch (e) {
    return false;
  } finally {
    if (area && typeof area.remove === 'function') area.remove();
  }
}

function readStyle(select) {
  const option = select && select.selectedOptions && select.selectedOptions[0];
  if (!option || !option.value) return null;
  return {
    name: option.dataset.name || option.value,
    slug: option.value,
    cat: option.dataset.cat || '',
    needsImage: option.dataset.needs === '1',
    evidence: option.dataset.evidence === '1',
    missing: option.dataset.missing === '1'
  };
}

function readValues(form, state) {
  const field = name => form.elements.namedItem(name);
  const value = name => {
    const input = field(name);
    return input ? input.value : '';
  };
  const narration = field('narration');
  const voice = field('voice');
  const voiceOption = voice && voice.selectedOptions && voice.selectedOptions[0];
  const voiceId = voice ? voice.value : '';
  const voiceState = !voiceId ? '' : voiceOption && voiceOption.dataset.missing === '1'
    ? 'missing'
    : state.catalogStatus === 'ready' ? 'listed' : 'unverified';
  return {
    topic: value('topic'),
    instructions: value('instructions'),
    style: value('style'),
    runtime: value('runtime'),
    language: value('language'),
    voice: voiceId,
    voiceName: voiceOption ? exact(voiceOption.dataset.name) : '',
    voiceState,
    narration: narration && narration.checked ? 'off' : '',
    picture: value('picture'),
    subtitles: value('subtitles'),
    images: value('images'),
    music: value('music'),
    storyboard: value('storyboard') === 'no' ? 'no' : '',
    imageModel: normalizeImageModel(value('imageModel')),
    projectSlug: state.projectSlug,
    attachments: state.attachments
      .filter(item => item.status === 'done' && item.server)
      .map(item => ({ name: item.server.name, path: item.server.path, size: item.server.size, project: item.server.project }))
  };
}

function signature(values) {
  const project = values.attachments.length ? values.projectSlug : '';
  return [values.topic, values.instructions, values.style, values.runtime, values.language, values.voice,
    values.voiceName, values.voiceState, values.narration, values.picture, values.subtitles, values.images, values.music,
    values.storyboard, values.imageModel, project, values.attachments.map(item => item.path).join('\u0000')].join('\u0000');
}

export function attachmentSignature(items, projectSlug) {
  const done = items.filter(item => item.status === 'done' && item.server);
  if (!done.length) return '';
  return [projectSlug, done.map(item => `${item.server.project}:${item.server.path}`).join('\u0000')].join('\u0000');
}

class ApiError extends Error {
  constructor(message, options = {}) {
    super(message);
    this.status = Number(options.status) || 0;
    this.reachable = options.reachable !== false;
  }
}

async function readJsonResponse(response) {
  const text = await response.text();
  try {
    return JSON.parse(text);
  } catch (e) {
    return null;
  }
}

export function apiFailure(path, status, data) {
  const code = Number(status) || 0;
  const message = data && typeof data.error === 'string' ? data.error : `HTTP ${code}`;
  return { path, status: code, message, reachable: code !== 404 && code !== 0, unavailable: code === 404 };
}

async function getJson(path) {
  let response;
  try {
    response = await fetch(path, { cache: 'no-store', headers: { Accept: 'application/json' } });
  } catch (e) {
    throw new ApiError('Can’t reach the local launcher.', { status: 0, reachable: false });
  }
  const data = await readJsonResponse(response);
  if (!response.ok) {
    const failure = apiFailure(path, response.status, data);
    throw new ApiError(failure.message, failure);
  }
  if (!data || typeof data !== 'object') {
    throw new ApiError('The local launcher returned an unexpected response.', { status: response.status, reachable: true });
  }
  return data;
}

function normalizedVoices(data) {
  if (!Array.isArray(data)) throw new ApiError('The local launcher returned an unexpected voice catalog.', { status: 200, reachable: true });
  const seen = new Set();
  const voices = [];
  for (const voice of data) {
    if (!voice || typeof voice !== 'object') continue;
    const id = one(voice.id);
    const name = exact(voice.name);
    if (!id || !name || seen.has(id)) continue;
    seen.add(id);
    voices.push({ id, name });
  }
  return voices.sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' }));
}

function uploadResult(data, fallbackSize) {
  if (!data || typeof data !== 'object') throw new ApiError('The local launcher returned an incomplete upload result.', { status: 200, reachable: true });
  const name = exact(data.name);
  const path = exact(data.path);
  const project = one(data.project);
  const size = Number(data.size);
  if (!name || !path || !project) throw new ApiError('The local launcher returned an incomplete upload result.', { status: 200, reachable: true });
  return { name, path, project, size: Number.isFinite(size) ? size : fallbackSize };
}

function init() {
  const form = document.getElementById('compose-form');
  if (!form) return;

  const byId = id => document.getElementById(id);
  const stage = byId('stage');
  const emptyState = byId('empty-state');
  const transcript = byId('transcript');
  const userBrief = byId('user-brief');
  const userExtra = byId('user-extra');
  const userInstructions = byId('user-instructions');
  const assistant = byId('assistant-turn');
  const preview = byId('prompt-preview');
  const copyButton = byId('copy-prompt');
  const copyLabel = copyButton && copyButton.querySelector('span');
  const copyStatus = byId('copy-status');
  const copyBlock = byId('copy-block');
  const styleSelect = byId('style');
  const styleMatch = byId('style-match');
  const styleLink = byId('style-link');
  const styleWarning = byId('style-warning');
  const imageWarning = byId('image-warning');
  const images = form.elements.namedItem('images');
  const voiceSelect = byId('voice');
  const voiceStatus = byId('voice-status');
  const voiceWarning = byId('voice-warning');
  const voiceRetry = byId('voice-retry');
  const submitButton = byId('compose-submit');
  const hint = byId('compose-hint');
  const settings = byId('settings');
  const settingsCount = byId('settings-count');
  const settingsStatus = byId('settings-status');
  const saveButton = byId('save-settings');
  const topic = byId('topic');
  const instructions = byId('instructions');
  const attachButton = byId('attach-button');
  const attachInput = byId('attachments-input');
  const attachTray = byId('attach-tray');
  const attachList = byId('attachment-list');
  const attachSummary = byId('attachment-summary');
  const newBrief = byId('new-brief');
  const discardDialog = byId('discard-dialog');
  const discardCancel = byId('discard-cancel');
  const discardConfirm = byId('discard-confirm');
  const ideas = document.querySelectorAll('[data-idea]');

  let storage = null;
  try {
    storage = typeof localStorage !== 'undefined' ? localStorage : null;
  } catch (e) {
    storage = null;
  }
  const loaded = loadSavedSettings(storage);

  const state = {
    attachments: [],
    projectSlug: '',
    sessionToken: '',
    uploading: false,
    catalogStatus: 'loading',
    service: 'unknown',
    voiceTouched: false,
    savedSettings: loaded.settings,
    hasSavedSettings: loaded.status === 'loaded',
    settingsSnapshot: settingsFromValues(loaded.settings),
    settingsNotice: loaded.status === 'loaded'
      ? { kind: 'saved', text: 'Saved settings restored.' }
      : loaded.status === 'empty'
        ? { kind: 'empty', text: 'No saved settings yet.' }
        : { kind: 'error', text: loaded.message },
    sent: false,
    sentSignature: '',
    sentAttachmentSignature: '',
    lastPrompt: '',
    copiedPrompt: '',
    copyShown: false,
    copyTimer: 0,
    uid: 0
  };

  const setHint = text => {
    if (hint) hint.textContent = text;
  };

  const setSettingsStatus = (kind, text) => {
    if (!settingsStatus) return;
    if (settingsStatus.dataset.state !== kind) settingsStatus.dataset.state = kind;
    if (settingsStatus.textContent !== text) settingsStatus.textContent = text;
  };

  const renderSettingsNotice = () => {
    setSettingsStatus(state.settingsNotice.kind, state.settingsNotice.text);
  };

  const updateSettingsDirty = () => {
    const current = settingsFromValues(readValues(form, state));
    const dirty = !settingsEqual(current, state.settingsSnapshot);
    if (dirty) setSettingsStatus('dirty', 'Unsaved changes.');
    else renderSettingsNotice();
    return dirty;
  };

  const resetCopy = () => {
    if (!copyButton || !copyLabel || !copyStatus) return;
    window.clearTimeout(state.copyTimer);
    state.copyTimer = 0;
    copyButton.classList.remove('is-ok', 'is-err');
    copyLabel.textContent = 'Copy prompt';
    copyStatus.textContent = '';
    delete copyStatus.dataset.state;
    state.copiedPrompt = '';
    state.copyShown = false;
    if (copyBlock) {
      copyBlock.hidden = true;
      copyBlock.textContent = '';
    }
  };

  const updateStyle = style => {
    if (!styleMatch || !styleLink) return;
    if (!style) {
      styleMatch.textContent = 'No style chosen. The prompt asks the agent to offer two or three verified options.';
      styleMatch.dataset.state = '';
      styleLink.hidden = true;
      styleLink.removeAttribute('href');
      if (styleWarning) {
        styleWarning.hidden = true;
        styleWarning.textContent = '';
      }
      return;
    }
    if (style.missing) {
      styleMatch.textContent = `${style.name} · saved style not in this catalog`;
      styleMatch.dataset.state = 'warn';
      styleLink.hidden = true;
      styleLink.removeAttribute('href');
      if (styleWarning) {
        styleWarning.hidden = false;
        styleWarning.textContent = 'This saved style is not in the current catalog. The prompt still names its slug; check the style exists before production.';
      }
      return;
    }
    const detail = style.needsImage
      ? ' · needs generated images'
      : style.evidence
        ? ' · evidence-driven; real material only'
        : '';
    styleMatch.textContent = `${style.name} · ${style.cat}${detail}`;
    styleMatch.dataset.state = 'ok';
    styleLink.href = `../styles/${style.slug}/`;
    styleLink.hidden = false;
    if (styleWarning) {
      styleWarning.hidden = true;
      styleWarning.textContent = '';
    }
  };

  const syncImageOptions = style => {
    if (!images || !images.options) return;
    const setDisabled = (value, disabled) => {
      const option = Array.from(images.options).find(item => item.value === value);
      if (option) option.disabled = disabled;
    };
    setDisabled('supplied', !!(style && style.needsImage));
    setDisabled('none', !!(style && style.needsImage));
    setDisabled('generated', !!(style && style.evidence));
  };

  const autoGrow = () => {
    if (!topic) return;
    topic.style.height = 'auto';
    topic.style.height = `${Math.min(topic.scrollHeight, 168)}px`;
  };

  const setVoiceStatus = (kind, text) => {
    if (!voiceStatus) return;
    voiceStatus.dataset.state = kind;
    voiceStatus.textContent = text;
  };

  const setVoiceWarning = text => {
    if (!voiceWarning) return;
    voiceWarning.hidden = !text;
    if (text) voiceWarning.textContent = text;
    else voiceWarning.textContent = '';
    if (voiceSelect) {
      if (text) voiceSelect.setAttribute('aria-invalid', 'true');
      else voiceSelect.removeAttribute('aria-invalid');
    }
  };

  const voiceOption = (id, name) => {
    const option = document.createElement('option');
    option.value = id;
    option.dataset.name = name;
    option.textContent = `${name} — ${id}`;
    return option;
  };

  const missingVoiceOption = (id, name) => {
    const option = voiceOption(id, name);
    option.dataset.missing = '1';
    option.textContent = `${name} — ${id} (not in the live catalog)`;
    return option;
  };

  const savedVoiceOption = (id, name) => {
    const option = voiceOption(id, name);
    option.dataset.saved = '1';
    option.textContent = `${name} — ${id} (live catalog not checked)`;
    return option;
  };

  const selectedVoiceOption = () => voiceSelect && voiceSelect.selectedOptions ? voiceSelect.selectedOptions[0] : null;

  const renderVoiceOptions = voices => {
    if (!voiceSelect) return;
    const previous = selectedVoiceOption();
    const previousId = voiceSelect.value;
    const previousName = previous ? (previous.dataset.name || '') : '';
    const saved = state.savedSettings.voice || { id: '', name: '' };
    while (voiceSelect.options.length > 1) voiceSelect.remove(1);
    const group = document.createElement('optgroup');
    group.label = 'AI33 clone voices';
    for (const voice of voices) group.appendChild(voiceOption(voice.id, voice.name));
    const ids = new Set(voices.map(voice => voice.id));
    const wantedId = state.voiceTouched ? previousId : (previousId || saved.id);
    if (wantedId && !ids.has(wantedId)) {
      const name = previousName || (saved.id === wantedId ? saved.name : wantedId);
      group.appendChild(state.catalogStatus === 'ready' ? missingVoiceOption(wantedId, name) : savedVoiceOption(wantedId, name));
    }
    voiceSelect.appendChild(group);
    voiceSelect.value = wantedId || '';
    const chosen = selectedVoiceOption();
    if (chosen && chosen.dataset.missing === '1') {
      setVoiceWarning('This saved voice is not in the live catalog. Choose another voice or keep it; the prompt tells the agent to verify the exact name and id and never substitute another voice.');
    } else {
      setVoiceWarning('');
    }
    voiceRetry.hidden = state.catalogStatus !== 'error';
  };

  const loadCatalog = async () => {
    state.catalogStatus = 'loading';
    if (voiceRetry) {
      voiceRetry.disabled = true;
      voiceRetry.hidden = true;
    }
    if (attachButton) {
      attachButton.disabled = true;
      attachButton.setAttribute('aria-busy', 'true');
      attachButton.title = 'Checking the local launcher…';
    }
    setVoiceStatus('loading', 'Loading the live AI33 clone voice list from the local launcher…');
    try {
      const data = await getJson(API.catalog);
      state.service = 'ready';
      const errors = data.errors && typeof data.errors.voices === 'string' ? data.errors.voices : '';
      const voices = normalizedVoices(data.voices);
      state.catalogStatus = errors || !voices.length ? 'error' : 'ready';
      renderVoiceOptions(voices);
      if (errors) {
        setVoiceStatus('error', `The local launcher is running, but AI33 voices are unavailable: ${errors}`);
      } else if (!voices.length) {
        setVoiceStatus('error', 'The local launcher returned no AI33 clone voices.');
      } else {
        setVoiceStatus('ready', `${voices.length} AI33 clone ${voices.length === 1 ? 'voice' : 'voices'} loaded from the local launcher.`);
      }
      if (state.catalogStatus === 'error' && voiceSelect && voiceSelect.value) {
        setVoiceWarning('The live catalog could not confirm the selected voice. It is kept as selected; the prompt tells the agent to verify the exact name and id and never substitute another voice.');
      }
    } catch (e) {
      state.catalogStatus = 'error';
      state.service = e && e.reachable === false ? 'offline' : 'ready';
      renderVoiceOptions([]);
      if (state.service === 'offline') {
        setVoiceStatus('error', 'Local launcher required for the live voice list and uploads. The prompt composer still works.');
      } else {
        setVoiceStatus('error', `The local launcher could not load the voice catalog: ${e.message}`);
      }
      if (voiceSelect && voiceSelect.value) {
        setVoiceWarning(state.service === 'offline'
          ? 'Your selected voice is kept, but the live catalog could not be checked. The prompt tells the agent to verify the exact name and id and never substitute another voice.'
          : 'The live catalog could not confirm your selected voice. It is kept as selected; the prompt tells the agent to verify the exact name and id and never substitute another voice.');
      }
    } finally {
      if (voiceRetry) voiceRetry.disabled = false;
      if (attachButton) {
        attachButton.removeAttribute('aria-busy');
        attachButton.disabled = state.service === 'offline';
        attachButton.title = state.service === 'offline' ? 'Uploads need the local launcher.' : '';
      }
      refresh();
    }
  };

  const chooseVoice = id => {
    if (!voiceSelect) return;
    if (!id) {
      voiceSelect.value = '';
      setVoiceWarning('');
      return;
    }
    let option = Array.from(voiceSelect.options).find(item => item.value === id);
    if (!option) {
      const saved = state.savedSettings.voice || { id: '', name: '' };
      const name = saved.id === id ? saved.name : id;
      option = state.catalogStatus === 'ready' ? missingVoiceOption(id, name) : savedVoiceOption(id, name);
      const group = voiceSelect.querySelector('optgroup');
      if (group) group.appendChild(option);
      else voiceSelect.appendChild(option);
    }
    voiceSelect.value = id;
    if (option.dataset.missing === '1') {
      setVoiceWarning('This saved voice is not in the live catalog. Choose another voice or keep it; the prompt tells the agent to verify the exact name and id and never substitute another voice.');
    } else {
      setVoiceWarning('');
    }
  };

  const when = (input, value) => {
    if (input && input.value !== value) input.value = value;
  };

  const applySettings = settings => {
    const clean = sanitizeSettings(settings);
    if (styleSelect) {
      let option = Array.from(styleSelect.options).find(item => item.value === clean.style);
      if (!option && clean.style) {
        option = document.createElement('option');
        option.value = clean.style;
        option.dataset.name = clean.style;
        option.dataset.cat = '';
        option.dataset.needs = '0';
        option.dataset.evidence = '0';
        option.dataset.missing = '1';
        option.textContent = `${clean.style} (saved; not in this catalog)`;
        styleSelect.appendChild(option);
      }
      if (styleSelect.value !== clean.style) styleSelect.value = clean.style;
    }
    const runtime = form.elements.namedItem('runtime');
    const language = form.elements.namedItem('language');
    const picture = form.elements.namedItem('picture');
    const subtitles = form.elements.namedItem('subtitles');
    const imageModel = form.elements.namedItem('imageModel');
    const music = form.elements.namedItem('music');
    const storyboard = form.elements.namedItem('storyboard');
    const narration = form.elements.namedItem('narration');
    when(runtime, clean.runtime);
    when(language, clean.language);
    when(picture, clean.picture);
    when(subtitles, clean.subtitles);
    when(images, clean.images);
    when(imageModel, clean.imageModel);
    when(music, clean.music);
    when(storyboard, clean.storyboard);
    if (narration) narration.checked = clean.narration === 'off';
    state.savedSettings = { ...clean, voice: { ...clean.voice } };
    chooseVoice(clean.voice.id);
    state.settingsSnapshot = settingsFromValues(readValues(form, state));
  };

  const attachmentPath = item => {
    if (!item || !item.server) return '';
    const project = safeProject(item.server.project) || safeProject(state.projectSlug);
    if (project) return `videos/${project}/assets/${exact(item.server.name)}`;
    return item.server.path;
  };

  const metaText = item => {
    const parts = [formatBytes(item.size)];
    if (item.status === 'error') parts.push('Failed');
    else {
      const status = attachmentStatusText(item);
      if (status) parts.push(status);
    }
    if (item.status === 'done') {
      const path = attachmentPath(item);
      if (path) parts.push(path);
    }
    return parts.join(' · ');
  };

  const renderAttachmentRow = item => {
    const row = document.createElement('li');
    row.className = 'cp-attach-item';
    row.dataset.uid = item.uid;
    row.dataset.status = item.status;
    const main = document.createElement('div');
    main.className = 'cp-attach-main';
    const name = document.createElement('span');
    name.className = 'cp-attach-name';
    name.textContent = item.name;
    const meta = document.createElement('span');
    meta.className = 'cp-attach-meta';
    meta.textContent = metaText(item);
    main.append(name, meta);
    if (item.status === 'queued' || item.status === 'uploading') {
      const progress = document.createElement('progress');
      progress.className = 'cp-attach-progress';
      progress.max = 100;
      if (item.status === 'queued') progress.value = 0;
      progress.setAttribute('aria-label', `Upload progress for ${item.name}`);
      main.appendChild(progress);
    }
    if (item.status === 'error') {
      const error = document.createElement('span');
      error.className = 'cp-attach-error';
      error.textContent = item.error;
      main.appendChild(error);
    }
    const actions = document.createElement('div');
    actions.className = 'cp-attach-actions';
    if (item.status === 'error' && item.retryable) {
      const retry = document.createElement('button');
      retry.type = 'button';
      retry.className = 'cp-mini';
      retry.dataset.action = 'retry';
      retry.textContent = 'Retry';
      retry.setAttribute('aria-label', `Retry ${item.name}`);
      actions.appendChild(retry);
    }
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'cp-mini';
    remove.dataset.action = 'remove';
    remove.textContent = item.status === 'uploading' ? 'Cancel' : 'Remove';
    remove.title = item.status === 'uploading' ? 'Cancel this upload.' : 'Remove from this prompt; the uploaded file stays on disk.';
    remove.setAttribute('aria-label', item.status === 'uploading' ? `Cancel upload of ${item.name}` : `Remove ${item.name}`);
    actions.appendChild(remove);
    row.append(main, actions);
    return row;
  };

  const renderAttachments = () => {
    if (newBrief) {
      const pending = state.attachments.some(item => item.status === 'queued' || item.status === 'uploading');
      newBrief.disabled = pending;
      newBrief.title = pending ? 'Wait for the uploads to finish.' : '';
    }
    if (!attachTray || !attachList || !attachSummary) return;
    attachTray.hidden = state.attachments.length === 0;
    attachList.setAttribute('aria-busy', state.attachments.some(item => item.status === 'uploading' || item.status === 'queued') ? 'true' : 'false');
    if (!state.attachments.length) {
      attachList.replaceChildren();
      attachSummary.textContent = '';
      return;
    }
    attachList.replaceChildren(...state.attachments.map(renderAttachmentRow));
    const done = state.attachments.filter(item => item.status === 'done').length;
    const failed = state.attachments.filter(item => item.status === 'error').length;
    const uploading = state.attachments.filter(item => item.status === 'uploading').length;
    const waiting = state.attachments.filter(item => item.status === 'queued').length;
    const total = state.attachments.length;
    const summary = uploading || waiting
      ? `${done} of ${total} uploaded; ${uploading ? `${uploading} uploading` : ''}${uploading && waiting ? ', ' : ''}${waiting ? `${waiting} waiting` : ''}.`
      : failed
        ? `${done} of ${total} uploaded; ${failed} failed.`
        : `${done} of ${total} uploaded.`;
    attachSummary.textContent = summary;
  };

  const syncAttachments = () => {
    const values = readValues(form, state);
    const block = attachmentBlockMessage(state.attachments);
    const promptSignature = signature(values);
    const attachmentState = attachmentSignature(state.attachments, state.projectSlug);
    const signatureStale = state.sent && promptSignature !== state.sentSignature;
    const attachmentStale = state.sent && attachmentState !== state.sentAttachmentSignature;
    const stale = sentPromptStale(state.sent, promptSignature, state.sentSignature, attachmentState, state.sentAttachmentSignature);
    const hasPrompt = !!state.lastPrompt;
    if (stale && state.copyShown) resetCopy();
    if (submitButton) submitButton.disabled = !briefParts(values).hasBrief || !!block;
    if (copyButton) {
      copyButton.disabled = !!block || !hasPrompt || stale;
      if (copyButton.disabled) copyButton.setAttribute('aria-disabled', 'true');
      else copyButton.removeAttribute('aria-disabled');
      copyButton.title = stale && hasPrompt && !block ? 'Send again to refresh the prompt before copying.' : '';
    }
    if (copyBlock) {
      const text = block || (stale && hasPrompt
        ? attachmentStale && !signatureStale
          ? 'Send again to include the current attachments before copying.'
          : 'Send again to refresh the prompt with the current settings before copying.'
        : '');
      if (copyBlock.hidden !== !text) copyBlock.hidden = !text;
      if (copyBlock.textContent !== text) copyBlock.textContent = text;
    }
    if (block) setHint(block);
    else if (stale && hasPrompt) setHint(signatureStale ? 'Send again to refresh the prompt with the current settings.' : 'Send again to refresh the prompt with the current attachments.');
    return { block, stale, signatureStale, attachmentStale, values };
  };

  const refresh = () => {
    let values = readValues(form, state);
    const style = readStyle(styleSelect);
    syncImageOptions(style);
    let imageReset = '';
    if (images && imageChoiceConflict(values.images, style)) {
      images.value = '';
      values.images = '';
      imageReset = style && style.needsImage
        ? 'This style needs generated images; the image choice was reset to the style default.'
        : 'This evidence-driven style uses real material; the image choice was reset to the style default.';
    }
    updateStyle(style);
    const conflict = imageChoiceConflict(values.images, style);
    if (imageWarning) {
      imageWarning.hidden = !(conflict || imageReset);
      if (conflict) imageWarning.textContent = imageConflictMessage(style);
      else if (imageReset) imageWarning.textContent = imageReset;
    }
    if (images) {
      if (conflict) images.setAttribute('aria-invalid', 'true');
      else images.removeAttribute('aria-invalid');
    }
    if (settingsCount) {
      const n = activeSettingCount(values);
      settingsCount.hidden = n === 0;
      settingsCount.textContent = n ? `${n} set` : '';
    }
    if (copyStatusStale(state.copyShown, signature(values), state.sentSignature)) resetCopy();
    const { block, stale } = syncAttachments();
    if (!block && !stale) setHint('');
    updateSettingsDirty();
    autoGrow();
    return { values, style };
  };

  const selectPreview = () => {
    if (!preview) return;
    const range = document.createRange();
    range.selectNodeContents(preview);
    const selection = window.getSelection();
    if (!selection) return;
    selection.removeAllRanges();
    selection.addRange(range);
    preview.focus();
  };

  const handleSubmit = event => {
    if (event) event.preventDefault();
    const { values, style } = refresh();
    const block = attachmentBlockMessage(state.attachments);
    if (block) {
      setHint(block);
      return;
    }
    const turn = composeTurn(values, style);
    if (!turn.ok) {
      setHint(turn.hint);
      if (topic) topic.focus();
      return;
    }
    if (emptyState) emptyState.hidden = true;
    if (transcript) transcript.hidden = false;
    if (userBrief) userBrief.textContent = turn.brief.topic;
    if (userExtra && userInstructions) {
      const hasInstructions = !!turn.brief.instructions;
      userExtra.hidden = !hasInstructions;
      userInstructions.textContent = hasInstructions ? turn.brief.instructions : '';
    }
    if (preview) {
      preview.textContent = turn.prompt;
      preview.scrollTop = 0;
    }
    state.lastPrompt = turn.prompt;
    resetCopy();
    state.sent = true;
    state.sentSignature = signature(values);
    state.sentAttachmentSignature = attachmentSignature(state.attachments, state.projectSlug);
    setHint('Prompt ready.');
    syncAttachments();
    if (settings) settings.open = false;
    const reduced = typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (assistant && typeof assistant.scrollIntoView === 'function') {
      assistant.scrollIntoView({ block: 'start', behavior: reduced ? 'auto' : 'smooth' });
    } else if (stage) {
      stage.scrollTop = 0;
    }
  };

  const getSessionToken = async force => {
    if (state.sessionToken && !force) return state.sessionToken;
    const data = await getJson(API.session);
    const token = one(data.token);
    if (!token) throw new ApiError('The local launcher returned no upload token.', { status: 200, reachable: true });
    state.sessionToken = token;
    return token;
  };

  const uploadOne = async item => {
    item.status = 'uploading';
    item.error = '';
    item.retryable = false;
    if (!state.projectSlug) state.projectSlug = projectSlugFor(topic ? topic.value : '');
    renderAttachments();
    syncAttachments();
    const controller = typeof AbortController !== 'undefined' ? new AbortController() : null;
    item.controller = controller;
    try {
      for (let attempt = 0; attempt < 2; attempt += 1) {
        try {
          const token = await getSessionToken(attempt > 0);
          let response;
          try {
            response = await fetch(attachmentUrl(state.projectSlug, item.file.name), {
              method: 'POST',
              cache: 'no-store',
              headers: {
                'Content-Type': 'application/octet-stream',
                'X-Composer-Token': token
              },
              body: item.file,
              signal: controller ? controller.signal : undefined
            });
          } catch (e) {
            if (e && e.name === 'AbortError') {
              const aborted = new Error('Upload cancelled.');
              aborted.aborted = true;
              throw aborted;
            }
            throw new ApiError('Can’t reach the local launcher.', { status: 0, reachable: false });
          }
          const data = await readJsonResponse(response);
          if (!response.ok) {
            const failure = apiFailure(API.attachments, response.status, data);
            throw new ApiError(failure.message, failure);
          }
          item.server = uploadResult(data, item.size);
          item.status = 'done';
          item.controller = null;
          state.service = 'ready';
          if (attachButton) {
            attachButton.disabled = false;
            attachButton.title = '';
          }
          break;
        } catch (e) {
          if (e && e.aborted) throw e;
          if (e && (e.status === 401 || e.status === 403) && attempt === 0) {
            state.sessionToken = '';
            continue;
          }
          throw e;
        }
      }
    } catch (e) {
      if (e && e.aborted) return;
      item.status = 'error';
      item.error = uploadErrorMessage(e && e.status, e && e.message);
      item.retryable = !(e && (e.status === 413 || e.status === 415));
      item.controller = null;
      if (e && e.reachable === false) {
        state.service = 'offline';
        if (attachButton) {
          attachButton.disabled = true;
          attachButton.title = 'Uploads need the local launcher.';
        }
      }
    }
    renderAttachments();
    syncAttachments();
    refresh();
  };

  const pump = async () => {
    if (state.uploading) return;
    const next = state.attachments.find(item => item.status === 'queued');
    if (!next) {
      renderAttachments();
      syncAttachments();
      return;
    }
    state.uploading = true;
    await uploadOne(next);
    state.uploading = false;
    renderAttachments();
    syncAttachments();
    pump();
  };

  const addFiles = files => {
    const list = Array.from(files || []);
    for (const file of list) {
      state.uid += 1;
      const item = {
        uid: `a${state.uid}`,
        file,
        name: file.name,
        size: file.size,
        status: 'queued',
        error: '',
        retryable: false,
        server: null,
        controller: null
      };
      if (file.size === 0) {
        item.status = 'error';
        item.error = 'This file is empty.';
        item.retryable = false;
      } else if (file.size > MAX_ATTACHMENT_BYTES) {
        item.status = 'error';
        item.error = `Over the 100 MiB limit (${formatBytes(file.size)}).`;
        item.retryable = false;
      }
      state.attachments.push(item);
    }
    renderAttachments();
    syncAttachments();
    pump();
  };

  const removeAttachment = uid => {
    const index = state.attachments.findIndex(item => item.uid === uid);
    if (index < 0) return;
    const item = state.attachments[index];
    item.removed = true;
    if (item.controller) {
      try { item.controller.abort(); } catch (e) {}
    }
    state.attachments.splice(index, 1);
    renderAttachments();
    syncAttachments();
    refresh();
  };

  const retryAttachment = uid => {
    const item = state.attachments.find(entry => entry.uid === uid);
    if (!item) return;
    item.status = 'queued';
    item.error = '';
    item.retryable = false;
    item.server = null;
    renderAttachments();
    syncAttachments();
    pump();
  };

  const startNewBrief = () => {
    const plan = newBriefPlan(state.hasSavedSettings ? state.savedSettings : null);
    if (topic) topic.value = plan.topic;
    if (instructions) instructions.value = plan.instructions;
    applySettings(plan.settings);
    state.settingsNotice = state.hasSavedSettings
      ? { kind: 'saved', text: 'Saved settings kept.' }
      : { kind: 'empty', text: 'No saved settings yet.' };
    for (const item of state.attachments) {
      if (item.controller) {
        try { item.controller.abort(); } catch (e) {}
      }
    }
    state.attachments = [];
    state.projectSlug = '';
    state.voiceTouched = false;
    state.sent = false;
    state.sentSignature = '';
    state.sentAttachmentSignature = '';
    state.lastPrompt = '';
    if (preview) preview.textContent = '';
    if (userBrief) userBrief.textContent = '';
    if (userExtra) userExtra.hidden = true;
    if (userInstructions) userInstructions.textContent = '';
    if (transcript) transcript.hidden = true;
    if (emptyState) emptyState.hidden = false;
    if (settings) settings.open = false;
    resetCopy();
    renderAttachments();
    refresh();
    renderSettingsNotice();
    if (stage) stage.scrollTop = 0;
    if (topic) topic.focus();
  };

  const wantsNewBrief = () => {
    if (state.attachments.some(item => item.status === 'queued' || item.status === 'uploading')) {
      setHint('Wait for the uploads to finish or remove them before starting a new brief.');
      return;
    }
    const current = settingsFromValues(readValues(form, state));
    if (!settingsEqual(current, state.settingsSnapshot)) {
      if (discardDialog && typeof discardDialog.showModal === 'function') {
        try {
          discardDialog.showModal();
          if (discardCancel) discardCancel.focus();
        } catch (e) {
          if (typeof confirm === 'function' && confirm('Discard unsaved settings and start a new brief?')) startNewBrief();
        }
      } else if (typeof confirm === 'function' && confirm('Discard unsaved settings and start a new brief?')) {
        startNewBrief();
      }
      return;
    }
    startNewBrief();
  };

  if (copyButton && copyLabel && copyStatus && preview) {
    copyButton.addEventListener('click', async () => {
      const values = readValues(form, state);
      const block = attachmentBlockMessage(state.attachments);
      const attachmentState = attachmentSignature(state.attachments, state.projectSlug);
      const signatureStale = state.sent && signature(values) !== state.sentSignature;
      const stale = sentPromptStale(state.sent, signature(values), state.sentSignature, attachmentState, state.sentAttachmentSignature);
      if (block || stale) {
        const message = block || (signatureStale
          ? 'Send again to refresh the prompt with the current settings before copying.'
          : 'Send again to include the current attachments before copying.');
        if (copyBlock) {
          copyBlock.hidden = false;
          copyBlock.textContent = message;
        }
        setHint(message);
        return;
      }
      const text = state.lastPrompt || preview.textContent;
      if (!text) {
        copyStatus.textContent = 'Compose a prompt first.';
        return;
      }
      const ok = await copyPrompt(text, { navigator, document });
      window.clearTimeout(state.copyTimer);
      state.copiedPrompt = text;
      state.copyShown = true;
      copyButton.classList.toggle('is-ok', ok);
      copyButton.classList.toggle('is-err', !ok);
      copyLabel.textContent = ok ? 'Copied' : 'Copy failed';
      copyStatus.dataset.state = ok ? 'ok' : 'error';
      copyStatus.textContent = ok ? 'Copied to the clipboard.' : 'Copy failed. Select the prompt and copy it manually.';
      if (ok) {
        state.copyTimer = window.setTimeout(resetCopy, 2400);
      } else {
        selectPreview();
      }
    });
  }

  form.addEventListener('input', event => {
    if (event && event.target && event.target.id === 'voice') state.voiceTouched = true;
    refresh();
  });
  form.addEventListener('change', event => {
    if (event && event.target && event.target.id === 'voice') state.voiceTouched = true;
    if (event && event.target && event.target.id === 'voice' && voiceSelect && voiceSelect.value) {
      const chosen = selectedVoiceOption();
      if (chosen && chosen.dataset.missing === '1') {
        setVoiceWarning('This saved voice is not in the live catalog. Choose another voice or keep it; the prompt tells the agent to verify the exact name and id and never substitute another voice.');
      } else {
        setVoiceWarning('');
      }
    }
    refresh();
  });
  form.addEventListener('submit', handleSubmit);
  form.addEventListener('keydown', event => {
    if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return;
    const target = event.target;
    if (!target) return;
    if (target.tagName === 'INPUT' && target.type !== 'checkbox') {
      event.preventDefault();
      return;
    }
    if (target.tagName === 'TEXTAREA' && target.id === 'topic') {
      event.preventDefault();
      if (typeof form.requestSubmit === 'function') form.requestSubmit();
    }
  });

  if (attachButton && attachInput) {
    attachButton.addEventListener('click', () => attachInput.click());
    attachInput.addEventListener('change', () => {
      addFiles(attachInput.files);
      attachInput.value = '';
    });
  }

  if (attachList) {
    attachList.addEventListener('click', event => {
      const button = event.target && event.target.closest ? event.target.closest('button[data-action]') : null;
      if (!button) return;
      const row = button.closest('[data-uid]');
      if (!row) return;
      if (button.dataset.action === 'retry') retryAttachment(row.dataset.uid);
      if (button.dataset.action === 'remove') removeAttachment(row.dataset.uid);
    });
  }

  if (voiceRetry) voiceRetry.addEventListener('click', () => loadCatalog());

  if (saveButton) {
    saveButton.addEventListener('click', () => {
      const result = saveSavedSettings(storage, readValues(form, state));
      if (result.ok) {
        state.savedSettings = { ...result.settings, voice: { ...result.settings.voice } };
        state.hasSavedSettings = true;
        state.settingsSnapshot = result.settings;
        state.settingsNotice = { kind: 'saved', text: 'Saved.' };
        renderSettingsNotice();
      } else {
        state.settingsNotice = { kind: 'error', text: result.message };
        renderSettingsNotice();
      }
    });
  }

  if (newBrief) newBrief.addEventListener('click', wantsNewBrief);
  if (discardCancel) discardCancel.addEventListener('click', () => { if (discardDialog) discardDialog.close(); });
  if (discardConfirm) {
    discardConfirm.addEventListener('click', () => {
      if (discardDialog) discardDialog.close();
      startNewBrief();
    });
  }

  ideas.forEach(button => {
    button.addEventListener('click', () => {
      if (!topic) return;
      topic.value = button.dataset.idea || '';
      refresh();
      topic.focus();
    });
  });

  document.addEventListener('click', event => {
    if (settings && settings.open && !settings.contains(event.target)) settings.open = false;
  });

  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape') return;
    if (discardDialog && discardDialog.open) return;
    if (settings && settings.open) {
      settings.open = false;
      const summary = settings.querySelector('summary');
      if (summary) summary.focus();
    }
  });

  applySettings(loaded.settings);
  renderSettingsNotice();
  renderAttachments();
  if (stage && transcript && transcript.hidden) stage.scrollTop = 0;
  refresh();
  loadCatalog();
}

if (typeof document !== 'undefined') init();
