import { copyPrompt } from './compose.js';

const one = value => String(value ?? '').trim().replace(/\s+/g, ' ');
const exact = value => String(value ?? '').trim();
const block = value => String(value ?? '').replace(/\r\n?/g, '\n').trim();

export const STUDIO_IMAGE_MODELS = Object.freeze([
  { id: 'gpt-image-2.5', name: 'GPT Image 2.5' },
  { id: 'gpt-image-2.5-flare', name: 'GPT Image 2.5 Flare' },
  { id: 'gpt-image-2.5-sunburst', name: 'GPT Image 2.5 Sunburst' },
  { id: 'gpt-image-2.6-flare', name: 'GPT Image 2.6 Flare' },
  { id: 'gpt-image-2.6-sunburst', name: 'GPT Image 2.6 Sunburst' }
]);

export const STUDIO_KINDS = Object.freeze(['channel', 'script', 'evidence', 'metadata', 'profile']);

const HANDOFF_KINDS = new Set(['channel', 'script', 'metadata']);

const KIND_TITLES = Object.freeze({
  channel: 'Channel research',
  script: 'Script research',
  evidence: 'Evidence appendix',
  metadata: 'Metadata research',
  profile: 'Channel profile'
});

const STUDIO_API = Object.freeze({
  session: '/api/composer/session',
  projects: '/api/composer/projects',
  records: '/api/composer/studio/records',
  profile: '/api/composer/studio/profile',
  export: '/api/composer/studio/export'
});

const SAFE_LINE_ID = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;
const SAFE_PROJECT = /^[a-z0-9][a-z0-9._-]{0,63}$/;
const MAX_SENTENCES = 500;
const MAX_SENTENCE_CHARS = 4000;
const MAX_TOTAL_CHARS = 200000;
const MAX_RESEARCH_CHARS = 200000;
const MAX_RUNTIME_TARGET_CHARS = 200;
const MAX_COMPETITORS = 12;
const MAX_THUMBNAILS = 20;
const WINDOWS_RESERVED = new Set([
  'CON', 'PRN', 'AUX', 'NUL',
  'COM1', 'COM2', 'COM3', 'COM4', 'COM5', 'COM6', 'COM7', 'COM8', 'COM9',
  'LPT1', 'LPT2', 'LPT3', 'LPT4', 'LPT5', 'LPT6', 'LPT7', 'LPT8', 'LPT9'
]);

function uniqueLines(value, limit) {
  const seen = new Set();
  const rows = [];
  const items = Array.isArray(value) ? value : String(value ?? '').split(/\r?\n/);
  for (const item of items) {
    const line = exact(item);
    if (!line || seen.has(line)) continue;
    seen.add(line);
    rows.push(line);
    if (rows.length >= limit) break;
  }
  return rows;
}

export function normalizeStudioInputs(values = {}) {
  const raw = values && typeof values === 'object' ? values : {};
  const profileVersion = Number(raw.channelProfileVersion);
  const researchVersion = Number(raw.channelResearchVersion);
  return {
    channelProfile: block(raw.channelProfile),
    videoBrief: block(raw.videoBrief),
    competitorUrls: uniqueLines(raw.competitorUrls, MAX_COMPETITORS),
    thumbnailRefs: uniqueLines(raw.thumbnailRefs, MAX_THUMBNAILS),
    thumbnailAuthorized: raw.thumbnailAuthorized === true,
    imageReference: exact(raw.imageReference),
    imageReferenceAuthorized: raw.imageReferenceAuthorized === true,
    channelProfileId: exact(raw.channelProfileId),
    channelProfileVersion: Number.isInteger(profileVersion) && profileVersion >= 0 ? profileVersion : 0,
    channelProfileRevision: exact(raw.channelProfileRevision),
    channelResearchId: exact(raw.channelResearchId),
    channelResearchVersion: Number.isInteger(researchVersion) && researchVersion >= 0 ? researchVersion : 0,
    channelResearchRevision: exact(raw.channelResearchRevision),
    channelResearchText: block(raw.channelResearchText).slice(0, MAX_RESEARCH_CHARS),
    runtimeTarget: one(raw.runtimeTarget).slice(0, MAX_RUNTIME_TARGET_CHARS)
  };
}

export function runtimeTargetPlan(value) {
  const label = one(value);
  if (!label) return { ok: false, label: '', minutes: null, words: null };
  let minutes = null;
  let words = null;
  let match = label.match(/(\d{1,2}):(\d{2})(?:\s*(?:hours?|hrs?|minutes?|mins?))?/i);
  if (match) {
    const whole = Number(match[1]);
    const rest = Number(match[2]);
    if (Number.isFinite(whole) && Number.isFinite(rest) && rest < 60) minutes = whole + rest / 60;
  } else {
    match = label.match(/(\d+(?:\.\d+)?)\s*(?:minutes?|mins?)\b/i);
    if (match) minutes = Number(match[1]);
  }
  match = label.match(/([\d,]+)\s*words?\b/i);
  if (match) words = Number(match[1].replace(/,/g, ''));
  if (!Number.isFinite(minutes) && Number.isFinite(words)) minutes = words / 150;
  if (!Number.isFinite(words) && Number.isFinite(minutes)) words = Math.round(minutes * 150);
  if (!Number.isFinite(minutes) || !Number.isFinite(words)) {
    return { ok: false, label, minutes: null, words: null };
  }
  return {
    ok: true,
    label,
    minutes: Math.round(minutes * 10) / 10,
    words: Math.round(words)
  };
}

export function profileRefAfterEdit(ref, profileText, pinnedText) {
  if (!ref) return null;
  if (String(profileText ?? '').trim() !== String(pinnedText ?? '').trim()) return null;
  return ref;
}

export function studioRuntimeTarget(studioValue, composerValue) {
  const primary = one(studioValue);
  return primary || one(composerValue);
}

export function researchStatusFor(ref) {
  if (!ref || !ref.id) return { text: 'No saved competitor research pinned.', kind: '' };
  return {
    text: `Pinned competitor research ${ref.id} version ${Number(ref.version) || 0}.`,
    kind: 'ok'
  };
}

export function shouldAutoPinResearch(ref) {
  return !ref || !ref.id;
}

function imageRule(inputs) {
  const competitorReference = !!inputs.imageReference && inputs.thumbnailRefs.includes(inputs.imageReference);
  let authorization;
  if (inputs.imageReferenceAuthorized) {
    if (!inputs.imageReference) {
      authorization = 'The user authorized the optional gate but supplied no single reference image; do not substitute a competitor thumbnail and do not start generation.';
    } else if (competitorReference && !inputs.thumbnailAuthorized) {
      authorization = 'The selected image reference is a competitor thumbnail without confirmed thumbnail authorization; do not use or send it.';
    } else {
      authorization = `The user explicitly authorized at most a single reference image for this optional paid gate: ${inputs.imageReference}. Do not copy it and do not start generation.`;
    }
  } else {
    authorization = 'No image-generation authorization is granted; you may still write thumbnail prompts as text, but do not start generation or use a reference image.';
  }
  return [
    'If this handoff leads to stills, use only these five verified A6 image models, in this exact allowlist:',
    ...STUDIO_IMAGE_MODELS.map(model => `- ${model.id} (${model.name})`),
    'Use no other image model for this film. Image generation is optional and paid-gated.',
    authorization,
    'This handoff never starts generation and never calls a paid endpoint.'
  ].join('\n');
}

