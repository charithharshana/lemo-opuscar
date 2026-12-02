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
  attachments: '/api/composer/attachments',
  projects: '/api/composer/projects',
  narration: '/api/composer/narration',
  narrationStatus: '/api/composer/narration/status',
  narrationSource: '/api/composer/narration/source',
  narrationStop: '/api/composer/narration/stop',
  narrationTakes: '/api/composer/narration/takes',
  narrationAudio: '/api/composer/narration/audio',
  narrationTranslation: '/api/composer/narration/translation',
  narrationTranslate: '/api/composer/narration/translate'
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

export function narrationVoiceLabel(voice = {}) {
  const id = one(voice && voice.id);
  const name = exact(voice && voice.name);
  if (!id && !name) return 'the selected voice';
  if (!name) return id;
  if (!id) return name;
  return `${name} (${id})`;
}

export function narrationSentenceCount(lines = []) {
  return (Array.isArray(lines) ? lines : []).filter(line => line && exact(line.text)).length;
}

export function narrationImportedText(lines = []) {
  return (Array.isArray(lines) ? lines : [])
    .map(line => exact(line && line.text))
    .filter(Boolean)
    .join(' ');
}

export function narrationPaidText(count, voice = {}) {
  const n = Math.max(0, Number(count) || 0);
  return `${n} ${n === 1 ? 'line' : 'lines'} · ${narrationVoiceLabel(voice)}`;
}

export function narrationLineId(lines = []) {
  const used = new Set((Array.isArray(lines) ? lines : []).map(line => one(line && line.id)));
  for (let index = 1; index <= 9999; index += 1) {
    const id = `l${String(index).padStart(3, '0')}`;
    if (!used.has(id)) return id;
  }
  return `l${Date.now().toString(36)}`;
}