function sharedRules(inputs) {
  const authorization = inputs.thumbnailAuthorized
    ? 'The user explicitly confirmed the supplied competitor thumbnail references for analysis only; never copy the artwork, layout, or brand assets into the film.'
    : 'No competitor thumbnail references are authorized or included in this handoff; do not request, use, or reproduce them.';
  return [
    'Tool order and evidence rules:',
    '- YouTube MCP is the primary source for channel and video metadata and transcripts. If the connected YouTube MCP exposes them, use youtube_channel, youtube_channel_videos, youtube_channel_popular, youtube_video_details, youtube_video_summary, and youtube_transcript. Resolve the channel, list recent and popular videos, fetch video details and summaries, and request transcripts in the original language. Use timestamps only when the transcript provides them.',
    '- Use a recent and popular mix of 2–3 videos per competitor, not only the newest or the most-viewed.',
    '- Browser Neo: inspect publicly available competitor pages and thumbnails only as observed context; never download, copy, or reproduce a thumbnail. No competitor thumbnail references from this form are used unless the user explicitly confirms them.',
    '- TinyFish: fetch current external research about the channel, topic, and competitors; cite URLs and access dates.',
    '- Google Ads Keyword Planner only if it is available in the connected tools. Target the US market, low competition, and more than 10,000 monthly searches; report those metrics. If it is unavailable, say so and do not invent search volumes, competition data, or keyword metrics.',
    '- If any tool, transcript, metric, timestamp, thumbnail, or field is unavailable, disclose it explicitly and continue with the available evidence. Never fabricate names, quotes, numbers, dates, timestamps, or sources.',
    '- Competitor inspiration only: do not copy wording, structure, titles, thumbnails, visual identity, or claims.',
    '',
    authorization,
    '',
    imageRule(inputs),
    '',
    'This handoff itself does not run tools. The agent receiving it must run the read-only research tools above — YouTube MCP, Browser Neo, TinyFish, and Keyword Planner when available — and report their evidence. Do not start AI33 or A6 generation or any paid service from this handoff.'
  ].join('\n');
}

function researchBlock(inputs) {
  if (!inputs.channelResearchId) {
    return 'Saved competitor research: none pinned. Do not rerun competitor onboarding; work from the channel profile and video brief, and say that no competitor research version was available.';
  }
  return [
    'Saved competitor research (pinned):',
    '- kind: channel',
    `- id: ${inputs.channelResearchId}`,
    `- version: ${inputs.channelResearchVersion}`,
    `- revision: ${inputs.channelResearchRevision || 'unavailable'}`,
    '- content:',
    inputs.channelResearchText || '(content unavailable; do not invent the missing research)'
  ].join('\n');
}

function inputBlock(inputs, { includeResearch = false } = {}) {
  const competitors = inputs.competitorUrls.length
    ? inputs.competitorUrls.map(item => `- ${item}`).join('\n')
    : '- None supplied. Ask for the competitor URLs if the research needs them; do not invent competitors.';
  let thumbnails;
  if (!inputs.thumbnailAuthorized) {
    thumbnails = 'Competitor thumbnail references: withheld. No explicit thumbnail authorization was confirmed, so no competitor thumbnail references are included.';
  } else if (!inputs.thumbnailRefs.length) {
    thumbnails = 'Authorized competitor thumbnail references: none supplied.';
  } else {
    thumbnails = [
      'Authorized competitor thumbnail references (analysis only):',
      ...inputs.thumbnailRefs.map(item => `- ${item}`)
    ].join('\n');
  }
  const profileRef = inputs.channelProfileId
    ? `Channel profile ID: ${inputs.channelProfileId} (pinned version ${inputs.channelProfileVersion}, revision ${inputs.channelProfileRevision || 'unavailable'}).`
    : 'Channel profile ID: none pinned.';
  const runtime = runtimeTargetPlan(inputs.runtimeTarget);
  const runtimeLine = inputs.runtimeTarget
    ? `Target runtime: ${inputs.runtimeTarget}${runtime.ok ? ` (about ${runtime.words.toLocaleString('en-US')} words at 150 words per minute, or ${runtime.minutes} minutes)` : ''}.`
    : 'Target runtime: not set; use the natural length of the story.';
  const rows = [
    profileRef,
    '',
    'Channel profile:',
    inputs.channelProfile || 'Not supplied. Do not infer a channel identity; ask for the profile if it is essential.',
    '',
    'Video brief:',
    inputs.videoBrief || 'Not supplied. Do not invent the topic; ask for the brief if it is essential.',
    '',
    runtimeLine,
    '',
    'Competitor URLs:',
    competitors,
    '',
    thumbnails
  ];
  if (includeResearch) rows.push('', researchBlock(inputs));
  return rows.join('\n');
}

function channelPrompt(inputs) {
  const initial = !inputs.videoBrief;
  const thumbnailResearch = inputs.thumbnailAuthorized && inputs.thumbnailRefs.length
    ? 'Use the supplied thumbnail references only as analysis context, and describe what they do without copying them.'
    : 'No usable user thumbnail references are supplied. Research two or three thumbnails from each competitor channel: use YouTube MCP video details and thumbnail URLs plus Browser Neo to observe composition, on-image text, colors, emotional signal, and how each supports the video. Describe them; never download, copy, or reproduce the images.';
  return [
    'Channel research handoff — Lemo-Opuscar Document Studio.',
    '',
    initial
      ? 'Task: this is the initial competitor setup. No video brief is set, so research the channel and its competitors from the channel profile and competitor URLs. Do not invent a video topic or write the final narration, script, title, description, tags, chapters, or thumbnail copy.'
      : 'Task: produce a channel and competitor research brief for the video below. Do not write the final narration, script, title, description, tags, chapters, or thumbnail copy in this task.',
    '',
    inputBlock(inputs),
    '',
    sharedRules(inputs),
    '',
    thumbnailResearch,
    '',
    'Deliver a channel research brief with:',
    '1. A channel snapshot: positioning, audience, format, publishing rhythm, and the evidence behind each point.',
    '2. A competitor table: for each competitor, the recent and popular mix of 2–3 videos used, with URL, title, publish date, view count only if available, transcript availability, and timestamps only when the transcript provides them.',
    '3. Audience and format patterns: openings, pacing, visual language, and thumbnail patterns, described as observations rather than copied assets.',
    '4. Content opportunities: 5–8 specific openings for the video brief that do not copy a competitor.',
    '5. Evidence and gaps: list every unavailable tool, transcript, metric, timestamp, or thumbnail, and every claim you could not verify.',
    '',
    'Output only the channel research brief. End with “Handoff complete”.'
  ].join('\n');
}

function scriptPrompt(inputs) {
  return [
    'Script research handoff — spoken narration only.',
    '',
    'Use the /voiceover-script skill for this handoff. Run its /humanizer pass when that skill is available; if it is unavailable, record humanizer unavailable in the Evidence appendix rather than claiming a pass.',
    '',
    'Task: plan and write the spoken narration for the video below. Consume the saved competitor research below as actual context. Do not produce titles, descriptions, tags, chapters, thumbnail copy, sources, or metadata in the narration document.',
    '',
    inputBlock(inputs, { includeResearch: true }),
    '',
    sharedRules(inputs),
    '',
    'Narration rules:',
    '- Include only words the narrator will speak. No headings, labels, bullets, stage directions, shot notes, citations, source URLs, on-screen text, or metadata.',
    '- Write complete sentences in the order they should be spoken, one sentence per line.',
    '- Keep every sentence speakable and under 4000 characters. Do not use a voice, language code, speed, or ASR override in this script.',
    '- Treat timestamps as evidence only when the transcript provides them; never invent a timestamp or imply a chapter exists.',
    '- Use any qualifying keyword naturally in the spoken narration without forcing it. If no keyword meets the criteria, say no qualifying term was available and continue without one.',
    '- If a fact is uncertain, phrase it as uncertain or omit it. Never fabricate a name, quote, number, date, or source.',
    '- Estimate the delivered runtime at 150 words per minute, or 2.5 English words per second, unless the saved research records a measured rate. State the estimated runtime and the rate used. Compare the estimate with the target runtime above and flag a substantial mismatch, generally more than 10 percent, in your response outside the narration. Do not pad or cut facts merely to hit the number.',
    '- Keep the Evidence appendix separate from the spoken script. It must retain claim citations, provenance, source URLs, access dates, tool availability, and gaps. Paste that appendix into the Studio Evidence appendix field, not into this narration.',
    '',
    'Return the clean spoken narration in this handoff. Also provide the Evidence appendix as a separate labelled section outside the narration, with claim-by-claim provenance. Do not let citations, headings, or evidence text enter the spoken lines.',
    '',
    'Output only the spoken narration and the separate Evidence appendix. End the narration with its final spoken sentence; do not add a sign-off section or metadata.'
  ].join('\n');
}

function metadataPrompt(inputs) {
  return [
    'Metadata research handoff — required and distinct from the narration.',
    '',
    'Use the /youtube-metadata skill for this handoff. Consume the saved competitor research below as actual context.',
    '',
    'Task: produce the complete YouTube metadata packet for the video below. Metadata is required and distinct from the narration: do not paste the narration, and do not reuse its sentences as the description.',
    '',
    inputBlock(inputs, { includeResearch: true }),
    '',
    sharedRules(inputs),
    '',
    'Deliver the complete metadata packet:',
    '1. Five title options, each 100 characters or fewer, accurate and not copied from a competitor.',
    '2. A description of 5000 characters or fewer, with the hook in the first 150 characters; it must be distinct from the narration and must not paste it.',
    '3. Tags: at most 500 characters in total, comma-separated, ordered by relevance; use only evidence-backed terms.',
    '4. Chapters with timestamps only when reliable; otherwise say chapters are unavailable; never invent times.',
    '5. One pinned comment that is accurate, concise, and free of fabricated claims or engagement bait.',
    '6. Three distinct thumbnail prompts for a 16:9 thumbnail. Each must include composition, subject, on-image text, and a note that only one authorized reference image may be used; use only the verified A6 image models above, do not copy competitor artwork, and do not start generation.',
    '7. Keywords: when Keyword Planner is available, list US-market terms with low competition and more than 10,000 monthly searches, include the metric values, and incorporate qualifying terms naturally in the title and description without keyword stuffing. If no term meets all criteria, say no qualifying terms were found and do not invent keyword metrics. If Keyword Planner is unavailable, disclose that and do not invent metrics.',
    '8. Evidence and gaps: list every unavailable field, tool, metric, timestamp, or thumbnail, and every claim you could not verify.',
    '',
    'Output only the metadata packet. End with “Handoff complete”.'
  ].join('\n');
}

export function studioHandoff(kind, values = {}) {
  if (!HANDOFF_KINDS.has(kind)) throw new Error('unknown studio handoff kind');
  const inputs = normalizeStudioInputs(values);
  if (kind === 'channel') return channelPrompt(inputs);
  if (kind === 'script') return scriptPrompt(inputs);
  return metadataPrompt(inputs);
}

export function channelHandoff(values = {}) {
  return studioHandoff('channel', values);
}

export function scriptHandoff(values = {}) {
  return studioHandoff('script', values);
}

export function metadataHandoff(values = {}) {
  return studioHandoff('metadata', values);
}

export function handoffTitle(kind) {
  return KIND_TITLES[kind] || '';
}

function safeLineId(value) {
  const id = exact(value);
  if (!SAFE_LINE_ID.test(id) || id.endsWith('.') || WINDOWS_RESERVED.has(id.toUpperCase())) return false;
  return true;
}

function sentenceError(message) {
  return { ok: false, error: message, sentences: [] };
}

function validateSentenceArray(value, source) {
  if (!Array.isArray(value)) return sentenceError('Paste a JSON array of {id,text} sentences, or plain narration text.');
  if (!value.length) return sentenceError('Add at least one complete sentence.');
  if (value.length > MAX_SENTENCES) return sentenceError(`A script may contain at most ${MAX_SENTENCES} sentences.`);
  const sentences = [];
  const seen = new Set();
  let total = 0;
  for (const item of value) {
    if (!item || typeof item !== 'object' || Array.isArray(item)) {
      return sentenceError('Each sentence must be an object with id and text.');
    }
    const keys = Object.keys(item);
    if (keys.length !== 2 || !keys.includes('id') || !keys.includes('text')) {
      return sentenceError('Unsupported sentence structure: each object may contain only id and text.');
    }
    const id = exact(item.id);
    if (!safeLineId(id)) return sentenceError('Each sentence id must be a safe file name (letters, digits, dot, dash, underscore).');
    if (seen.has(id)) return sentenceError(`Duplicate sentence id: ${id}`);
    if (typeof item.text !== 'string') return sentenceError(`Sentence ${id} needs text.`);
    const text = item.text.replace(/\s+/g, ' ').trim();
    if (!text) return sentenceError(`Sentence ${id} is empty.`);
    if (text.length > MAX_SENTENCE_CHARS) return sentenceError(`Sentence ${id} must be ${MAX_SENTENCE_CHARS} characters or fewer.`);
    total += text.length;
    if (total > MAX_TOTAL_CHARS) return sentenceError('The script is too long for one export.');
    sentences.push({ id, text });
    seen.add(id);
  }
  return { ok: true, sentences, source, error: '' };
}