export function narrationWordCount(text) {
  const matches = String(text ?? '').match(/[A-Za-z0-9]+(?:['\u2019-][A-Za-z0-9]+)*/g);
  return matches ? matches.length : 0;
}

export function narrationEstimateSeconds(words) {
  const count = Math.max(0, Number(words) || 0);
  return Math.round((count / 2.6) * 10) / 10;
}

export function formatNarrationClock(seconds) {
  const value = Math.max(0, Number(seconds) || 0);
  const whole = Math.floor(value);
  const minutes = Math.floor(whole / 60);
  const rest = whole % 60;
  return `${minutes}:${String(rest).padStart(2, '0')}`;
}

export function narrationRequest(values = {}) {
  const project = one(values.project);
  const lines = (Array.isArray(values.lines) ? values.lines : [])
    .map(line => {
      const item = { id: exact(line && line.id), text: exact(line && line.text) };
      const speed = Number(line && line.speed);
      if (Number.isFinite(speed) && speed >= 0.5 && speed <= 1.5) item.speed = speed;
      return item;
    })
    .filter(line => line.id && line.text);
  const voice = { id: one(values.voice && values.voice.id), name: exact(values.voice && values.voice.name) };
  const request = {
    project,
    sourceRevision: exact(values.sourceRevision),
    voice,
    noAsr: values.noAsr === true,
    confirm: { sentences: lines.length, voiceId: voice.id, voiceName: voice.name }
  };
  const onlyIds = (Array.isArray(values.onlyIds) ? values.onlyIds : []).map(exact).filter(Boolean);
  const retryIds = (Array.isArray(values.retryIds) ? values.retryIds : []).map(exact).filter(Boolean);
  if (onlyIds.length) {
    request.onlyIds = onlyIds;
    request.confirm.sentences = onlyIds.length;
  }
  if (retryIds.length) request.retryIds = retryIds;
  return request;
}

export function narrationUnfinished(lines = [], takes = []) {
  const byId = new Map((Array.isArray(takes) ? takes : []).map(take => [one(take && take.id), take]));
  return (Array.isArray(lines) ? lines : [])
    .filter(line => {
      const take = byId.get(one(line && line.id));
      return !take || !take.audio || take.status === 'failed' || !!(take.asr && take.asr.error);
    })
    .map(line => one(line && line.id))
    .filter(Boolean);
}

export function narrationFailed(lines = [], takes = []) {
  const byId = new Map((Array.isArray(takes) ? takes : []).map(take => [one(take && take.id), take]));
  return (Array.isArray(lines) ? lines : [])
    .filter(line => {
      const take = byId.get(one(line && line.id));
      return !!take && take.status === 'failed';
    })
    .map(line => one(line && line.id))
    .filter(Boolean);
}

export function narrationWordAt(words = [], time = 0) {
  const at = Number(time);
  if (!Number.isFinite(at) || !Array.isArray(words)) return -1;
  let found = -1;
  for (let index = 0; index < words.length; index += 1) {
    const word = words[index];
    const start = Number(word && word[1]);
    const end = Number(word && word[2]);
    if (!Number.isFinite(start) || !Number.isFinite(end)) continue;
    if (at >= start && at <= end + 0.04) found = index;
    if (start > at) break;
  }
  return found;
}

const TRANSLATION_LINE_ID_RE = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;

function narrationWordKey(value) {
  return String(value ?? '').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '');
}

export function narrationScriptTokens(text = '') {
  const tokens = [];
  const pattern = /[A-Za-z0-9]+(?:['\u2019-][A-Za-z0-9]+)*/g;
  const value = String(text ?? '');
  let match;
  while ((match = pattern.exec(value))) {
    tokens.push({ text: match[0], index: match.index });
  }
  return tokens;
}

export function narrationScriptAlignment(scriptText = '', words = []) {
  const script = narrationScriptTokens(scriptText).map(token => narrationWordKey(token.text));
  const heard = (Array.isArray(words) ? words : []).map(word => narrationWordKey(word && word[0]));
  const alignment = new Array(heard.length).fill(-1);
  let scriptIndex = 0;
  for (let wordIndex = 0; wordIndex < heard.length; wordIndex += 1) {
    const token = heard[wordIndex];
    if (!token) continue;
    let match = -1;
    for (let index = scriptIndex; index < script.length; index += 1) {
      if (script[index] === token) {
        match = index;
        break;
      }
    }
    if (match < 0) continue;
    alignment[wordIndex] = match;
    scriptIndex = match + 1;
  }
  return alignment;
}

export function normalizeTranslationSegments(value, lines = []) {
  const source = (Array.isArray(lines) ? lines : [])
    .map(line => ({ id: one(line && line.id), text: exact(line && line.text) }))
    .filter(line => line.id && TRANSLATION_LINE_ID_RE.test(line.id));
  const order = new Map(source.map((line, index) => [line.id, index]));
  const seen = new Set();
  const segments = [];
  for (const item of Array.isArray(value) ? value : []) {
    const id = one(item && item.id);
    const text = exact(item && item.text);
    if (!id || !text || !TRANSLATION_LINE_ID_RE.test(id) || seen.has(id)) continue;
    if (order.size && !order.has(id)) continue;
    seen.add(id);
    segments.push({ id, text, order: order.has(id) ? order.get(id) : segments.length });
  }
  segments.sort((a, b) => a.order - b.order);
  return segments.map(({ id, text }) => ({ id, text }));
}

export function narrationErrorMessage(status, error = '') {
  if (status === 0) return 'Can’t reach the local launcher. Start it and retry.';
  if (status === 401 || status === 403) return 'The local launcher rejected the narration session. Retry to get a new session.';
  if (status === 404) return error || 'The local launcher is required for narration. Start it and retry.';
  if (status === 409) return error || 'Another narration job is already running. Wait for it to finish.';
  if (status === 413) return 'This narration request is too large.';
  if (status === 415) return 'The local launcher did not accept the narration request format.';
  if (status === 503) return error || 'The video-production narration helper is unavailable.';
  if (status === 400) return error || 'The local launcher rejected the narration request.';
  return error || `Narration request failed (HTTP ${status}).`;
}

export function translationErrorMessage(error = {}) {
  const status = Number(error && error.status) || 0;
  const message = exact(error && error.message);
  if (status === 0) return 'The local launcher is required for A6 translation. Start it and retry.';
  if (status === 401 || status === 403) return 'The local launcher rejected the translation session. Retry to get a new session.';
  if (status === 404) return 'This local launcher has no A6 translation endpoint. Restart the current launcher.';
  if (status === 502 || status === 503 || status === 504) {
    return message || 'A6 translation is unavailable.';
  }
  return message || `Translation request failed (HTTP ${status}).`;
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
  const narrationUtility = byId('narration-utility');
  const narrationRecording = byId('narration-recording');
  const narrationService = byId('narration-service');
  const narrationUtilityMeta = byId('narration-utility-meta');
  const narrationUtilityState = byId('narration-utility-state');
  const narrationCompareStatus = byId('narration-compare-status');
  const narrationProject = byId('narration-project');
  const narrationVoice = byId('narration-voice');
  const narrationSource = byId('narration-source');
  const narrationSourceMeta = byId('narration-source-meta');
  const narrationSourceStatus = byId('narration-source-status');
  const narrationSourceWarning = byId('narration-source-warning');
  const narrationSave = byId('narration-save');
  const narrationSegmentsDetails = byId('narration-segments-details');
  const narrationSegmentsSummary = byId('narration-segments-summary');
  const narrationLinesBox = byId('narration-lines');
  const narrationCount = byId('narration-count');
  const narrationPaid = byId('narration-paid');
  const narrationPaidCount = byId('narration-paid-count');
  const narrationPaidNoun = byId('narration-paid-noun');
  const narrationPaidVoice = byId('narration-paid-voice');
  const narrationConfirm = byId('narration-confirm');
  const narrationNoAsr = byId('narration-no-asr');
  const narrationSubmit = byId('narration-submit');
  const narrationStop = byId('narration-stop');
  const narrationRetry = byId('narration-retry');
  const narrationJobBox = byId('narration-job');
  const narrationStatus = byId('narration-status');
  const narrationProgress = byId('narration-progress');
  const narrationLog = byId('narration-log');
  const narrationWarning = byId('narration-warning');
  const narrationRefresh = byId('narration-refresh');
  const narrationReview = byId('narration-review');
  const narrationReviewSummary = byId('narration-review-summary');
  const narrationTakesRefresh = byId('narration-takes-refresh');
  const narrationAudio = byId('narration-audio');
  const narrationAudioBar = byId('narration-audio-bar');
  const narrationAudioLabel = byId('narration-audio-label');
  const narrationTakesBox = byId('narration-takes');
  const narrationToolbarCount = byId('narration-toolbar-count');
  const narrationTranslateModel = byId('narration-translate-model');
  const narrationTranslateLanguage = byId('narration-translate-language');
  const narrationTranslate = byId('narration-translate');
  const narrationTranslateRefresh = byId('narration-translate-refresh');
  const narrationTranslateStatus = byId('narration-translate-status');
  const narrationTranslationState = byId('narration-translation-state');
  const narrationTranslationOutput = byId('narration-translation-output');
  const narrationTranslationEmpty = byId('narration-translation-empty');
  const narrationTranslationLines = byId('narration-translation-lines');
  const narrationTranslationText = byId('narration-translation-text');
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
    uid: 0,
    narration: {
      projects: [],
      projectsFailed: false,
      job: null,
      pollTimer: 0,
      project: '',
      submitting: false,
      saving: false,
      stopping: false,
      source: '',
      sourceSnapshot: '',
      sourceRevision: '',
      sourceSaved: false,
      sourceUpdatedAt: '',
      sourceLoadError: '',
      segments: [],
      takes: [],
      takesLoading: false,
      takesLoaded: false,
      takesError: '',
      currentLine: '',
      loadedLine: '',
      currentWords: [],
      activeWord: -1,
      retryMode: false,
      rowId: 0,
      translation: {
        available: false,
        checked: false,
        loading: false,
        models: [],
        model: '',
        language: 'si',
        error: '',
        busy: false,
        output: '',
        outputModel: '',
        outputModelName: '',
        outputSource: '',
        segments: [],
        alignment: '',
        warning: '',
        stale: false,
        requestId: 0
      }
    }
  };

  const WORKSPACE_KEY = 'lemo-opuscar.composer.workspace.v1';
  const workspaceTablist = byId('workspace-tablist');
  const workspaceTabs = workspaceTablist
    ? Array.from(workspaceTablist.querySelectorAll('[role="tab"]'))
    : [];

  const readWorkspaceTab = () => {
    const fallback = workspaceTabs.length ? workspaceTabs[0].id : '';
    try {
      const saved = storage ? storage.getItem(WORKSPACE_KEY) : '';
      return workspaceTabs.some(tab => tab.id === saved) ? saved : fallback;
    } catch (e) {
      return fallback;
    }
  };

  const activateWorkspace = (id, options = {}) => {
    if (!workspaceTabs.length) return;
    const selected = workspaceTabs.find(tab => tab.id === id) || workspaceTabs[0];
    for (const tab of workspaceTabs) {
      const isSelected = tab === selected;
      tab.setAttribute('aria-selected', isSelected ? 'true' : 'false');
      tab.tabIndex = isSelected ? 0 : -1;
      const panel = byId(tab.getAttribute('aria-controls'));
      if (panel) panel.hidden = !isSelected;
    }
    if (options.focus) selected.focus();
    if (options.persist !== false && storage) {
      try {
        storage.setItem(WORKSPACE_KEY, selected.id);
      } catch (e) {}
    }
    if (selected.id === 'tab-narration-tab') loadTranslationCatalog();
  };

  if (workspaceTablist) {
    workspaceTablist.addEventListener('click', event => {
      const tab = event.target && event.target.closest ? event.target.closest('[role="tab"]') : null;
      if (tab) activateWorkspace(tab.id);
    });
    workspaceTablist.addEventListener('keydown', event => {
      const tab = event.target && event.target.closest ? event.target.closest('[role="tab"]') : null;
      if (!tab) return;
      const index = workspaceTabs.indexOf(tab);
      if (index < 0) return;
      let next = -1;
      if (event.key === 'ArrowRight') next = (index + 1) % workspaceTabs.length;
      else if (event.key === 'ArrowLeft') next = (index - 1 + workspaceTabs.length) % workspaceTabs.length;
      else if (event.key === 'Home') next = 0;
      else if (event.key === 'End') next = workspaceTabs.length - 1;
      if (next < 0) return;
      event.preventDefault();
      activateWorkspace(workspaceTabs[next].id, { focus: true });
    });
  }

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
      renderNarrationVoices(voices);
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
      renderNarrationVoices([]);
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

  const setNarrationService = (kind, text) => {
    if (!narrationService) return;
    narrationService.dataset.state = kind;
    narrationService.textContent = text;
  };

  const setNarrationWarning = text => {
    if (!narrationWarning) return;
    narrationWarning.hidden = !text;
    narrationWarning.textContent = text || '';
  };

  const narrationVoiceValue = () => {
    const option = narrationVoice && narrationVoice.selectedOptions ? narrationVoice.selectedOptions[0] : null;
    if (!option || !option.value) return { id: 'clone_2698781', name: 'Aaron Ralby' };
    return { id: one(option.value), name: exact(option.dataset.name || '') };
  };

  const renderNarrationVoices = voices => {
    if (!narrationVoice) return;
    const current = one(narrationVoice.value) || 'clone_2698781';
    const options = [{ id: 'clone_2698781', name: 'Aaron Ralby', label: 'Aaron Ralby — clone_2698781' }];
    const seen = new Set(['clone_2698781']);
    for (const voice of Array.isArray(voices) ? voices : []) {
      const id = one(voice && voice.id);
      const name = exact(voice && voice.name);
      if (!id || !name || seen.has(id)) continue;
      seen.add(id);
      options.push({ id, name, label: `${name} — ${id}` });
    }
    narrationVoice.replaceChildren(...options.map(voice => {
      const option = document.createElement('option');
      option.value = voice.id;
      option.dataset.name = voice.name;
      option.textContent = voice.label;
      return option;
    }));
    narrationVoice.value = options.some(option => option.id === current) ? current : 'clone_2698781';
    if (narrationVoice.value !== current && narrationConfirm) narrationConfirm.checked = false;
    updateNarrationUi();
  };

  const narrationSourceText = () => (narrationSource ? narrationSource.value : state.narration.source);

  const narrationSourceDirty = () => narrationSourceText() !== state.narration.sourceSnapshot;

  const narrationSourceCounts = () => {
    const text = narrationSourceText();
    return { words: narrationWordCount(text), chars: String(text).length };
  };

  const setNarrationSourceWarning = text => {
    if (!narrationSourceWarning) return;
    narrationSourceWarning.hidden = !text;
    narrationSourceWarning.textContent = text || '';
  };

  const setTranslationStatus = (text, kind = '') => {
    if (!narrationTranslateStatus) return;
    narrationTranslateStatus.textContent = text;
    if (kind) narrationTranslateStatus.dataset.state = kind;
    else delete narrationTranslateStatus.dataset.state;
  };

  const translationModelLabel = id => {
    const model = state.narration.translation.models.find(item => item.id === one(id));
    return model ? model.name : one(id) || 'A6';
  };

  const resetNarrationTranslation = () => {
    const translation = state.narration.translation;
    translation.requestId += 1;
    translation.busy = false;
    translation.error = '';
    translation.output = '';
    translation.outputModel = '';
    translation.outputModelName = '';
    translation.outputSource = '';
    translation.segments = [];
    translation.alignment = '';
    translation.warning = '';
    translation.stale = false;
  };

  const renderTranslationModels = () => {
    if (!narrationTranslateModel) return;
    const translation = state.narration.translation;
    const options = translation.models.map(model => {
      const option = document.createElement('option');
      option.value = model.id;
      option.textContent = model.name;
      return option;
    });
    if (!options.length) {
      const option = document.createElement('option');
      option.value = '';
      option.textContent = translation.loading || !translation.checked ? 'Checking A6 models…' : 'A6 translation unavailable';
      options.push(option);
    }
    const selected = translation.models.some(model => model.id === translation.model)
      ? translation.model
      : (translation.models[0] ? translation.models[0].id : '');
    if (selected !== translation.model) translation.model = selected;
    narrationTranslateModel.replaceChildren(...options);
    narrationTranslateModel.value = selected;
    narrationTranslateModel.disabled = !translation.available || translation.loading || translation.busy || !translation.models.length;
  };

  const renderTranslationOutput = () => {
    const translation = state.narration.translation;
    const hasOutput = !!translation.output;
    const hasSegments = hasOutput && translation.segments.length > 0;
    if (narrationTranslationLines) {
      narrationTranslationLines.replaceChildren(...translation.segments.map(segment => {
        const line = document.createElement('li');
        line.className = 'cp-narration-translation-line';
        line.dataset.lineId = segment.id;
        line.dataset.translationLineId = segment.id;
        line.lang = 'si';
        line.textContent = segment.text;
        return line;
      }));
      narrationTranslationLines.hidden = !hasSegments;
    }
    if (narrationTranslationText) {
      narrationTranslationText.textContent = hasSegments ? '' : translation.output;
      narrationTranslationText.hidden = !hasOutput || hasSegments;
    }
    if (narrationTranslationEmpty) {
      narrationTranslationEmpty.hidden = hasOutput;
      if (!hasOutput) {
        narrationTranslationEmpty.textContent = translation.busy
          ? 'Translating the English source into Sinhala…'
          : !translation.available && !translation.loading
            ? 'A6 translation is unavailable. Check the local launcher and refresh models.'
            : 'No translation yet. Use Translate in the toolbar to preview Sinhala here. View only; session only; not saved.';
      }
    }
    if (narrationTranslationOutput) {
      narrationTranslationOutput.dataset.empty = hasOutput ? 'false' : 'true';
      narrationTranslationOutput.dataset.alignment = translation.alignment || 'none';
      narrationTranslationOutput.dataset.stale = translation.stale ? 'true' : 'false';
      narrationTranslationOutput.setAttribute('aria-busy', translation.busy ? 'true' : 'false');
    }
    if (narrationTranslationState) {
      let text = 'Not translated yet.';
      let kind = '';
      if (translation.busy) {
        text = 'Translating…';
        kind = 'dirty';
      } else if (translation.output) {
        text = translation.stale
          ? 'Source changed. Translate again.'
          : `Translated with ${translation.outputModelName}.${translation.warning ? ` ${translation.warning}` : ''}`;
        kind = translation.stale ? 'dirty' : 'saved';
      } else if (!translation.available && !translation.loading) {
        text = 'A6 translation unavailable.';
        kind = 'error';
      }
      narrationTranslationState.textContent = text;
      if (kind) narrationTranslationState.dataset.state = kind;
      else delete narrationTranslationState.dataset.state;
    }
  };

  const updateTranslationUi = () => {
    const translation = state.narration.translation;
    renderTranslationModels();
    if (narrationTranslateLanguage) narrationTranslateLanguage.disabled = !translation.available || translation.loading || translation.busy;
    if (narrationTranslate) {
      const sourcePresent = !!narrationSourceText().trim();
      narrationTranslate.disabled = !translation.available || translation.loading || translation.busy || !sourcePresent || !translation.model;
      narrationTranslate.textContent = translation.busy ? 'Translating…' : 'Translate';
    }
    if (narrationTranslateRefresh) {
      narrationTranslateRefresh.disabled = translation.loading || translation.busy;
    }
    const wasStale = translation.stale;
    if (translation.output && translation.outputSource !== narrationSourceText()) {
      translation.stale = true;
    } else if (translation.output) {
      translation.stale = false;
    }
    if (wasStale !== translation.stale) renderNarrationTakes();
    let statusText = '';
    let kind = '';
    if (translation.loading) {
      statusText = 'Checking A6 translation…';
    } else if (translation.busy) {
      statusText = `Translating to Sinhala with ${translationModelLabel(translation.model)}…`;
    } else if (!translation.checked) {
      statusText = 'Checking A6 translation…';
    } else if (!translation.available) {
      statusText = translation.error || 'A6 translation is unavailable.';
      kind = 'error';
    } else if (!narrationSourceText().trim()) {
      statusText = 'Write or load the English source, then translate.';
    } else if (translation.stale) {
      statusText = 'Source changed after this translation. Translate again.';
      kind = 'dirty';
    } else if (translation.output) {
      statusText = `Translated with ${translation.outputModelName}. Session only; not saved.`;
      kind = 'ready';
    } else {
      statusText = `Ready with ${translationModelLabel(translation.model)}. Translation stays in this browser session.`;
    }
    setTranslationStatus(statusText, kind);
    if (narrationUtilityState) {
      let utilityText = 'Checking A6…';
      let utilityKind = '';
      if (!translation.loading && !translation.checked) {
        utilityText = 'Checking A6…';
      } else if (translation.loading) {
        utilityText = 'Checking A6…';
      } else if (!translation.available) {
        utilityText = 'A6 unavailable';
        utilityKind = 'error';
      } else if (translation.busy) {
        utilityText = 'Translating…';
        utilityKind = 'dirty';
      } else if (translation.stale) {
        utilityText = 'Translation stale';
        utilityKind = 'dirty';
      } else if (translation.output) {
        utilityText = 'Translated';
        utilityKind = 'ready';
      } else {
        utilityText = 'A6 ready';
      }
      narrationUtilityState.textContent = utilityText;
      if (utilityKind) narrationUtilityState.dataset.state = utilityKind;
      else delete narrationUtilityState.dataset.state;
    }
    renderTranslationOutput();
  };

  const loadTranslationCatalog = async (force = false) => {
    const translation = state.narration.translation;
    if (translation.loading) return;
    if (translation.checked && !force) {
      updateTranslationUi();
      return;
    }
    translation.loading = true;
    translation.error = '';
    updateTranslationUi();
    try {
      const path = force ? `${API.narrationTranslation}?refresh=1` : API.narrationTranslation;
      const data = await getJson(path);
      const models = (Array.isArray(data && data.models) ? data.models : [])
        .map(model => ({
          id: one(model && model.id),
          name: exact(model && model.name) || one(model && model.id)
        }))
        .filter(model => model.id);
      translation.models = models;
      translation.available = !!(data && data.available === true && models.length);
      translation.error = translation.available
        ? ''
        : exact(data && data.error) || 'A6 translation is unavailable.';
      const wanted = exact(data && data.defaultModel);
      translation.model = models.some(model => model.id === wanted)
        ? wanted
        : (models[0] ? models[0].id : '');
      translation.language = 'si';
      translation.checked = true;
    } catch (e) {
      translation.models = [];
      translation.available = false;
      translation.model = '';
      translation.error = translationErrorMessage(e);
      translation.checked = true;
    } finally {
      translation.loading = false;
      updateTranslationUi();
    }
  };

  const translateNarrationSource = async () => {
    const translation = state.narration.translation;
    if (translation.busy || !translation.available) return;
    const text = narrationSourceText();
    const model = one(narrationTranslateModel && narrationTranslateModel.value) || translation.model;
    if (!text.trim()) {
      setTranslationStatus('Write or load the English source first.', 'error');
      if (narrationSource) narrationSource.focus();
      return;
    }
    if (!model) {
      setTranslationStatus('Choose an A6 translation model.', 'error');
      return;
    }
    const project = state.narration.project;
    const requestId = ++translation.requestId;
    translation.model = model;
    translation.busy = true;
    translation.error = '';
    translation.output = '';
    translation.outputModel = '';
    translation.outputModelName = '';
    translation.outputSource = '';
    translation.segments = [];
    translation.alignment = '';
    translation.warning = '';
    translation.stale = false;
    updateTranslationUi();
    renderNarrationTakes();
    try {
      const lines = (state.narration.segments || [])
        .map(line => ({ id: one(line && line.id), text: exact(line && line.text) }))
        .filter(line => line.id && line.text);
      const payload = { text, model, language: 'si' };
      if (lines.length) payload.lines = lines;
      const data = await postNarration(API.narrationTranslate, payload);
      if (requestId !== translation.requestId || state.narration.project !== project) return;
      const output = exact(data && data.translation);
      if (!output) {
        throw new ApiError('A6 returned an empty translation.', { status: 200, reachable: true });
      }
      const segments = normalizeTranslationSegments(data && data.segments, state.narration.segments);
      translation.output = output;
      translation.outputModel = one(data.model) || model;
      translation.outputModelName = exact(data.modelName) || translationModelLabel(model);
      translation.outputSource = text;
      translation.segments = segments;
      translation.alignment = one(data && data.alignment) || (segments.length ? 'line' : 'none');
      translation.warning = exact(data && data.alignmentWarning);
      translation.stale = narrationSourceText() !== text;
    } catch (e) {
      if (requestId !== translation.requestId || state.narration.project !== project) return;
      translation.error = translationErrorMessage(e);
      translation.segments = [];
      translation.alignment = '';
      translation.warning = '';
    } finally {
      if (requestId === translation.requestId && state.narration.project === project) {
        translation.busy = false;
        updateTranslationUi();
        renderNarrationTakes();
      }
    }
  };

  const renderNarrationSegments = () => {
    if (!narrationLinesBox) return;
    const segments = Array.isArray(state.narration.segments) ? state.narration.segments : [];
    narrationLinesBox.replaceChildren(...segments.map((line, index) => {
      const row = document.createElement('li');
      row.className = 'cp-narration-line';
      row.dataset.lineId = one(line && line.id);
      const id = document.createElement('span');
      id.className = 'cp-narration-line-id';
      id.textContent = `${index + 1}`.padStart(2, '0');
      const text = document.createElement('p');
      text.className = 'cp-narration-line-text';
      text.textContent = exact(line && line.text);
      row.append(id, text);
      return row;
    }));
  };

  const narrationUnfinishedIds = () => narrationUnfinished(state.narration.segments, state.narration.takes);

  const narrationFailedIds = () => narrationFailed(state.narration.segments, state.narration.takes);

  const updateNarrationUi = (options = {}) => {
    if (options.resetConfirm && narrationConfirm) narrationConfirm.checked = false;
    const sourceText = narrationSourceText();
    const dirty = narrationSourceDirty();
    const count = Array.isArray(state.narration.segments) ? state.narration.segments.length : 0;
    const words = (state.narration.segments || []).reduce((total, line) => total + narrationWordCount(line && line.text), 0);
    const counts = narrationSourceCounts();
    const voice = narrationVoiceValue();
    const project = narrationProject ? one(narrationProject.value) : '';
    const job = state.narration.job;
    const running = !!(job && ['queued', 'running', 'orphaned'].includes(job.status));
    const loadingProject = !!(narrationProject && narrationProject.dataset.loading === '1');
    const busy = running || state.narration.submitting || state.narration.saving || loadingProject;
    const unfinished = narrationUnfinishedIds();
    if (state.narration.retryMode && !unfinished.length) state.narration.retryMode = false;
    const retryMode = !!state.narration.retryMode && unfinished.length > 0;
    if (narrationSourceMeta) {
      narrationSourceMeta.textContent = `${counts.words} ${counts.words === 1 ? 'word' : 'words'} · ${counts.chars} ${counts.chars === 1 ? 'character' : 'characters'}`;
    }
    if (narrationSourceStatus) {
      let text = 'No source saved.';
      let kind = '';
      if (state.narration.saving) {
        text = 'Saving…';
        kind = 'dirty';
      } else if (state.narration.sourceLoadError && !sourceText.trim()) {
        text = state.narration.sourceLoadError;
        kind = 'error';
      } else if (state.narration.sourceRevision) {
        if (dirty) {
          text = 'Unsaved changes. Save before recording.';
          kind = 'dirty';
        } else if (state.narration.sourceSaved) {
          text = 'Saved.';
          kind = 'saved';
        } else {
          text = 'Imported preview. Save before recording.';
          kind = 'dirty';
        }
      } else if (sourceText.trim()) {
        text = 'Not saved yet.';
        kind = 'dirty';
      }
      narrationSourceStatus.textContent = text;
      narrationSourceStatus.dataset.state = kind;
    }
    if (narrationSegmentsDetails) narrationSegmentsDetails.hidden = count === 0;
    const lineSummary = count
      ? `${count} ${count === 1 ? 'line' : 'lines'} · ${words} ${words === 1 ? 'word' : 'words'} · ~${formatNarrationClock(narrationEstimateSeconds(words))}`
      : loadingProject ? 'Loading lines…' : 'No saved lines yet';
    if (narrationToolbarCount) narrationToolbarCount.textContent = lineSummary;
    if (narrationUtilityMeta) {
      narrationUtilityMeta.textContent = `${project || 'No project selected'} · ${narrationVoiceLabel(voice)}`;
    }
    if (narrationCompareStatus) {
      narrationCompareStatus.textContent = count
        ? `${count} ${count === 1 ? 'line' : 'lines'} · ~${formatNarrationClock(narrationEstimateSeconds(words))}`
        : lineSummary;
    }
    if (narrationSegmentsSummary) {
      narrationSegmentsSummary.textContent = `${lineSummary}${dirty ? ' · source changed' : ''}`;
    }
    if (narrationCount) {
      let text = '';
      if (dirty) text = 'Save changes to resegment before recording.';
      else if (!state.narration.sourceRevision) text = 'Save the source to see lines.';
      else if (!state.narration.sourceSaved) text = `${count} imported ${count === 1 ? 'line' : 'lines'}; save the source before recording.`;
      else if (!count) text = 'The saved source has no lines.';
      else text = `${count} saved ${count === 1 ? 'line' : 'lines'} ready; about ${formatNarrationClock(narrationEstimateSeconds(words))} of speech.`;
      if (narrationCount.textContent !== text) narrationCount.textContent = text;
    }
    if (narrationSave) {
      narrationSave.disabled = !project || state.narration.saving || running || state.narration.submitting || (!dirty && !!state.narration.sourceRevision && state.narration.sourceSaved);
      narrationSave.textContent = state.narration.saving ? 'Saving…' : 'Save source';
    }
    if (narrationSource) narrationSource.disabled = busy;
    if (narrationPaidCount) narrationPaidCount.textContent = String(retryMode ? unfinished.length : count);
    if (narrationPaidNoun) narrationPaidNoun.textContent = (retryMode ? unfinished.length : count) === 1 ? 'request' : 'requests';
    if (narrationPaidVoice) narrationPaidVoice.textContent = narrationVoiceLabel(voice);
    if (narrationPaid) {
      let text = '';
      if (!project) text = 'Choose a video project.';
      else if (dirty) text = 'Save your English source before recording.';
      else if (!state.narration.sourceRevision || !state.narration.sourceSaved) text = 'Save the English source before recording.';
      else if (retryMode) {
        const n = unfinished.length;
        text = `Ready to retry ${n} selected ${n === 1 ? 'line' : 'lines'}; completed takes are reused and at most ${n} paid ${n === 1 ? 'request is' : 'requests are'} approved.`;
      }
      else if (!count) text = 'The saved source has no lines.';
      else text = `Ready to submit ${narrationPaidText(count, voice)}.`;
      if (narrationPaid.textContent !== text) narrationPaid.textContent = text;
    }
    if (narrationSubmit) {
      const allowed = !!project && !!state.narration.sourceRevision && state.narration.sourceSaved && !dirty && (retryMode ? unfinished.length > 0 : count > 0) && !!narrationConfirm && narrationConfirm.checked && !busy;
      narrationSubmit.disabled = !allowed;
      narrationSubmit.textContent = retryMode
        ? `Retry ${unfinished.length} unfinished`
        : 'Generate narration';
    }
    if (narrationStop) {
      const canStop = running && !!job && job.cancellable !== false;
      narrationStop.hidden = !canStop;
      narrationStop.disabled = !canStop || state.narration.stopping || !!(job && job.stopRequested);
      narrationStop.textContent = job && job.stopRequested ? 'Stopping after this line…' : 'Stop after current line';
    }
    if (narrationRetry) {
      narrationRetry.hidden = !unfinished.length || running || busy || !state.narration.sourceRevision || !state.narration.sourceSaved;
      narrationRetry.disabled = running || busy;
      narrationRetry.textContent = retryMode ? 'Cancel retry' : `Retry unfinished (${unfinished.length})`;
    }
    if (narrationReview) {
      narrationReview.hidden = !state.narration.takes.length;
    }
    if (narrationAudioBar) {
      narrationAudioBar.hidden = !state.narration.takes.some(take => take.audio);
    }
    if (narrationNoAsr) narrationNoAsr.disabled = busy;
    if (narrationConfirm) narrationConfirm.disabled = busy;
    if (narrationVoice) narrationVoice.disabled = busy;
    if (narrationRefresh) {
      narrationRefresh.disabled = busy || state.narration.takesLoading || !!(narrationProject && narrationProject.dataset.loading === '1');
    }
    if (narrationTakesRefresh) narrationTakesRefresh.disabled = state.narration.takesLoading;
    if (narrationProject) {
      narrationProject.disabled = busy || state.narration.projectsFailed || narrationProject.dataset.loading === '1';
    }
    updateTranslationUi();
  };

  const stopNarrationPolling = () => {
    if (!state.narration.pollTimer) return;
    window.clearTimeout(state.narration.pollTimer);
    state.narration.pollTimer = 0;
  };

  const applyNarrationJob = job => {
    const previous = state.narration.job;
    const value = job && typeof job === 'object' ? job : null;
    state.narration.job = value;
    const status = value ? one(value.status) : 'idle';
    const total = value ? Number(value.sentenceCount) || 0 : 0;
    const done = value ? Number(value.processed) || 0 : 0;
    const failed = value ? Number(value.failed) || 0 : 0;
    let text = '';
    let kind = 'idle';
    if (status === 'queued') {
      text = 'Queued. The local helper starts one line at a time.';
      kind = 'loading';
    } else if (status === 'running') {
      text = value && value.stopRequested
        ? `Stopping after the current line: ${done} of ${total} lines reported.`
        : `Running: ${done} of ${total} lines reported, one at a time.`;
      kind = 'loading';
    } else if (status === 'completed') {
      text = `Completed ${done} of ${total} lines. Review the audio and transcript below.`;
      kind = 'ok';
    } else if (status === 'stopped') {
      text = `Stopped after ${done} of ${total} lines. Completed takes are saved; resume only the unfinished lines.`;
      kind = 'ok';
    } else if (status === 'failed') {
      text = `Failed${value && value.error ? `: ${value.error}` : '.'}${failed ? ` ${failed} line${failed === 1 ? '' : 's'} failed.` : ''}`;
      kind = 'error';
    } else if (status === 'interrupted') {
      text = (value && value.error) || 'Interrupted: the launcher restarted before this job finished.';
      kind = 'error';
    } else if (status === 'orphaned') {
      text = (value && value.error) || 'A narration process from an earlier launcher session is still running.';
      kind = 'error';
    } else if (status === 'unknown') {
      text = (value && value.error) || 'Narration status is unavailable.';
      kind = 'error';
    }
    if (narrationStatus) {
      narrationStatus.textContent = text;
      narrationStatus.dataset.state = kind;
    }
    if (narrationJobBox) narrationJobBox.hidden = !status || status === 'idle';
    if (narrationRecording && ['queued', 'running', 'orphaned', 'failed'].includes(status)) {
      narrationRecording.open = true;
    }
    if (narrationProgress) {
      const visible = ['queued', 'running', 'completed', 'failed', 'stopped', 'interrupted', 'orphaned'].includes(status);
      narrationProgress.hidden = !visible || total <= 0;
      narrationProgress.max = Math.max(1, total);
      narrationProgress.value = Math.min(done, Math.max(1, total));
      narrationProgress.setAttribute('aria-valuetext', `${done} of ${total} lines reported`);
    }
    if (narrationLog) {
      const log = value && Array.isArray(value.logTail) ? value.logTail : [];
      narrationLog.hidden = !log.length;
      narrationLog.textContent = log.map(line => String(line).replace(/\t/g, '  ')).join('\n');
    }
    updateNarrationUi();
    if (status === 'queued' || status === 'running' || status === 'orphaned') {
      scheduleNarrationPoll();
    } else {
      stopNarrationPolling();
      if (status !== 'idle' && status !== 'unknown' && previous !== value) {
        loadNarrationTakes();
      }
    }
  };

  const scheduleNarrationPoll = () => {
    stopNarrationPolling();
    if (!state.narration.project) return;
    state.narration.pollTimer = window.setTimeout(pollNarration, 2500);
  };

  const pollNarration = async () => {
    state.narration.pollTimer = 0;
    const project = state.narration.project;
    if (!project) return;
    try {
      const job = await getJson(`${API.narrationStatus}?project=${encodeURIComponent(project)}`);
      if (state.narration.project !== project) return;
      applyNarrationJob(job);
    } catch (e) {
      if (state.narration.project !== project) return;
      setNarrationWarning(narrationErrorMessage(e && e.status, e && e.message));
      if (state.narration.job && ['queued', 'running', 'orphaned'].includes(state.narration.job.status)) {
        scheduleNarrationPoll();
      }
    }
  };

  const normalizeNarrationTakes = lines => (Array.isArray(lines) ? lines : [])
    .map(line => {
      const id = one(line && line.id);
      if (!id) return null;
      const asr = line && line.asr && typeof line.asr === 'object' ? line.asr : null;
      const words = asr && Array.isArray(asr.words)
        ? asr.words.filter(word => Array.isArray(word) && word.length >= 3 && exact(word[0]) && Number.isFinite(Number(word[1])) && Number.isFinite(Number(word[2])))
          .map(word => [exact(word[0]), Number(word[1]), Number(word[2])])
        : [];
      return {
        id,
        text: exact(line && line.text),
        duration: Number.isFinite(Number(line && line.duration)) ? Number(line.duration) : null,
        audio: !!(line && line.audio),
        status: line && line.status ? exact(line.status) : '',
        error: exact(line && line.error),
        asr: asr ? {
          transcript: exact(asr.transcript),
          words,
          match: typeof asr.match === 'boolean' ? asr.match : null,
          why: exact(asr.why),
          error: exact(asr.error)
        } : null
      };
    })
    .filter(Boolean);

  const translationSegmentForTake = takeId => {
    const translation = state.narration.translation;
    if (!translation.output || translation.stale || !translation.segments.length) return null;
    return translation.segments.find(segment => segment.id === takeId) || null;
  };

  const translationEmptyText = () => {
    const translation = state.narration.translation;
    if (translation.busy) return 'Translating Sinhala…';
    if (translation.stale) return 'Translation is out of date. Translate again to compare.';
    if (!translation.output) {
      if (translation.error) return translation.error;
      return !translation.checked || translation.available
        ? 'No Sinhala translation yet. Use Translate to compare this line.'
        : 'A6 translation is unavailable.';
    }
    if (!translation.segments.length) {
      return 'Line-by-line Sinhala alignment is unavailable for this translation.';
    }
    return 'No matching Sinhala line for this take. Translate again after saving the source.';
  };

  const appendScriptWords = (container, text) => {
    const value = exact(text);
    const tokens = narrationScriptTokens(value);
    if (!tokens.length) {
      container.textContent = value;
      return;
    }
    let cursor = 0;
    tokens.forEach((token, index) => {
      if (token.index > cursor) {
        container.appendChild(document.createTextNode(value.slice(cursor, token.index)));
      }
      const span = document.createElement('span');
      span.className = 'cp-word cp-script-word';
      span.dataset.scriptIndex = String(index);
      span.dataset.scriptWord = token.text.toLowerCase();
      span.textContent = token.text;
      container.appendChild(span);
      cursor = token.index + token.text.length;
    });
    if (cursor < value.length) {
      container.appendChild(document.createTextNode(value.slice(cursor)));
    }
  };

  const renderNarrationTakes = () => {
    if (!narrationTakesBox) return;
    state.narration.activeWord = -1;
    const takes = state.narration.takes;
    narrationTakesBox.replaceChildren(...takes.map((take, takeIndex) => {
      const row = document.createElement('li');
      row.className = 'cp-take';
      row.dataset.takeId = take.id;
      if (state.narration.currentLine === take.id) row.dataset.current = '1';
      const head = document.createElement('div');
      head.className = 'cp-take-head';
      const index = document.createElement('span');
      index.className = 'cp-take-index';
      index.textContent = `${takeIndex + 1}`.padStart(2, '0');
      const play = document.createElement('button');
      play.type = 'button';
      play.className = 'cp-take-play';
      play.dataset.playTake = take.id;
      play.textContent = state.narration.currentLine === take.id ? 'Playing' : 'Play';
      play.disabled = !take.audio;
      play.setAttribute('aria-label', `Play line ${takeIndex + 1}: ${take.text.slice(0, 80)}`);
      const meta = document.createElement('span');
      meta.className = 'cp-take-meta';
      meta.textContent = take.duration == null ? 'No duration' : `${take.duration.toFixed(2)} s`;
      const badge = document.createElement('span');
      badge.className = 'cp-take-badge';
      let badgeText = 'No transcript';
      let badgeState = '';
      if (take.status === 'failed') {
        badgeText = 'Failed';
        badgeState = 'error';
      } else if (!take.audio) {
        badgeText = 'No audio';
        badgeState = 'error';
      } else if (take.asr && take.asr.error) {
        badgeText = 'Transcript failed';
        badgeState = 'error';
      } else if (take.asr && take.asr.match === false) {
        badgeText = 'Check wording';
        badgeState = 'warn';
      } else if (take.asr && take.asr.match === true) {
        badgeText = 'Matches script';
        badgeState = 'ok';
      } else if (take.asr && take.asr.transcript) {
        badgeText = 'Transcript';
      } else if (!take.asr) {
        badgeText = 'No transcript';
      }
      badge.textContent = badgeText;
      if (badgeState) badge.dataset.state = badgeState;
      head.append(index, play, meta, badge);
      const grid = document.createElement('div');
      grid.className = 'cp-take-grid';
      const script = document.createElement('div');
      script.className = 'cp-take-script';
      const scriptLabel = document.createElement('span');
      scriptLabel.className = 'cp-take-label';
      scriptLabel.textContent = 'English script';
      const scriptText = document.createElement('p');
      scriptText.className = 'cp-take-script-words';
      appendScriptWords(scriptText, take.text);
      script.append(scriptLabel, scriptText);
      const sinhala = document.createElement('div');
      sinhala.className = 'cp-take-sinhala';
      const sinhalaLabel = document.createElement('span');
      sinhalaLabel.className = 'cp-take-label';
      sinhalaLabel.textContent = 'Sinhala translation';
      const segment = translationSegmentForTake(take.id);
      if (segment) {
        const lineWrap = document.createElement('p');
        lineWrap.className = 'cp-take-sinhala-text';
        const line = document.createElement('span');
        line.className = 'cp-take-translation-line';
        line.lang = 'si';
        line.dataset.translationLineId = segment.id;
        line.dataset.lineId = segment.id;
        line.textContent = segment.text;
        lineWrap.appendChild(line);
        sinhala.append(sinhalaLabel, lineWrap);
      } else {
        const empty = document.createElement('span');
        empty.className = 'cp-take-empty';
        empty.textContent = translationEmptyText();
        sinhala.append(sinhalaLabel, empty);
      }
      const heard = document.createElement('div');
      heard.className = 'cp-take-heard';
      const heardLabel = document.createElement('span');
      heardLabel.className = 'cp-take-label';
      heardLabel.textContent = 'Local transcript';
      heard.appendChild(heardLabel);
      if (take.asr && take.asr.words.length) {
        take.asr.words.forEach((word, index) => {
          const span = document.createElement('span');
          span.className = 'cp-word';
          span.dataset.wordIndex = String(index);
          span.textContent = `${word[0]} `;
          heard.appendChild(span);
        });
      } else if (take.asr && take.asr.transcript) {
        heard.appendChild(document.createTextNode(take.asr.transcript));
      } else {
        const empty = document.createElement('span');
        empty.className = 'cp-take-empty';
        if (take.error) empty.textContent = `Generation failed: ${take.error}`;
        else if (take.asr && take.asr.error) empty.textContent = `Transcript failed: ${take.asr.error}`;
        else if (take.audio) empty.textContent = 'No local transcript (--no-asr).';
        else empty.textContent = 'Generate this line to hear it.';
        heard.appendChild(empty);
      }
      grid.append(script, sinhala);
      row.append(head, grid, heard);
      return row;
    }));
  };

  const updateNarrationTakeState = () => {
    if (!narrationTakesBox) return;
    narrationTakesBox.querySelectorAll('[data-take-id]').forEach(row => {
      const id = row.dataset.takeId;
      if (id === state.narration.currentLine) row.dataset.current = '1';
      else delete row.dataset.current;
      const button = row.querySelector('[data-play-take]');
      if (button) button.textContent = id === state.narration.currentLine ? 'Playing' : 'Play';
    });
  };

  const clearNarrationWordHighlight = () => {
    state.narration.activeWord = -1;
    if (!narrationTakesBox) return;
    narrationTakesBox.querySelectorAll('.is-active').forEach(element => {
      element.classList.remove('is-active');
    });
  };

  const clearNarrationAudio = () => {
    state.narration.currentLine = '';
    state.narration.loadedLine = '';
    state.narration.currentWords = [];
    clearNarrationWordHighlight();
    if (narrationAudio) {
      try { narrationAudio.pause(); } catch (e) {}
      narrationAudio.removeAttribute('src');
      narrationAudio.hidden = true;
      try { narrationAudio.load(); } catch (e) {}
    }
    if (narrationAudioLabel) {
      narrationAudioLabel.textContent = state.narration.takes.some(take => take.audio)
        ? 'Choose a line to play.'
        : 'No audio takes yet.';
    }
    updateNarrationTakeState();
  };

  const playNarrationTake = async id => {
    const take = state.narration.takes.find(item => item.id === id);
    if (!take || !take.audio || !narrationAudio) return;
    state.narration.currentLine = take.id;
    state.narration.loadedLine = take.id;
    state.narration.currentWords = take.asr && Array.isArray(take.asr.words) ? take.asr.words : [];
    clearNarrationWordHighlight();
    const project = state.narration.project;
    const position = state.narration.takes.findIndex(item => item.id === take.id) + 1;
    narrationAudio.hidden = false;
    narrationAudio.src = `${API.narrationAudio}?project=${encodeURIComponent(project)}&id=${encodeURIComponent(take.id)}`;
    if (narrationAudioLabel) narrationAudioLabel.textContent = `Playing line ${position} · ${narrationVoiceLabel(narrationVoiceValue())}`;
    updateNarrationTakeState();
    try {
      await narrationAudio.play();
    } catch (e) {
      state.narration.currentLine = '';
      state.narration.currentWords = [];
      updateNarrationTakeState();
      if (narrationAudioLabel) narrationAudioLabel.textContent = `Could not play line ${position}. Check the take and retry.`;
    }
  };

  const highlightNarrationAudio = () => {
    if (!narrationTakesBox || !narrationAudio || !state.narration.currentLine) return;
    const row = Array.from(narrationTakesBox.querySelectorAll('[data-take-id]'))
      .find(item => item.dataset.takeId === state.narration.currentLine);
    if (!row) return;
    const index = narrationWordAt(state.narration.currentWords, narrationAudio.currentTime);
    if (index === state.narration.activeWord) return;
    state.narration.activeWord = index;
    row.querySelectorAll('[data-word-index]').forEach(word => {
      word.classList.toggle('is-active', Number(word.dataset.wordIndex) === index);
    });
    const take = state.narration.takes.find(item => item.id === state.narration.currentLine);
    const alignment = take
      ? narrationScriptAlignment(
        take.text,
        take.asr && Array.isArray(take.asr.words) ? take.asr.words : []
      )
      : [];
    const scriptIndex = index >= 0 && index < alignment.length ? alignment[index] : -1;
    row.querySelectorAll('[data-script-index]').forEach(word => {
      word.classList.toggle('is-active', Number(word.dataset.scriptIndex) === scriptIndex);
    });
    const line = row.querySelector('[data-translation-line-id]');
    if (line) line.classList.toggle('is-active', index >= 0);
  };

  const loadNarrationTakes = async () => {
    const project = state.narration.project;
    if (!project) {
      state.narration.takes = [];
      state.narration.takesLoaded = false;
      renderNarrationTakes();
      return;
    }
    state.narration.takesLoading = true;
    try {
      const data = await getJson(`${API.narrationTakes}?project=${encodeURIComponent(project)}`);
      if (state.narration.project !== project) return;
      state.narration.takes = normalizeNarrationTakes(data && data.lines)
        .filter(take => take.audio || take.status || take.asr || take.error);
      state.narration.takesLoaded = true;
      if (state.narration.currentLine && !state.narration.takes.some(take => take.id === state.narration.currentLine && take.audio)) {
        clearNarrationAudio();
      }
      renderNarrationTakes();
      updateNarrationTakeState();
      if (state.narration.takesError) {
        state.narration.takesError = '';
        setNarrationWarning('');
      }
      if (!state.narration.currentLine) {
        const playable = state.narration.takes.filter(take => take.audio);
        if (playable.length && narrationAudio) {
          const chosen = playable.find(take => take.id === state.narration.loadedLine) || playable[0];
          const position = state.narration.takes.findIndex(take => take.id === chosen.id) + 1;
          state.narration.loadedLine = chosen.id;
          state.narration.currentWords = chosen.asr && Array.isArray(chosen.asr.words) ? chosen.asr.words : [];
          narrationAudio.hidden = false;
          narrationAudio.src = `${API.narrationAudio}?project=${encodeURIComponent(project)}&id=${encodeURIComponent(chosen.id)}`;
          narrationAudio.load();
          if (narrationAudioLabel) narrationAudioLabel.textContent = `Line ${position} ready. Press play or choose a line.`;
        } else {
          state.narration.loadedLine = '';
          if (narrationAudio) narrationAudio.hidden = true;
          if (narrationAudioLabel) narrationAudioLabel.textContent = 'No audio takes yet.';
        }
      }
      if (narrationReviewSummary) {
        const playable = state.narration.takes.filter(take => take.audio).length;
        const transcripts = state.narration.takes.filter(take => take.asr && take.asr.transcript).length;
        const attention = state.narration.takes.filter(take => !take.audio || take.status === 'failed' || (take.asr && (take.asr.match === false || take.asr.error))).length;
        const count = state.narration.takes.length;
        narrationReviewSummary.textContent = count
          ? `${count} ${count === 1 ? 'line' : 'lines'} · ${playable} playable · ${transcripts} transcribed${attention ? ` · ${attention} ${attention === 1 ? 'needs' : 'need'} attention` : ''}.`
          : 'No takes yet.';
      }
    } catch (e) {
      if (state.narration.project !== project) return;
      state.narration.takes = [];
      state.narration.takesLoaded = false;
      state.narration.takesError = narrationErrorMessage(e && e.status, e && e.message);
      renderNarrationTakes();
      setNarrationWarning(state.narration.takesError);
      if (narrationReviewSummary) narrationReviewSummary.textContent = narrationErrorMessage(e && e.status, e && e.message);
    } finally {
      state.narration.takesLoading = false;
      updateNarrationUi();
    }
  };

  const loadNarrationProject = async slug => {
    const project = one(slug);
    state.narration.project = project;
    stopNarrationPolling();
    state.narration.job = null;
    state.narration.retryMode = false;
    state.narration.takes = [];
    state.narration.takesLoading = false;
    state.narration.takesLoaded = false;
    state.narration.takesError = '';
    if (narrationConfirm) narrationConfirm.checked = false;
    setNarrationWarning('');
    setNarrationSourceWarning('');
    if (narrationSource) narrationSource.value = '';
    state.narration.source = '';
    state.narration.sourceSnapshot = '';
    state.narration.sourceRevision = '';
    state.narration.sourceSaved = false;
    state.narration.sourceUpdatedAt = '';
    state.narration.sourceLoadError = '';
    state.narration.segments = [];
    resetNarrationTranslation();
    clearNarrationAudio();
    if (narrationLinesBox) narrationLinesBox.replaceChildren();
    if (!project) {
      if (narrationSource) narrationSource.value = '';
      state.narration.source = '';
      state.narration.sourceSnapshot = '';
      state.narration.sourceRevision = '';
      state.narration.sourceSaved = false;
      state.narration.sourceUpdatedAt = '';
      state.narration.segments = [];
      if (narrationJobBox) narrationJobBox.hidden = true;
      if (narrationStatus) narrationStatus.textContent = '';
      if (narrationLog) {
        narrationLog.hidden = true;
        narrationLog.textContent = '';
      }
      if (narrationProgress) narrationProgress.hidden = true;
      renderNarrationSegments();
      updateNarrationUi();
      return;
    }
    if (narrationProject) narrationProject.dataset.loading = '1';
    updateNarrationUi();
    try {
      const data = await getJson(`${API.narration}?project=${encodeURIComponent(project)}`);
      if (state.narration.project !== project) return;
      const source = data && data.source && typeof data.source === 'object' ? data.source : null;
      const serverLines = Array.isArray(data && data.lines) ? data.lines : [];
      if (source) {
        const text = String(source.text ?? '');
        if (narrationSource) narrationSource.value = text;
        state.narration.source = text;
        state.narration.sourceSnapshot = text;
        state.narration.sourceRevision = exact(source.revision);
        state.narration.sourceSaved = source.saved === true;
        state.narration.sourceUpdatedAt = exact(source.updatedAt);
        state.narration.segments = serverLines.length
          ? serverLines
          : (Array.isArray(source.lines) ? source.lines : []);
        if (!state.narration.sourceSaved) {
          setNarrationSourceWarning('Existing narration lines were imported. Save the source before recording.');
        }
      } else {
        const imported = narrationImportedText(serverLines);
        if (narrationSource) narrationSource.value = imported;
        state.narration.source = imported;
        state.narration.sourceSnapshot = imported;
        state.narration.sourceRevision = imported ? 'legacy-import' : '';
        state.narration.sourceSaved = false;
        state.narration.sourceUpdatedAt = '';
        state.narration.segments = imported ? serverLines : [];
        if (imported) {
          setNarrationSourceWarning('Existing narration lines were imported. Save the source before recording.');
        }
      }
      renderNarrationSegments();
      const status = data && data.status && typeof data.status === 'object' ? data.status : { status: 'idle' };
      applyNarrationJob(status);
      if (!source && !state.narration.source.trim()) {
        setNarrationWarning('No source saved. Write the English narration source and save it before recording.');
      }
      const terminal = ['completed', 'failed', 'stopped', 'interrupted', 'orphaned'].includes(one(status.status));
      if (!terminal) await loadNarrationTakes();
    } catch (e) {
      if (state.narration.project !== project) return;
      state.narration.sourceLoadError = 'Saved source could not be loaded. Refresh projects and retry.';
      setNarrationWarning(narrationErrorMessage(e && e.status, e && e.message));
      applyNarrationJob({ status: 'idle' });
    } finally {
      if (narrationProject) delete narrationProject.dataset.loading;
      updateNarrationUi();
    }
  };

  const loadNarrationProjects = async () => {
    if (!narrationProject) return;
    state.narration.projectsFailed = false;
    narrationProject.dataset.loading = '1';
    updateNarrationUi();
    setNarrationService('loading', 'Loading projects…');
    try {
      const data = await getJson(API.projects);
      const projects = (Array.isArray(data.projects) ? data.projects : [])
        .map(project => ({
          slug: one(project && project.slug),
          sentences: project && project.sentences,
          sourceSaved: !!(project && project.sourceSaved)
        }))
        .filter(project => project.slug);
      state.narration.projects = projects;
      const previous = state.narration.project || narrationProject.value;
      const options = [{ slug: '', label: 'Choose a project…' }];
      for (const project of projects) {
        const sentences = project.sentences == null ? null : Number(project.sentences);
        options.push({
          slug: project.slug,
          label: Number.isFinite(sentences)
            ? `${project.slug} — ${sentences} saved ${sentences === 1 ? 'line' : 'lines'}${project.sourceSaved ? '' : ' (unsaved preview)'}`
            : project.slug
        });
      }
      narrationProject.replaceChildren(...options.map(item => {
        const option = document.createElement('option');
        option.value = item.slug;
        option.textContent = item.label;
        return option;
      }));
      const wanted = projects.some(project => project.slug === previous)
        ? previous
        : projects.length === 1 ? projects[0].slug : '';
      narrationProject.value = wanted;
      if (!projects.length) {
        setNarrationService('error', 'No video projects');
        setNarrationWarning('Create a project folder under videos/ first.');
        await loadNarrationProject('');
      } else {
        setNarrationService('ready', `${projects.length} ${projects.length === 1 ? 'project' : 'projects'}`);
        if (wanted) await loadNarrationProject(wanted);
        else {
          state.narration.project = '';
          updateNarrationUi();
        }
      }
    } catch (e) {
      state.narration.projectsFailed = true;
      setNarrationService('error', e && e.reachable === false ? 'Local launcher required' : 'Projects unavailable');
      setNarrationWarning(narrationErrorMessage(e && e.status, e && e.message));
      narrationProject.disabled = true;
    } finally {
      delete narrationProject.dataset.loading;
      updateNarrationUi();
    }
  };

  const postNarration = async (path, payload) => {
    for (let attempt = 0; attempt < 2; attempt += 1) {
      const token = await getSessionToken(attempt > 0);
      let response;
      try {
        response = await fetch(path, {
          method: 'POST',
          cache: 'no-store',
          headers: {
            Accept: 'application/json',
            'Content-Type': 'application/json',
            'X-Composer-Token': token
          },
          body: JSON.stringify(payload)
        });
      } catch (e) {
        throw new ApiError('Can’t reach the local launcher.', { status: 0, reachable: false });
      }
      const data = await readJsonResponse(response);
      if (!response.ok) {
        const failure = apiFailure(path, response.status, data);
        if ((failure.status === 401 || failure.status === 403) && attempt === 0) {
          state.sessionToken = '';
          continue;
        }
        throw new ApiError(failure.message, failure);
      }
      if (!data || typeof data !== 'object') {
        throw new ApiError('The local launcher returned an unexpected narration response.', { status: response.status, reachable: true });
      }
      state.sessionToken = token;
      return data;
    }
    throw new ApiError('The local launcher rejected the narration session.', { status: 403, reachable: true });
  };

  const saveNarrationSource = async () => {
    const project = narrationProject ? one(narrationProject.value) : '';
    const text = narrationSourceText();
    if (!project) {
      setNarrationWarning('Choose a video project first.');
      return;
    }
    if (!text.trim()) {
      setNarrationSourceWarning('Write the English narration source first.');
      if (narrationSource) narrationSource.focus();
      return;
    }
    state.narration.saving = true;
    setNarrationSourceWarning('');
    setNarrationWarning('');
    updateNarrationUi();
    try {
      const data = await postNarration(API.narrationSource, { project, text });
      const source = data.source && typeof data.source === 'object' ? data.source : null;
      if (!source) throw new ApiError('The local launcher returned an incomplete narration source.', { status: 200, reachable: true });
      const savedText = String(source.text ?? text);
      if (narrationSource) narrationSource.value = savedText;
      state.narration.source = savedText;
      state.narration.sourceSnapshot = savedText;
      state.narration.sourceRevision = exact(source.revision);
      state.narration.sourceSaved = source.saved === true;
      state.narration.sourceUpdatedAt = exact(source.updatedAt);
      state.narration.segments = Array.isArray(source.lines) ? source.lines : [];
      state.narration.retryMode = false;
      if (narrationConfirm) narrationConfirm.checked = false;
      renderNarrationSegments();
      await loadNarrationTakes();
    } catch (e) {
      setNarrationSourceWarning(narrationErrorMessage(e && e.status, e && e.message));
    } finally {
      state.narration.saving = false;
      updateNarrationUi();
    }
  };

  const stopNarration = async () => {
    const project = state.narration.project;
    if (!project || state.narration.stopping) return;
    state.narration.stopping = true;
    updateNarrationUi();
    try {
      const data = await postNarration(API.narrationStop, { project });
      applyNarrationJob(data);
      setNarrationWarning('');
    } catch (e) {
      setNarrationWarning(narrationErrorMessage(e && e.status, e && e.message));
      pollNarration();
    } finally {
      state.narration.stopping = false;
      updateNarrationUi();
    }
  };

  const setNarrationRetryMode = value => {
    if (value) {
    const unfinished = state.narration.takesLoaded ? narrationUnfinishedIds() : [];
      if (!unfinished.length) {
        setNarrationWarning('There are no unfinished lines to retry.');
        return;
      }
      state.narration.retryMode = true;
    } else {
      state.narration.retryMode = false;
    }
    if (narrationConfirm) narrationConfirm.checked = false;
    setNarrationWarning('');
    updateNarrationUi();
  };

  const submitNarration = async () => {
    const project = narrationProject ? one(narrationProject.value) : '';
    if (!project) {
      setNarrationWarning('Choose a video project.');
      return;
    }
    if (narrationSourceDirty()) {
      setNarrationWarning('Save the English source before recording; the helper only reads the saved source.');
      if (narrationSource) narrationSource.focus();
      return;
    }
    if (!state.narration.sourceRevision) {
      setNarrationWarning('Save the English source before recording.');
      return;
    }
    const lines = state.narration.segments;
    if (!lines.length) {
      setNarrationWarning('The saved source has no lines.');
      return;
    }
    const retryMode = !!state.narration.retryMode;
    const onlyIds = retryMode ? narrationUnfinishedIds() : [];
    const failedIds = retryMode ? narrationFailedIds().filter(id => onlyIds.includes(id)) : [];
    if (retryMode && !onlyIds.length) {
      setNarrationWarning('There are no unfinished lines to retry.');
      return;
    }
    if (!narrationConfirm || !narrationConfirm.checked) {
      setNarrationWarning('Tick the paid confirmation before starting narration.');
      return;
    }
    const request = narrationRequest({
      project,
      lines,
      voice: narrationVoiceValue(),
      noAsr: !!(narrationNoAsr && narrationNoAsr.checked),
      sourceRevision: state.narration.sourceRevision,
      onlyIds,
      retryIds: failedIds
    });
    request.confirm.sentences = onlyIds.length || lines.length;
    state.narration.submitting = true;
    setNarrationWarning('');
    updateNarrationUi();
    try {
      const data = await postNarration(API.narration, request);
      if (narrationConfirm) narrationConfirm.checked = false;
      state.narration.retryMode = false;
      applyNarrationJob(data);
    } catch (e) {
      setNarrationWarning(narrationErrorMessage(e && e.status, e && e.message));
      if (e && (e.status === 409 || e.status === 500 || e.status === 0)) pollNarration();
    } finally {
      state.narration.submitting = false;
      updateNarrationUi();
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
    activateWorkspace('tab-brief-tab');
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

  if (narrationSource) {
    narrationSource.addEventListener('input', () => {
      state.narration.retryMode = false;
      if (narrationConfirm) narrationConfirm.checked = false;
      setNarrationSourceWarning('');
      updateNarrationUi();
    });
  }
  if (narrationSave) narrationSave.addEventListener('click', saveNarrationSource);
  if (narrationConfirm) narrationConfirm.addEventListener('change', () => updateNarrationUi());
  if (narrationNoAsr) {
    narrationNoAsr.addEventListener('change', () => {
      state.narration.retryMode = false;
      if (narrationConfirm) narrationConfirm.checked = false;
      updateNarrationUi();
    });
  }
  if (narrationVoice) {
    narrationVoice.addEventListener('change', () => {
      state.narration.retryMode = false;
      if (narrationConfirm) narrationConfirm.checked = false;
      updateNarrationUi();
    });
  }
  if (narrationProject) {
    narrationProject.addEventListener('change', () => {
      const next = one(narrationProject.value);
      if (next !== state.narration.project && narrationSourceDirty()) {
        if (typeof confirm !== 'function' || !confirm('Discard unsaved narration source changes?')) {
          narrationProject.value = state.narration.project;
          return;
        }
      }
      if (narrationConfirm) narrationConfirm.checked = false;
      loadNarrationProject(next);
    });
  }
  if (narrationRefresh) {
    narrationRefresh.addEventListener('click', () => {
      if (
        narrationSourceDirty() &&
        state.narration.project &&
        typeof confirm === 'function' &&
        !confirm('Discard unsaved narration source changes?')
      ) {
        return;
      }
      loadNarrationProjects();
    });
  }
  if (narrationTranslateModel) {
    narrationTranslateModel.addEventListener('change', () => {
      state.narration.translation.model = one(narrationTranslateModel.value);
      updateTranslationUi();
    });
  }
  if (narrationTranslateLanguage) {
    narrationTranslateLanguage.addEventListener('change', () => {
      state.narration.translation.language = 'si';
      narrationTranslateLanguage.value = 'si';
      updateTranslationUi();
    });
  }
  if (narrationTranslate) narrationTranslate.addEventListener('click', translateNarrationSource);
  if (narrationTranslateRefresh) {
    narrationTranslateRefresh.addEventListener('click', () => loadTranslationCatalog(true));
  }
  if (narrationUtility) {
    narrationUtility.addEventListener('toggle', () => {
      if (narrationUtility.open) loadTranslationCatalog();
    });
  }
  if (narrationSubmit) narrationSubmit.addEventListener('click', submitNarration);
  if (narrationStop) narrationStop.addEventListener('click', stopNarration);
  if (narrationRetry) {
    narrationRetry.addEventListener('click', () => setNarrationRetryMode(!state.narration.retryMode));
  }
  if (narrationTakesRefresh) narrationTakesRefresh.addEventListener('click', () => loadNarrationTakes());
  if (narrationTakesBox) {
    narrationTakesBox.addEventListener('click', event => {
      const button = event.target && event.target.closest ? event.target.closest('[data-play-take]') : null;
      if (!button) return;
      playNarrationTake(one(button.dataset.playTake));
    });
  }
  if (narrationAudio) {
    narrationAudio.addEventListener('play', () => {
      if (state.narration.currentLine) return;
      const take = state.narration.takes.find(item => item.id === state.narration.loadedLine);
      if (!take || !take.audio) return;
      const position = state.narration.takes.findIndex(item => item.id === take.id) + 1;
      state.narration.currentLine = take.id;
      state.narration.currentWords = take.asr && Array.isArray(take.asr.words) ? take.asr.words : [];
      clearNarrationWordHighlight();
      updateNarrationTakeState();
      if (narrationAudioLabel) {
        narrationAudioLabel.textContent = `Playing line ${position} · ${narrationVoiceLabel(narrationVoiceValue())}`;
      }
    });
    narrationAudio.addEventListener('timeupdate', highlightNarrationAudio);
    narrationAudio.addEventListener('ended', () => {
      const finished = state.narration.currentLine;
      const position = state.narration.takes.findIndex(take => take.id === finished) + 1;
      clearNarrationWordHighlight();
      state.narration.currentLine = '';
      state.narration.currentWords = [];
      updateNarrationTakeState();
      if (finished && narrationAudioLabel) narrationAudioLabel.textContent = `Finished line ${position}.`;
    });
    narrationAudio.addEventListener('error', () => {
      const failed = state.narration.currentLine;
      const position = state.narration.takes.findIndex(take => take.id === failed) + 1;
      clearNarrationWordHighlight();
      state.narration.currentLine = '';
      state.narration.currentWords = [];
      updateNarrationTakeState();
      if (failed && narrationAudioLabel) {
        narrationAudioLabel.textContent = `Could not load line ${position}. Refresh the takes.`;
      }
    });
  }
  window.addEventListener('beforeunload', event => {
    if (!narrationSourceDirty()) return;
    event.preventDefault();
    event.returnValue = '';
  });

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

  if (newBrief) {
    newBrief.addEventListener('click', () => {
      activateWorkspace('tab-brief-tab');
      wantsNewBrief();
    });
  }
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
    const path = typeof event.composedPath === 'function' ? event.composedPath() : [];
    if (settings && settings.open && !settings.contains(event.target) && !path.includes(settings)) settings.open = false;
  });

  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape') return;
    if (discardDialog && discardDialog.open) return;
    if (narrationUtility && narrationUtility.open) {
      narrationUtility.open = false;
      const summary = narrationUtility.querySelector('summary');
      if (summary) summary.focus();
      return;
    }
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
  activateWorkspace(readWorkspaceTab(), { persist: false });
  renderNarrationVoices([]);
  loadCatalog();
  loadNarrationProjects();
}

if (typeof document !== 'undefined') init();