function plainSentences(value) {
  const text = block(value);
  if (!text) return [];
  const rows = [];
  const paragraphs = text.split(/\n\s*\n/);
  for (const paragraph of paragraphs) {
    for (const line of paragraph.split('\n')) {
      const trimmed = line.trim();
      if (!trimmed) continue;
      let parts;
      if (typeof Intl !== 'undefined' && typeof Intl.Segmenter === 'function') {
        const segmenter = new Intl.Segmenter(undefined, { granularity: 'sentence' });
        parts = Array.from(segmenter.segment(trimmed), item => item.segment);
      } else {
        parts = trimmed.match(/[^.!?…]+[.!?…]+(?:["'”’)\]]+)?|[^.!?…]+$/g) || [trimmed];
      }
      for (const part of parts) {
        const sentence = exact(part);
        if (sentence) rows.push(sentence);
      }
    }
  }
  return rows;
}

export function parseScriptText(value) {
  const text = exact(value);
  if (!text) return sentenceError('Paste or write a script first.');
  if (text.startsWith('[') || text.startsWith('{')) {
    let parsed;
    try {
      parsed = JSON.parse(text);
    } catch (error) {
      return sentenceError('The pasted JSON is not valid.');
    }
    if (!Array.isArray(parsed)) {
      return sentenceError('Paste a JSON array of {id,text} sentences, or plain narration text.');
    }
    return validateSentenceArray(parsed, 'json');
  }
  const rows = plainSentences(text);
  if (!rows.length) return sentenceError('Add at least one complete sentence.');
  if (rows.length > MAX_SENTENCES) return sentenceError(`A script may contain at most ${MAX_SENTENCES} sentences.`);
  let total = 0;
  const sentences = [];
  for (let index = 0; index < rows.length; index += 1) {
    const sentence = rows[index];
    if (sentence.length > MAX_SENTENCE_CHARS) {
      return sentenceError(`Sentence ${index + 1} must be ${MAX_SENTENCE_CHARS} characters or fewer.`);
    }
    total += sentence.length;
    if (total > MAX_TOTAL_CHARS) return sentenceError('The script is too long for one export.');
    sentences.push({ id: `l${String(index + 1).padStart(3, '0')}`, text: sentence });
  }
  return validateSentenceArray(sentences, 'text');
}

export function scriptExportRequest(values = {}) {
  const project = one(values.project);
  if (!project || !SAFE_PROJECT.test(project) || project.endsWith('.') || WINDOWS_RESERVED.has(project.toUpperCase())) {
    return { ok: false, error: 'Choose a safe video project first.' };
  }
  if (values.approved !== true) return { ok: false, error: 'Approve the script before exporting it.' };
  const checked = validateSentenceArray(values.sentences, 'request');
  if (!checked.ok) return checked;
  return {
    ok: true,
    error: '',
    payload: {
      project,
      approved: true,
      sentences: checked.sentences,
      approval: { sentenceCount: checked.sentences.length }
    }
  };
}

export function studioButtonState(values = {}) {
  const raw = values && typeof values === 'object' ? values : {};
  const project = one(raw.project);
  const channel = block(raw.channelProfile);
  const brief = block(raw.videoBrief);
  const competitors = Array.isArray(raw.competitorUrls)
    ? raw.competitorUrls.length
    : one(raw.competitorUrls);
  const kind = STUDIO_KINDS.includes(raw.kind) ? raw.kind : '';
  const saving = raw.saving === true;
  const exporting = raw.exporting === true;
  return {
    generateChannel: !saving && !!(channel || brief || competitors),
    generateScript: !saving && !!brief && !!channel,
    generateMetadata: !saving && !!brief && !!channel,
    copy: !!block(raw.handoff),
    saveResult: !saving && !!project && !!block(raw.result) && !!kind && kind !== 'profile' && kind !== 'evidence',
    saveEvidence: !saving && !!project && !!block(raw.evidence),
    pinProfile: !saving && !!channel,
    loadProfile: !!raw.pinnedProfile,
    refreshRecords: !!project,
    refreshProjects: !saving,
    exportScript: !exporting && !!project && raw.parsedOk === true && raw.approved === true
  };
}

export function studioScopeMatches(project, epoch, currentProject, currentEpoch) {
  return project === currentProject && epoch === currentEpoch;
}

export function clearProjectState(state) {
  return {
    ...state,
    handoff: '',
    kind: '',
    result: '',
    evidence: '',
    inputs: null,
    records: [],
    channelResearchRef: null,
    channelResearchText: '',
    parsed: { ok: false, sentences: [], error: '' },
    saving: false,
    exporting: false
  };
}

export function studioErrorMessage(status, error = '') {
  if (status === 0) return 'Can’t reach the local launcher. Start it and retry.';
  if (status === 401 || status === 403) return 'The local launcher rejected the studio session. Retry to get a new session.';
  if (status === 404) return error || 'The local launcher or video project is required for studio documents. Start it and retry.';
  if (status === 409) return error || 'A studio operation is already in progress. Wait and retry.';
  if (status === 413) return 'This studio request is too large.';
  if (status === 415) return 'The local launcher did not accept the studio request format.';
  if (status === 400) return error || 'The local launcher rejected the studio request.';
  return error || `Studio request failed (HTTP ${status}).`;
}

async function readJson(response) {
  const text = await response.text();
  try {
    return JSON.parse(text);
  } catch (error) {
    return null;
  }
}

async function getJson(path) {
  let response;
  try {
    response = await fetch(path, { cache: 'no-store', headers: { Accept: 'application/json' } });
  } catch (error) {
    throw { status: 0, message: 'Can’t reach the local launcher.', reachable: false };
  }
  const data = await readJson(response);
  if (!response.ok) {
    throw { status: response.status, message: data && typeof data.error === 'string' ? data.error : `HTTP ${response.status}`, reachable: response.status !== 404 && response.status !== 0 };
  }
  if (!data || typeof data !== 'object') throw { status: response.status, message: 'The local launcher returned an unexpected studio response.', reachable: true };
  return data;
}

function initStudio() {
  const panel = document.getElementById('studio-panel');
  if (!panel) return;

  const byId = id => document.getElementById(id);
  const projectSelect = byId('studio-project');
  const refreshProjects = byId('studio-refresh-projects');
  const channel = byId('studio-channel');
  const pinProfile = byId('studio-pin-profile');
  const loadProfile = byId('studio-load-profile');
  const profileStatus = byId('studio-profile-status');
  const brief = byId('studio-brief');
  const runtime = byId('studio-runtime');
  const researchSelect = byId('studio-channel-research');
  const pinResearch = byId('studio-pin-research');
  const researchStatus = byId('studio-research-status');
  const competitors = byId('studio-competitors');
  const thumbnails = byId('studio-thumbnails');
  const thumbnailAuthorized = byId('studio-thumbnail-authorized');
  const imageAuthorized = byId('studio-image-authorized');
  const imageReference = byId('studio-image-reference');
  const imageReferenceOptions = byId('studio-image-reference-options');
  const generateChannel = byId('studio-generate-channel');
  const generateScript = byId('studio-generate-script');
  const generateMetadata = byId('studio-generate-metadata');
  const handoff = byId('studio-handoff');
  const handoffTitleNode = byId('studio-handoff-title');
  const copy = byId('studio-copy');
  const save = byId('studio-save');
  const resultBox = byId('studio-result');
  const resultStatus = byId('studio-result-status');
  const recordsBox = byId('studio-records');
  const recordsStatus = byId('studio-records-status');
  const refreshRecords = byId('studio-refresh-records');
  const importBox = byId('studio-import');
  const parse = byId('studio-parse');
  const approve = byId('studio-approve');
  const exportButton = byId('studio-export');
  const status = byId('studio-status');
  const importStatus = byId('studio-import-status');
  const importPreview = byId('studio-import-preview');
  const evidenceBox = byId('studio-evidence');
  const saveEvidenceButton = byId('studio-save-evidence');
  const evidenceStatus = byId('studio-evidence-status');
  const badge = byId('studio-service');

  const state = {
    project: '',
    projects: [],
    handoff: '',
    kind: '',
    result: '',
    evidence: '',
    inputs: null,
    records: [],
    pinnedProfile: null,
    profileRef: null,
    channelResearchRef: null,
    channelResearchText: '',
    projectEpoch: 0,
    profileRequest: 0,
    writeController: null,
    sessionToken: '',
    saving: false,
    parsed: { ok: false, sentences: [], error: '' },
    exporting: false
  };

  const setStatus = (text, kind = '') => {
    if (!status) return;
    status.textContent = text;
    status.dataset.state = kind;
  };
  const setImportStatus = (text, kind = '') => {
    if (!importStatus) return;
    importStatus.textContent = text;
    importStatus.dataset.state = kind;
  };
  const setRecordsStatus = (text, kind = '') => {
    if (!recordsStatus) return;
    recordsStatus.textContent = text;
    recordsStatus.dataset.state = kind;
  };
  const setResultStatus = (text, kind = '') => {
    if (!resultStatus) return;
    resultStatus.textContent = text;
    resultStatus.dataset.state = kind;
  };
  const setEvidenceStatus = (text, kind = '') => {
    if (!evidenceStatus) return;
    evidenceStatus.textContent = text;
    evidenceStatus.dataset.state = kind;
  };
  const setResearchStatus = (text, kind = '') => {
    if (!researchStatus) return;
    researchStatus.textContent = text;
    researchStatus.dataset.state = kind;
  };
  const setBadge = (text, kind = 'idle') => {
    if (!badge) return;
    badge.textContent = text;
    badge.dataset.state = kind;
  };

  const currentInputs = () => normalizeStudioInputs({
    channelProfile: channel ? channel.value : '',
    videoBrief: (brief && brief.value.trim()) || (byId('topic') ? byId('topic').value : ''),
    competitorUrls: competitors ? competitors.value : '',
    thumbnailRefs: thumbnails ? thumbnails.value : '',
    thumbnailAuthorized: !!(thumbnailAuthorized && thumbnailAuthorized.checked),
    imageReference: imageReference ? imageReference.value : '',
    imageReferenceAuthorized: !!(imageAuthorized && imageAuthorized.checked),
    channelProfileId: state.profileRef ? state.profileRef.id : '',
    channelProfileVersion: state.profileRef ? state.profileRef.version : 0,
    channelProfileRevision: state.profileRef ? state.profileRef.revision : '',
    channelResearchId: state.channelResearchRef ? state.channelResearchRef.id : '',
    channelResearchVersion: state.channelResearchRef ? state.channelResearchRef.version : 0,
    channelResearchRevision: state.channelResearchRef ? state.channelResearchRef.revision : '',
    channelResearchText: state.channelResearchText,
    runtimeTarget: studioRuntimeTarget(
      runtime ? runtime.value : '',
      byId('runtime') ? byId('runtime').value : ''
    )
  });

  const updateButtons = () => {
    const inputs = currentInputs();
    const buttons = studioButtonState({
      project: state.project,
      kind: state.kind,
      handoff: state.handoff,
      result: state.result,
      evidence: state.evidence,
      channelProfile: inputs.channelProfile,
      videoBrief: inputs.videoBrief,
      competitorUrls: inputs.competitorUrls,
      pinnedProfile: state.pinnedProfile,
      parsedOk: state.parsed.ok,
      approved: !!(approve && approve.checked),
      saving: state.saving,
      exporting: state.exporting
    });
    if (generateChannel) generateChannel.disabled = !buttons.generateChannel;
    if (generateScript) generateScript.disabled = !buttons.generateScript;
    if (generateMetadata) generateMetadata.disabled = !buttons.generateMetadata;
    if (copy) copy.disabled = !buttons.copy;
    if (save) save.disabled = !buttons.saveResult;
    if (saveEvidenceButton) saveEvidenceButton.disabled = !buttons.saveEvidence;
    if (pinProfile) pinProfile.disabled = !buttons.pinProfile;
    if (loadProfile) loadProfile.disabled = !buttons.loadProfile;
    if (refreshRecords) refreshRecords.disabled = !buttons.refreshRecords;
    if (refreshProjects) refreshProjects.disabled = !buttons.refreshProjects;
    if (parse) parse.disabled = false;
    if (approve) approve.disabled = !state.parsed.ok;
    if (pinResearch) pinResearch.disabled = !(researchSelect && researchSelect.value);
    if (imageReference) imageReference.disabled = !(imageAuthorized && imageAuthorized.checked);
    if (exportButton) exportButton.disabled = !buttons.exportScript;
  };

  const renderHandoff = () => {
    if (handoff) handoff.textContent = state.handoff;
    if (handoffTitleNode) handoffTitleNode.textContent = state.kind ? handoffTitle(state.kind) : 'No handoff generated yet.';
    updateButtons();
  };

  const renderResult = () => {
    if (resultBox && resultBox.value !== state.result) resultBox.value = state.result;
    updateButtons();
  };

  const renderEvidence = () => {
    if (evidenceBox && evidenceBox.value !== state.evidence) evidenceBox.value = state.evidence;
    updateButtons();
  };

  const setProject = value => {
    const next = one(value);
    const changed = next !== state.project;
    state.project = next;
    state.projectEpoch += 1;
    if (state.writeController) {
      state.writeController.abort();
      state.writeController = null;
    }
    if (projectSelect && projectSelect.value !== state.project) projectSelect.value = state.project;
    if (changed) {
      Object.assign(state, clearProjectState(state));
      if (brief) brief.value = '';
      if (runtime) runtime.value = '';
      if (competitors) competitors.value = '';
      if (thumbnails) thumbnails.value = '';
      if (thumbnailAuthorized) thumbnailAuthorized.checked = false;
      if (imageAuthorized) imageAuthorized.checked = false;
      if (imageReference) imageReference.value = '';
      if (importBox) importBox.value = '';
      if (resultBox) resultBox.value = '';
      if (evidenceBox) evidenceBox.value = '';
      syncImageReferenceOptions();
      if (approve) approve.checked = false;
      renderImportPreview(null);
      setImportStatus('Nothing parsed yet.');
      setResultStatus('Run the handoff and paste the returned output here.');
      setEvidenceStatus('Paste the Evidence appendix separately from the narration.');
      setResearchStatus('No saved competitor research pinned.');
      setStatus('Choose a project, then generate or open a handoff.');
      setRecordsStatus('Choose a project to see saved versions.');
      renderHandoff();
      renderRecords();
      renderResearchOptions();
    }
    updateButtons();
  };

  const applyInputs = inputs => {
    const value = normalizeStudioInputs(inputs || {});
    if (channel) channel.value = value.channelProfile;
    if (brief) brief.value = value.videoBrief;
    if (runtime) runtime.value = value.runtimeTarget;
    if (competitors) competitors.value = value.competitorUrls.join('\n');
    if (thumbnails) thumbnails.value = value.thumbnailRefs.join('\n');
    if (thumbnailAuthorized) thumbnailAuthorized.checked = value.thumbnailAuthorized;
    if (imageAuthorized) imageAuthorized.checked = value.imageReferenceAuthorized;
    if (imageReference) imageReference.value = value.imageReference;
    state.profileRef = value.channelProfileId
      ? {
          id: value.channelProfileId,
          version: value.channelProfileVersion,
          revision: value.channelProfileRevision
        }
      : null;
    state.channelResearchRef = value.channelResearchId
      ? {
          id: value.channelResearchId,
          version: value.channelResearchVersion,
          revision: value.channelResearchRevision
        }
      : null;
    state.channelResearchText = value.channelResearchText || '';
    const research = researchStatusFor(state.channelResearchRef);
    setResearchStatus(research.text, research.kind);
    state.inputs = value;
    syncImageReferenceOptions();
    renderResearchOptions();
    updateButtons();
  };

  const syncImageReferenceOptions = () => {
    if (!imageReferenceOptions) return;
    const value = currentInputs();
    const refs = value.thumbnailAuthorized ? value.thumbnailRefs : [];
    imageReferenceOptions.replaceChildren(
      ...refs.map(ref => {
        const option = document.createElement('option');
        option.value = ref;
        return option;
      })
    );
  };

  const setProfileStatus = (text, kind = '') => {
    if (!profileStatus) return;
    profileStatus.textContent = text;
    profileStatus.dataset.state = kind;
  };

  const applyPinnedProfile = (profile, kind = 'manual') => {
    if (!profile) {
      state.profileRef = null;
      setProfileStatus('No pinned profile yet.');
      updateButtons();
      return;
    }
    state.pinnedProfile = profile;
    state.profileRef = {
      id: profile.id || '',
      version: profile.version || 0,
      revision: profile.revision || ''
    };
    if (channel) channel.value = typeof profile.text === 'string' ? profile.text : '';
    setProfileStatus(`Pinned profile v${profile.version}${kind === 'auto' ? ' loaded' : ''}.`, 'ok');
    updateButtons();
  };

  const loadPinnedProfile = async ({ applyPinned = false } = {}) => {
    const request = ++state.profileRequest;
    try {
      const data = await getJson(STUDIO_API.profile);
      if (request !== state.profileRequest) return;
      const profile = data.profile && typeof data.profile === 'object' ? data.profile : null;
      state.pinnedProfile = profile;
      if (!profile) {
        state.profileRef = null;
        setProfileStatus('No pinned profile yet. Pin the channel profile to reuse it across projects.');
      } else if (applyPinned) {
        applyPinnedProfile(profile, 'auto');
      } else {
        state.profileRef = {
          id: profile.id || '',
          version: profile.version || 0,
          revision: profile.revision || ''
        };
        setProfileStatus(`Pinned profile v${profile.version} available across projects.`, 'ok');
      }
      updateButtons();
    } catch (error) {
      if (request !== state.profileRequest) return;
      state.pinnedProfile = null;
      state.profileRef = null;
      setProfileStatus(studioErrorMessage(error && error.status, error && error.message), 'error');
      updateButtons();
    }
  };

  const loadRecords = async () => {
    const project = state.project;
    const epoch = state.projectEpoch;
    if (!project) {
      state.records = [];
      renderRecords();
      setRecordsStatus('Choose a project to see saved versions.');
      return;
    }
    setRecordsStatus('Loading saved versions…', 'working');
    try {
      const params = new URLSearchParams({ project });
      const data = await getJson(`${STUDIO_API.records}?${params.toString()}`);
      if (!studioScopeMatches(project, epoch, state.project, state.projectEpoch)) return;
      state.records = Array.isArray(data.records) ? data.records : [];
      renderRecords();
      renderResearchOptions();
      const counts = data.counts && typeof data.counts === 'object' ? data.counts : {};
      const total = Object.values(counts).reduce((sum, value) => sum + (Number(value) || 0), 0);
      setRecordsStatus(total ? `${total} saved ${total === 1 ? 'version' : 'versions'} on disk.` : 'No saved versions yet.', total ? 'ok' : '');
      setBadge(total ? `${total} saved` : 'Local only', total ? 'ok' : 'idle');
    } catch (error) {
      if (!studioScopeMatches(project, epoch, state.project, state.projectEpoch)) return;
      state.records = [];
      renderRecords();
      renderResearchOptions();
      setRecordsStatus(studioErrorMessage(error && error.status, error && error.message), 'error');
      setBadge(error && error.status === 0 ? 'Launcher offline' : 'Local only', error && error.status === 0 ? 'error' : 'idle');
    }
  };

  const pinResearchRecord = (record, { announce = true } = {}) => {
    if (!record || typeof record.id !== 'string' || !record.id || !record.revision) {
      setResearchStatus('This saved version has no stable revision and cannot be pinned. Save it again from the returned result.', 'error');
      return false;
    }
    state.channelResearchRef = {
      id: record.id,
      version: Number(record.version) || 0,
      revision: record.revision
    };
    state.channelResearchText = typeof record.text === 'string' ? record.text : '';
    if (announce) {
      setResearchStatus(`Pinned competitor research ${record.id} version ${state.channelResearchRef.version}. Script and metadata handoffs will consume this exact content.`, 'ok');
    }
    renderResearchOptions();
    updateButtons();
    return true;
  };

  const renderResearchOptions = () => {
    if (!researchSelect) return;
    const wanted = state.channelResearchRef ? state.channelResearchRef.id : '';
    const channels = state.records
      .filter(record => record && record.kind === 'channel' && typeof record.id === 'string')
      .sort((left, right) => (Number(right.version) || 0) - (Number(left.version) || 0));
    const options = [new Option('No pinned competitor research', '')];
    let present = false;
    for (const record of channels) {
      const label = `v${Number(record.version) || 0} · ${record.id}${record.createdAt ? ` · ${record.createdAt}` : ''}`;
      options.push(new Option(label, record.id));
      if (record.id === wanted) present = true;
    }
    if (wanted && !present) {
      const ref = state.channelResearchRef;
      options.push(new Option(`Pinned v${ref.version} · ${ref.id}`, ref.id));
    }
    researchSelect.replaceChildren(...options);
    researchSelect.value = wanted;
    if (pinResearch) pinResearch.disabled = !researchSelect.value;
  };

  const pinSelectedResearch = () => {
    const id = researchSelect ? researchSelect.value : '';
    if (!id) {
      state.channelResearchRef = null;
      state.channelResearchText = '';
      setResearchStatus('No saved competitor research pinned.');
      updateButtons();
      return;
    }
    const record = state.records.find(item => item && item.id === id && item.kind === 'channel');
    if (!record) {
      setResearchStatus('That saved research version is no longer in this project. Refresh records and try again.', 'error');
      return;
    }
    pinResearchRecord(record);
  };

  const loadProjects = async () => {
    setBadge('Loading projects…', 'working');
    try {
      const data = await getJson(STUDIO_API.projects);
      const projects = Array.isArray(data.projects) ? data.projects.filter(item => item && typeof item.slug === 'string') : [];
      state.projects = projects;
      if (projectSelect) {
        const previous = state.project || projectSelect.value;
        projectSelect.replaceChildren(new Option('Choose a video project…', ''));
        for (const item of projects) {
          const option = new Option(item.slug, item.slug);
          projectSelect.appendChild(option);
        }
        const wanted = projects.some(item => item.slug === previous) ? previous : (projects[0] ? projects[0].slug : '');
        projectSelect.value = wanted;
        setProject(wanted);
      }
      setBadge(projects.length ? `${projects.length} ${projects.length === 1 ? 'project' : 'projects'}` : 'Local only', projects.length ? 'ok' : 'idle');
      await loadRecords();
      await loadPinnedProfile({ applyPinned: true });
    } catch (error) {
      state.projects = [];
      if (projectSelect) projectSelect.replaceChildren(new Option('Local launcher required', ''));
      setProject('');
      setBadge(error && error.status === 0 ? 'Launcher offline' : 'Local only', error && error.status === 0 ? 'error' : 'idle');
      setRecordsStatus(studioErrorMessage(error && error.status, error && error.message), 'error');
    }
  };

  const renderRecords = () => {
    if (!recordsBox) return;
    recordsBox.replaceChildren();
    if (!state.records.length) {
      const empty = document.createElement('li');
      empty.className = 'cp-studio-record-empty';
      empty.textContent = 'No saved versions for this project.';
      recordsBox.appendChild(empty);
      return;
    }
    for (const record of state.records) {
      if (!record || typeof record !== 'object') continue;
      const item = document.createElement('li');
      item.className = 'cp-studio-record';
      const meta = document.createElement('p');
      meta.className = 'cp-studio-record-meta';
      const title = String(record.title || handoffTitle(record.kind) || record.kind || 'Studio document');
      const version = Number.isFinite(Number(record.version)) ? Number(record.version) : 0;
      const created = String(record.createdAt || '');
      meta.textContent = `${title} · v${version}${created ? ` · ${created}` : ''}`;
      const open = document.createElement('button');
      open.type = 'button';
      open.className = 'cp-mini';
      open.textContent = 'Open';
      open.addEventListener('click', () => {
        if (record.kind === 'profile') {
          state.pinnedProfile = record;
          applyPinnedProfile(record);
          setStatus(`Loaded pinned ${handoffTitle('profile')} version ${version}.`);
        } else if (record.kind === 'evidence') {
          state.evidence = typeof record.text === 'string' ? record.text : '';
          if (record.inputs && typeof record.inputs === 'object') applyInputs(record.inputs);
          renderEvidence();
          setEvidenceStatus(`Loaded Evidence appendix version ${version}.`, 'ok');
          setStatus(`Loaded Evidence appendix version ${version}; it stays separate from the spoken script.`);
        } else {
          state.handoff = typeof record.prompt === 'string' ? record.prompt : '';
          state.result = typeof record.text === 'string' ? record.text : '';
          state.kind = STUDIO_KINDS.includes(record.kind) ? record.kind : '';
          applyInputs(record.inputs && typeof record.inputs === 'object' ? record.inputs : {});
          renderResult();
          setResultStatus(`Loaded returned ${handoffTitle(state.kind) || 'studio document'} version ${version}.`, 'ok');
          setStatus(`Loaded ${handoffTitle(state.kind) || 'studio document'} version ${version} and restored its editable inputs.`);
        }
        renderHandoff();
      });
      item.append(meta, open);
      if (record.kind === 'channel') {
        const pin = document.createElement('button');
        pin.type = 'button';
        pin.className = 'cp-mini';
        pin.textContent = 'Pin research';
        pin.addEventListener('click', () => pinResearchRecord(record));
        item.appendChild(pin);
      }
      recordsBox.appendChild(item);
    }
  };

  const generate = kind => {
    const inputs = currentInputs();
    if (kind === 'channel') {
      if (!inputs.channelProfile && !inputs.competitorUrls.length && !inputs.videoBrief) {
        setStatus('Add a channel profile, competitor URLs, or a video brief before generating channel research. A video brief is not required for initial competitor setup.', 'error');
        if (channel) channel.focus();
        return;
      }
    } else {
      if (!inputs.videoBrief) {
        setStatus('Add a video brief in the Studio (or in the Composer) before generating this handoff.', 'error');
        if (brief) brief.focus();
        return;
      }
      if (!inputs.channelProfile) {
        setStatus('Add or load the channel profile before generating script or metadata research.', 'error');
        if (channel) channel.focus();
        return;
      }
    }
    state.handoff = studioHandoff(kind, inputs);
    state.kind = kind;
    state.inputs = inputs;
    state.result = '';
    renderResult();
    setResultStatus('Run this handoff, then paste the returned result here and save it.');
    renderHandoff();
    setStatus(`${handoffTitle(kind)} handoff generated. Copy it into your agent chat, then save the returned output as a version.`);
    setRecordsStatus('Save the returned result to keep it as a new version.');
  };

  const copyHandoff = async () => {
    if (!state.handoff) return;
    const ok = await copyPrompt(state.handoff);
    setStatus(ok ? 'Handoff copied.' : 'Copy failed. Select the handoff text and copy it manually.', ok ? 'ok' : 'error');
  };

  const sessionToken = async force => {
    if (state.sessionToken && !force) return state.sessionToken;
    const data = await getJson(STUDIO_API.session);
    const token = one(data.token);
    if (!token) throw { status: 200, message: 'The local launcher returned no studio session.', reachable: true };
    state.sessionToken = token;
    return token;
  };

  const postJson = async (path, payload, signal = null) => {
    for (let attempt = 0; attempt < 2; attempt += 1) {
      const token = await sessionToken(attempt > 0);
      if (signal && signal.aborted) throw { status: 0, message: 'aborted', reachable: false, aborted: true };
      let response;
      try {
        response = await fetch(path, {
          method: 'POST',
          cache: 'no-store',
          signal: signal || undefined,
          headers: {
            Accept: 'application/json',
            'Content-Type': 'application/json',
            'X-Composer-Token': token
          },
          body: JSON.stringify(payload)
        });
      } catch (error) {
        if (error && error.name === 'AbortError') {
          throw { status: 0, message: 'aborted', reachable: false, aborted: true };
        }
        throw { status: 0, message: 'Can’t reach the local launcher.', reachable: false };
      }
      const data = await readJson(response);
      if (!response.ok) {
        if ((response.status === 401 || response.status === 403) && attempt === 0) {
          state.sessionToken = '';
          continue;
        }
        throw { status: response.status, message: data && typeof data.error === 'string' ? data.error : `HTTP ${response.status}`, reachable: response.status !== 404 && response.status !== 0 };
      }
      if (!data || typeof data !== 'object') throw { status: response.status, message: 'The local launcher returned an unexpected studio response.', reachable: true };
      state.sessionToken = token;
      return data;
    }
    throw { status: 403, message: 'The local launcher rejected the studio session.', reachable: true };
  };

  const pinCurrentProfile = async () => {
    const profile = channel ? channel.value.trim() : '';
    if (!profile) {
      setStatus('Write a channel profile before pinning it.', 'error');
      if (channel) channel.focus();
      return;
    }
    const request = ++state.profileRequest;
    try {
      const data = await postJson(STUDIO_API.profile, { channelProfile: profile });
      if (request !== state.profileRequest) return;
      const record = data.profile && typeof data.profile === 'object' ? data.profile : null;
      if (record) {
        state.pinnedProfile = record;
        applyPinnedProfile(record);
        setStatus(`Pinned channel profile version ${record.version}. Reusable across video projects.`, 'ok');
      } else {
        setStatus('Pinned the channel profile.', 'ok');
      }
      updateButtons();
    } catch (error) {
      if (request !== state.profileRequest) return;
      setStatus(studioErrorMessage(error && error.status, error && error.message), 'error');
    }
  };

  const loadPinnedProfileButton = async () => {
    if (state.pinnedProfile) {
      applyPinnedProfile(state.pinnedProfile);
      setStatus(`Loaded pinned channel profile version ${state.pinnedProfile.version}.`, 'ok');
      return;
    }
    await loadPinnedProfile({ applyPinned: true });
  };

  const saveResult = async () => {
    if (!state.result) {
      setResultStatus('Paste the returned agent output before saving a result version.', 'error');
      return;
    }
    if (!state.project) {
      setStatus('Choose a video project before saving a studio version.', 'error');
      return;
    }
    if (!state.kind || state.kind === 'profile' || state.kind === 'evidence') {
      setStatus('Generate a channel, script, or metadata handoff before saving its returned result.', 'error');
      return;
    }
    const project = state.project;
    const epoch = state.projectEpoch;
    const controller = new AbortController();
    state.writeController = controller;
    state.saving = true;
    updateButtons();
    try {
      const data = await postJson(STUDIO_API.records, {
        project,
        kind: state.kind,
        title: handoffTitle(state.kind),
        prompt: state.handoff,
        text: state.result,
        inputs: currentInputs()
      }, controller.signal);
      if (!studioScopeMatches(project, epoch, state.project, state.projectEpoch) || controller.signal.aborted) return;
      const record = data.record && typeof data.record === 'object' ? data.record : null;
      if (record) {
        if (state.kind === 'channel') {
          if (shouldAutoPinResearch(state.channelResearchRef)) {
            pinResearchRecord(record);
            setResultStatus(`Saved returned channel research version ${record.version} and pinned it for script and metadata handoffs.`, 'ok');
          } else {
            setResultStatus(`Saved returned channel research version ${record.version}; the existing pinned research stays selected until you pin another version.`, 'ok');
          }
          setStatus(`Saved channel research version ${record.version} from the returned output.`, 'ok');
        } else {
          setResultStatus(`Saved returned ${handoffTitle(state.kind)} version ${record.version}.`, 'ok');
          setStatus(`Saved ${handoffTitle(state.kind)} version ${record.version} from the returned output.`, 'ok');
        }
      } else {
        setResultStatus('Saved the returned output as a new version.', 'ok');
      }
      await loadRecords();
    } catch (error) {
      if (error && error.aborted) return;
      if (!studioScopeMatches(project, epoch, state.project, state.projectEpoch)) return;
      setResultStatus(studioErrorMessage(error && error.status, error && error.message), 'error');
    } finally {
      if (state.writeController === controller) state.writeController = null;
      if (studioScopeMatches(project, epoch, state.project, state.projectEpoch)) {
        state.saving = false;
        updateButtons();
      }
    }
  };

  const saveEvidence = async () => {
    if (!state.evidence) {
      setEvidenceStatus('Paste the Evidence appendix before saving it.', 'error');
      return;
    }
    if (!state.project) {
      setStatus('Choose a video project before saving the Evidence appendix.', 'error');
      return;
    }
    const project = state.project;
    const epoch = state.projectEpoch;
    const controller = new AbortController();
    state.writeController = controller;
    state.saving = true;
    updateButtons();
    try {
      const data = await postJson(STUDIO_API.records, {
        project,
        kind: 'evidence',
        title: handoffTitle('evidence'),
        text: state.evidence,
        inputs: currentInputs()
      }, controller.signal);
      if (!studioScopeMatches(project, epoch, state.project, state.projectEpoch) || controller.signal.aborted) return;
      const record = data.record && typeof data.record === 'object' ? data.record : null;
      setEvidenceStatus(record ? `Saved Evidence appendix version ${record.version}, independent of the script.` : 'Saved the Evidence appendix.', 'ok');
      setStatus(record ? `Saved Evidence appendix version ${record.version}; it is separate from the spoken script.` : 'Saved the Evidence appendix.', 'ok');
      await loadRecords();
    } catch (error) {
      if (error && error.aborted) return;
      if (!studioScopeMatches(project, epoch, state.project, state.projectEpoch)) return;
      setEvidenceStatus(studioErrorMessage(error && error.status, error && error.message), 'error');
    } finally {
      if (state.writeController === controller) state.writeController = null;
      if (studioScopeMatches(project, epoch, state.project, state.projectEpoch)) {
        state.saving = false;
        updateButtons();
      }
    }
  };

  const renderImportPreview = result => {
    if (!importPreview) return;
    importPreview.replaceChildren();
    if (!result || !result.ok) {
      importPreview.hidden = true;
      return;
    }
    const shown = result.sentences.slice(0, 12);
    for (const line of shown) {
      const item = document.createElement('li');
      item.className = 'cp-studio-import-line';
      const id = document.createElement('span');
      id.className = 'cp-studio-import-id';
      id.textContent = line.id;
      const text = document.createElement('span');
      text.className = 'cp-studio-import-text';
      text.textContent = line.text;
      item.append(id, text);
      importPreview.appendChild(item);
    }
    if (result.sentences.length > shown.length) {
      const more = document.createElement('li');
      more.className = 'cp-studio-import-more';
      more.textContent = `…and ${result.sentences.length - shown.length} more.`;
      importPreview.appendChild(more);
    }
    importPreview.hidden = false;
  };

  const parseImport = () => {
    const result = parseScriptText(importBox ? importBox.value : '');
    state.parsed = result;
    if (approve) approve.checked = false;
    renderImportPreview(result);
    if (!result.ok) {
      setImportStatus(result.error, 'error');
      updateButtons();
      return;
    }
    const count = result.sentences.length;
    setImportStatus(`${count} complete ${count === 1 ? 'sentence' : 'sentences'} parsed. Review them, then approve.`, 'ok');
    updateButtons();
  };

  const exportScript = async () => {
    if (!state.parsed.ok || !approve || !approve.checked) {
      setImportStatus('Parse and approve the script before exporting it.', 'error');
      return;
    }
    const project = state.project;
    const epoch = state.projectEpoch;
    const request = scriptExportRequest({
      project,
      sentences: state.parsed.sentences,
      approved: approve.checked
    });
    if (!request.ok) {
      setImportStatus(request.error, 'error');
      return;
    }
    const count = request.payload.sentences.length;
    if (typeof window.confirm === 'function') {
      const message = `Write ${count} complete ${count === 1 ? 'sentence' : 'sentences'} to the approved narration source (voice/source.json) and its derived sentence file?\n\nThis only prepares the existing narration input. It does not start narration and makes no paid calls.`;
      if (!window.confirm(message)) return;
    }
    const controller = new AbortController();
    state.writeController = controller;
    state.exporting = true;
    updateButtons();
    try {
      const data = await postJson(STUDIO_API.export, request.payload, controller.signal);
      if (!studioScopeMatches(project, epoch, state.project, state.projectEpoch) || controller.signal.aborted) return;
      if (approve) approve.checked = false;
      const noun = data.count === 1 ? 'sentence' : 'sentences';
      setImportStatus(`Exported ${data.count} ${noun} to ${data.sourceFile}. Narration was not started.`, 'ok');
      setStatus('Approved narration source exported. Start narration separately in Local narration after its own paid confirmation.', 'ok');
    } catch (error) {
      if (error && error.aborted) return;
      if (!studioScopeMatches(project, epoch, state.project, state.projectEpoch)) return;
      setImportStatus(studioErrorMessage(error && error.status, error && error.message), 'error');
    } finally {
      if (state.writeController === controller) state.writeController = null;
      if (studioScopeMatches(project, epoch, state.project, state.projectEpoch)) {
        state.exporting = false;
        updateButtons();
      }
    }
  };

  if (projectSelect) {
    projectSelect.addEventListener('change', () => {
      setProject(projectSelect.value);
      loadRecords();
    });
  }
  if (refreshProjects) refreshProjects.addEventListener('click', loadProjects);
  if (refreshRecords) refreshRecords.addEventListener('click', loadRecords);
  if (generateChannel) generateChannel.addEventListener('click', () => generate('channel'));
  if (generateScript) generateScript.addEventListener('click', () => generate('script'));
  if (generateMetadata) generateMetadata.addEventListener('click', () => generate('metadata'));
  if (copy) copy.addEventListener('click', copyHandoff);
  if (save) save.addEventListener('click', saveResult);
  if (saveEvidenceButton) saveEvidenceButton.addEventListener('click', saveEvidence);
  if (pinProfile) pinProfile.addEventListener('click', pinCurrentProfile);
  if (loadProfile) loadProfile.addEventListener('click', loadPinnedProfileButton);
  if (pinResearch) pinResearch.addEventListener('click', pinSelectedResearch);
  if (researchSelect) researchSelect.addEventListener('change', updateButtons);
  if (channel) {
    channel.addEventListener('input', () => {
      if (state.profileRef) {
        const kept = profileRefAfterEdit(
          state.profileRef,
          channel.value,
          state.pinnedProfile ? state.pinnedProfile.text : ''
        );
        if (!kept) {
          state.profileRef = null;
          setProfileStatus('Profile changed; pin it to create a new version before generating or saving.', 'error');
        }
      }
      updateButtons();
    });
  }
  if (brief) brief.addEventListener('input', updateButtons);
  if (runtime) runtime.addEventListener('input', updateButtons);
  if (competitors) competitors.addEventListener('input', updateButtons);
  if (resultBox) {
    resultBox.addEventListener('input', () => {
      state.result = resultBox.value;
      updateButtons();
    });
  }
  if (evidenceBox) {
    evidenceBox.addEventListener('input', () => {
      state.evidence = evidenceBox.value;
      updateButtons();
    });
  }
  if (thumbnails) {
    thumbnails.addEventListener('input', () => {
      syncImageReferenceOptions();
      updateButtons();
    });
  }
  if (thumbnailAuthorized) {
    thumbnailAuthorized.addEventListener('change', () => {
      syncImageReferenceOptions();
      updateButtons();
    });
  }
  if (imageAuthorized) imageAuthorized.addEventListener('change', updateButtons);
  if (importBox) {
    importBox.addEventListener('input', () => {
      if (!state.parsed.ok) return;
      state.parsed = { ok: false, sentences: [], error: '' };
      if (approve) approve.checked = false;
      renderImportPreview(null);
      setImportStatus('Script changed; parse it again before exporting.', '');
      updateButtons();
    });
  }
  if (parse) parse.addEventListener('click', parseImport);
  if (approve) approve.addEventListener('change', updateButtons);
  if (exportButton) exportButton.addEventListener('click', exportScript);

  if (panel.tagName === 'DETAILS') {
    document.addEventListener('click', event => {
      if (panel.open && !panel.contains(event.target)) panel.open = false;
    });
    document.addEventListener('keydown', event => {
      if (event.key !== 'Escape' || !panel.open) return;
      panel.open = false;
      const summary = panel.querySelector('summary');
      if (summary) summary.focus();
    });
  }

  renderHandoff();
  renderResult();
  renderEvidence();
  renderRecords();
  renderResearchOptions();
  syncImageReferenceOptions();
  setResultStatus('Run the handoff and paste the returned output here.');
  setEvidenceStatus('Paste the Evidence appendix separately from the narration.');
  setResearchStatus('No saved competitor research pinned.');
  updateButtons();
  setRecordsStatus('Checking the local launcher…');
  loadProjects();
}

if (typeof document !== 'undefined') initStudio();