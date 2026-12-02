import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  API,
  DEFAULT_IMAGE_MODEL,
  DEFAULT_SETTINGS,
  IMAGE_MODELS,
  MAX_ATTACHMENT_BYTES,
  SETTINGS_KEY,
  SETTINGS_VERSION,
  activeSettingCount,
  apiFailure,
  attachmentBlockMessage,
  attachmentSignature,
  attachmentStatusText,
  attachmentUrl,
  attachmentsBlockSend,
  briefParts,
  composePrompt,
  composeTurn,
  copyPrompt,
  copyStatusStale,
  defaultSettings,
  formatBytes,
  hasLocalPaths,
  imageChoiceConflict,
  imageConflictMessage,
  imageModelLine,
  isEnglish,
  loadSavedSettings,
  formatNarrationClock,
  narrationErrorMessage,
  narrationEstimateSeconds,
  narrationFailed,
  narrationImportedText,
  narrationLineId,
  narrationPaidText,
  narrationRequest,
  narrationScriptAlignment,
  narrationScriptTokens,
  narrationSentenceCount,
  narrationUnfinished,
  narrationVoiceLabel,
  narrationWordAt,
  narrationWordCount,
  newBriefPlan,
  normalizeTranslationSegments,
  normalizeImageModel,
  projectSlugFor,
  runtimeLine,
  sanitizeSettings,
  saveSavedSettings,
  savedSettingsPayload,
  translationErrorMessage,
  sentPromptStale,
  settingsEqual,
  settingsFromValues,
  uploadErrorMessage,
  voiceLine
} from './assets/compose.js';

const style = { name: 'Impasto Oil Painting', slug: 'impasto', cat: 'Painting & Illustration', needsImage: false, evidence: false };
const imageStyle = { name: 'Text Flash Cuts', slug: 'text-flash-cuts', cat: 'Graphic & Type', needsImage: true, evidence: false };
const evidenceStyle = { name: 'Caption News', slug: 'caption-news', cat: 'Edit & Documentary', needsImage: false, evidence: true };
const attachment = {
  name: 'farm.png',
  path: 'D:\\yt_hub\\videos\\tides-abc123\\assets\\farm.png',
  size: 2048,
  project: 'tides-abc123'
};

function memoryStorage(initial = {}) {
  const map = new Map(Object.entries(initial));
  return {
    getItem(key) { return map.has(key) ? map.get(key) : null; },
    setItem(key, value) { map.set(key, String(value)); },
    removeItem(key) { map.delete(key); },
    dump() { return Object.fromEntries(map); }
  };
}

test('blank optional settings keep the video-production defaults', () => {
  const prompt = composePrompt({}, null);
  assert.match(prompt, /Topic: not set/);
  assert.match(prompt, /Style: not chosen\. Offer two or three verified catalog styles/);
  assert.match(prompt, /styles\/README\.md/);
  assert.match(prompt, /you decide/);
  assert.match(prompt, /Video length: Auto — based on the story; no fixed target\./);
  assert.match(prompt, /Language: follow my request and the topic/);
  assert.match(prompt, /Voice: match the language of my request and topic/);
  assert.doesNotMatch(prompt, /Voice: Aaron Ralby \(clone_2698781\), the verified English default\./);
  assert.match(prompt, /Picture: 1920×1080 at 24 fps/);
  assert.match(prompt, /Subtitles: burned-in captions plus a matching \.srt\./);
  assert.match(prompt, /Storyboard: yes\./);
  assert.doesNotMatch(prompt, /storyboard=no/);
  assert.match(prompt, /Images: follow the chosen style; no image generation unless I ask\./);
  assert.match(prompt, /Image model: gpt-image-2\.6-flare \(default\)/);
  assert.match(prompt, /never starts generation/);
  assert.match(prompt, /Music: Lemo’s score and foley/);
  assert.match(prompt, /Paid generation:/);
  assert.match(prompt, /Visual look/);
  assert.match(prompt, /render the film through the style’s native path/);
  assert.doesNotMatch(prompt, /undefined|\{|\}/);
});

test('a verified style is named with its slug', () => {
  const prompt = composePrompt({ topic: 'The coffee farm my family runs', style: 'impasto' }, style);
  assert.match(prompt, /Topic: The coffee farm my family runs/);
  assert.match(prompt, /Style: Impasto Oil Painting \(impasto\)\. Read styles\/impasto\/STYLE\.md/);
  assert.doesNotMatch(prompt, /Style: not chosen/);
});

test('explicit settings replace defaults and keep the gates', () => {
  const prompt = composePrompt({
    topic: 'A short history of the pencil',
    instructions: 'Use the 1860s patent drawings.\nNo on-screen dates.',
    runtime: '2 minutes',
    language: 'French',
    voice: 'clone_fr',
    voiceName: 'Existing French Clone',
    picture: 'both',
    subtitles: 'off',
    images: 'supplied',
    music: 'supplied',
    imageModel: 'gpt-image-2.5-flare'
  }, style);
  assert.match(prompt, /Video length: target 2 minutes \(a constraint\)/);
  assert.match(prompt, /Language: French\./);
  assert.match(prompt, /Voice: Existing French Clone \(clone_fr\), an existing AI33 clone\./);
  assert.match(prompt, /--voice-name "Existing French Clone"/);
  assert.match(prompt, /do not pass the id as --voice-id/);
  assert.match(prompt, /Validate the exact name and id|Verify the exact name and id/);
  assert.match(prompt, /plus a 1080×1920 vertical version/);
  assert.match(prompt, /Subtitles: no burned-in captions; still write the matching \.srt sidecar whenever the film has narration/);
  assert.match(prompt, /Images: use the images I will supply first/);
  assert.match(prompt, /Image model: gpt-image-2\.5-flare/);
  assert.match(prompt, /Music: use the music I supply/);
  assert.match(prompt, /Storyboard: yes\./);
  assert.match(prompt, /Use the 1860s patent drawings\.\nNo on-screen dates\./);
  const board = prompt.indexOf('1. Storyboard:');
  const paid = prompt.indexOf('2. Paid generation:');
  const visual = prompt.indexOf('3. Visual look');
  assert.ok(board > -1 && paid > board && visual > paid, 'storyboard, paid gate, then visual look');
});

test('no music removes the score, soundtrack and foley but keeps essential sound effects', () => {
  const prompt = composePrompt({ music: 'none' }, style);
  assert.match(prompt, /Music: no music — no score, no soundtrack, no foley\./);
  assert.match(prompt, /Add no music bed/);
  assert.match(prompt, /do not use foley or other added sound design as a substitute/);
  assert.match(prompt, /Keep only the diegetic sound effects the picture itself requires/);
  assert.doesNotMatch(prompt, /Music: Lemo’s score and foley/);
  assert.doesNotMatch(prompt, /Music: use the music I supply/);
});

test('storyboard defaults to yes and explicit no omits only its deliverable and gate', () => {
  const on = composePrompt({}, style);
  assert.match(on, /Storyboard: yes\./);
  assert.match(on, /1\. Storyboard:/);
  assert.match(on, /2\. Paid generation:/);
  assert.match(on, /3\. Visual look/);

  const off = composePrompt({ storyboard: 'no' }, style);
  assert.match(off, /Storyboard: no \(storyboard=no; my explicit “No storyboard” choice\)\./);
  assert.match(off, /Omit the separate 6–9 key-shot storyboard deliverable and its approval gate/);
  assert.match(off, /still plan the shot list and coverage/);
  assert.match(off, /keep the paid-generation and visual-look approvals/);
  assert.doesNotMatch(off, /Storyboard: yes\./);
  assert.doesNotMatch(off, /\d\. Storyboard:/);
  assert.match(off, /1\. Paid generation: before any paid image or voice call/);
  assert.match(off, /2\. Visual look/);
});

test('no storyboard on an image style keeps the paid gate and visual look', () => {
  const prompt = composePrompt({ storyboard: 'no' }, imageStyle);
  assert.match(prompt, /still plan the shot list and image coverage/);
  assert.match(prompt, /include the planned image count in the paid-generation approval/);
  assert.doesNotMatch(prompt, /storyboard frames only/);
  assert.doesNotMatch(prompt, /after storyboard approval/);
  assert.doesNotMatch(prompt, /\d\. Storyboard:/);
  assert.match(prompt, /1\. Paid generation: before any paid image or voice call/);
  assert.match(prompt, /2\. Visual look/);
  const evidence = composePrompt({ storyboard: 'no' }, evidenceStyle);
  assert.match(evidence, /still plan the shot list and coverage from the real material/);
  assert.match(evidence, /keep the paid-generation and visual-look approvals/);
});

test('image-generation styles book their stills and conflicts are explicit', () => {
  const ready = composePrompt({ style: 'text-flash-cuts' }, imageStyle);
  assert.match(ready, /This style needs generated images/);
  assert.match(ready, /Images: this style needs generated stills/);
  const noImages = composePrompt({ style: 'text-flash-cuts', images: 'none' }, imageStyle);
  assert.match(noImages, /stop and ask me to change the style or the image plan/);
  const supplied = composePrompt({ style: 'text-flash-cuts', images: 'supplied' }, imageStyle);
  assert.match(supplied, /stop and ask me to change the style or the image plan/);
  const generated = composePrompt({ style: 'text-flash-cuts', images: 'generated', imageModel: 'gpt-image-2.6-sunburst' }, imageStyle);
  assert.match(generated, /Images: this style needs generated stills/);
  assert.match(generated, /Image model: gpt-image-2\.6-sunburst/);
  assert.match(generated, /include the image count in the paid gate/);
});

test('a generated-stills preference never starts generation by itself', () => {
  const prompt = composePrompt({ style: 'impasto', images: 'generated' }, style);
  assert.match(prompt, /preference alone never starts generation/);
  assert.match(prompt, /generate only the stills I explicitly ask for/);
  assert.match(prompt, /include them in the paid gate/);
});

test('an evidence-driven style uses real material and is never told to code-render', () => {
  const fallback = composePrompt({ style: 'caption-news' }, evidenceStyle);
  assert.match(fallback, /Images: use the real material this evidence-driven style requires/);
  assert.match(fallback, /never generate, code-render, or fabricate documentary evidence/);
  assert.match(fallback, /This is an evidence-driven style/);
  assert.doesNotMatch(fallback, /keep the film code-rendered/);
  assert.doesNotMatch(fallback, /render the film in code/);
  assert.match(fallback, /gather and use real material for this evidence-driven style/);
  assert.match(fallback, /Storyboard: yes\. Render 6–9 key shots from the real material/);
  const none = composePrompt({ style: 'caption-news', images: 'none' }, evidenceStyle);
  assert.match(none, /Images: no generated stills; use the real material the style requires/);
  const supplied = composePrompt({ style: 'caption-news', images: 'supplied' }, evidenceStyle);
  assert.match(supplied, /Images: use the real material I will supply/);
  const generated = composePrompt({ style: 'caption-news', images: 'generated' }, evidenceStyle);
  assert.match(generated, /generated stills conflict with this evidence-driven style/);
  const archive = { name: 'Archive Light Table', slug: 'archive-lighttable', cat: 'Instruments & Evidence', needsImage: false };
  const archivePrompt = composePrompt({ style: 'archive-lighttable' }, archive);
  assert.match(archivePrompt, /This is an evidence-driven style/);
  assert.match(archivePrompt, /Images: use the real material this evidence-driven style requires/);
});

test('voice choices carry the exact name and id and never silently substitute', () => {
  const selected = composePrompt({ language: 'French', voice: 'clone_fr', voiceName: 'Camille', voiceState: 'listed' }, style);
  assert.match(selected, /Voice: Camille \(clone_fr\), an existing AI33 clone\./);
  assert.match(selected, /Verify the exact name and id/);
  assert.match(selected, /--voice-name "Camille"/);
  assert.match(selected, /do not pass the id as --voice-id/);

  const missing = composePrompt({ voice: 'clone_gone', voiceName: 'Gone Voice', voiceState: 'missing' }, style);
  assert.match(missing, /Voice: Gone Voice \(clone_gone\)/);
  assert.match(missing, /live catalog check in this browser did not list this voice/);
  assert.match(missing, /never substitute another voice/i);

  const unverified = composePrompt({ voice: 'clone_new', voiceName: 'New Voice', voiceState: 'unverified' }, style);
  assert.match(unverified, /could not check the live catalog/);

  const defaultVoice = composePrompt({ voice: 'clone_2698781', voiceName: 'Aaron Ralby' }, style);
  assert.match(defaultVoice, /Voice: Aaron Ralby \(clone_2698781\)/);
  assert.match(defaultVoice, /or omit the voice for this verified default/);
});

test('exact AI33 voice names keep their internal whitespace through settings and the prompt', () => {
  const name = 'Aaron  Ralby   (Alt)';
  const values = { language: 'English', voice: 'clone_spaced', voiceName: name };
  const prompt = composePrompt(values, style);
  assert.ok(prompt.includes(`Voice: ${name} (clone_spaced), an existing AI33 clone.`));
  assert.ok(prompt.includes(`--voice-name ${JSON.stringify(name)}`));
  assert.equal(settingsFromValues(values).voice.name, name);
  assert.equal(settingsFromValues({ voice: { id: 'clone_spaced', name } }).voice.name, name);

  const storage = memoryStorage();
  const saved = saveSavedSettings(storage, values);
  assert.equal(saved.settings.voice.name, name);
  const loaded = loadSavedSettings(storage);
  assert.equal(loaded.status, 'loaded');
  assert.equal(loaded.settings.voice.name, name);
  assert.equal(loaded.settings.voice.id, 'clone_spaced');
});

test('a non-English film never falls back to the English voice', () => {
  const prompt = composePrompt({ language: 'Japanese' }, style);
  assert.doesNotMatch(prompt, /Voice: Aaron Ralby/);
  assert.match(prompt, /existing verified AI33 clone that fits Japanese/);
  assert.match(prompt, /exact names and ids/);
  assert.match(prompt, /do not default to Aaron Ralby/);
  const blank = composePrompt({ topic: '東京の喫茶店' }, style);
  assert.doesNotMatch(blank, /Voice: Aaron Ralby \(clone_2698781\), the verified English default\./);
  assert.match(blank, /match the language of my request and topic/);
  const english = composePrompt({ language: 'English' }, style);
  assert.match(english, /Voice: Aaron Ralby \(clone_2698781\), the verified English default\./);
  assert.match(english, /Verify the exact name and id/);
});

test('runtime auto is clearer and typed content-led keeps the default', () => {
  const prompt = composePrompt({ runtime: 'content-led' }, style);
  assert.match(prompt, /Video length: Auto — based on the story; no fixed target\./);
  assert.doesNotMatch(prompt, /Video length: target content-led/);
  assert.match(runtimeLine('2 minutes'), /Video length: target 2 minutes/);
  assert.match(runtimeLine('auto'), /Video length: Auto — based on the story/);
});

test('no narration is a visible choice and is stated as such', () => {
  const typed = composePrompt({ voice: 'none' }, style);
  assert.match(typed, /Voice: no narration; skip narration and the AI33 calls\./);
  const checked = composePrompt({ narration: 'off', voice: 'Aaron Ralby' }, style);
  assert.match(checked, /Voice: no narration; skip narration and the AI33 calls\./);
  assert.match(voiceLine({ narration: 'off' }), /no narration/);
});

test('subtitles off keeps the required sidecar when the film has narration', () => {
  const prompt = composePrompt({ subtitles: 'off' }, style);
  assert.match(prompt, /Subtitles: no burned-in captions/);
  assert.match(prompt, /matching \.srt sidecar whenever the film has narration/);
});

test('storyboard-first image styles approve frames before the rest', () => {
  const prompt = composePrompt({}, imageStyle);
  const frames = prompt.indexOf('1. Paid generation (storyboard frames only):');
  const board = prompt.indexOf('2. Storyboard:');
  const rest = prompt.indexOf('3. Paid generation (rest):');
  const visual = prompt.indexOf('4. Visual look');
  assert.ok(frames > -1 && board > frames && rest > board && visual > rest, 'frames, storyboard, rest, visual');
  assert.match(prompt, /this approves only the frames/);
});

test('the visual-look gate is explicit and cannot be skipped', () => {
  const prompt = composePrompt({}, style);
  assert.match(prompt, /Visual look \(always required, after the real frames exist and before the full render\)/);
  assert.match(prompt, /Render now \/ Change something \/ Stop/);
  assert.match(prompt, /Never skip this approval, even after a paid-gate opt-out, a storyboard approval, or a storyboard opt-out/);
  assert.doesNotMatch(prompt, /before the full render, show the look and wait/);
});

test('image conflicts are detected for the UI', () => {
  assert.equal(imageChoiceConflict('none', imageStyle), true);
  assert.equal(imageChoiceConflict('supplied', imageStyle), true);
  assert.equal(imageChoiceConflict('generated', imageStyle), false);
  assert.equal(imageChoiceConflict('generated', evidenceStyle), true);
  assert.equal(imageChoiceConflict('none', evidenceStyle), false);
  assert.equal(imageChoiceConflict('none', style), false);
  assert.match(imageConflictMessage(imageStyle), /needs generated images/);
  assert.match(imageConflictMessage(evidenceStyle), /evidence-driven style/);
});

test('every allowlisted image model is accepted and the bare 2.6 is not', () => {
  assert.deepEqual(IMAGE_MODELS.map(model => model.id), [
    'gpt-image-2.5',
    'gpt-image-2.5-flare',
    'gpt-image-2.5-sunburst',
    'gpt-image-2.6-flare',
    'gpt-image-2.6-sunburst'
  ]);
  for (const model of IMAGE_MODELS) assert.equal(normalizeImageModel(model.id), model.id);
  assert.equal(DEFAULT_IMAGE_MODEL, 'gpt-image-2.6-flare');
  assert.equal(normalizeImageModel('gpt-image-2.6'), DEFAULT_IMAGE_MODEL);
  assert.equal(normalizeImageModel('made-up-model'), DEFAULT_IMAGE_MODEL);
  assert.match(imageModelLine('gpt-image-2.6'), /not a verified model/);
  assert.match(imageModelLine('gpt-image-2.6'), /gpt-image-2\.6-flare \(default\)/);
  assert.match(imageModelLine('gpt-image-2.5-sunburst'), /gpt-image-2\.5-sunburst/);
  assert.throws(() => sanitizeSettings({ ...DEFAULT_SETTINGS, imageModel: 'gpt-image-2.6' }), /not verified/);
});

test('local paths typed in the brief stay intact and are not treated as uploads', () => {
  const topic = 'Use D:\\footage\\coffee farm.mov as the source.';
  const prompt = composePrompt({ topic, instructions: 'Also C:\\art\\logo.png' }, style);
  assert.ok(prompt.includes(topic));
  assert.ok(prompt.includes('C:\\art\\logo.png'));
  assert.match(prompt, /Local paths: if my topic or instructions contain a path on my machine/);
  assert.match(prompt, /Do not fetch, upload, copy, or rewrite that path/);
  assert.doesNotMatch(prompt, /Uploaded assets/);
  assert.equal(hasLocalPaths({ topic }), true);
  assert.equal(hasLocalPaths({ instructions: 'Try ~/films/coffee.mov' }), true);
  assert.equal(hasLocalPaths({ topic: 'No local file here' }), false);
});

test('uploaded assets add the project directory and absolute paths', () => {
  const prompt = composePrompt({ topic: 'Tides', projectSlug: 'tides-abc123', attachments: [attachment] }, style);
  assert.match(prompt, /Project directory: videos\/tides-abc123\//);
  assert.ok(prompt.includes('D:\\yt_hub\\videos\\tides-abc123\\assets\\farm.png'));
  assert.match(prompt, /Uploaded assets \(absolute paths on my machine\):/);
  assert.match(prompt, /do not ask me to re-upload them/);
  assert.doesNotMatch(prompt, /Local paths:/);
  const fallbackProject = composePrompt({ topic: 'Tides', attachments: [attachment] }, style);
  assert.match(fallbackProject, /Project directory: videos\/tides-abc123\//);
});

test('uploaded absolute paths keep their internal whitespace through the prompt', () => {
  const spaced = {
    name: 'farm  two.png',
    path: 'D:\\yt_hub\\videos\\tides  two\\assets\\farm  two.png',
    size: 4096,
    project: 'tides-two'
  };
  const prompt = composePrompt({ topic: 'Tides', projectSlug: 'tides-two', attachments: [spaced] }, style);
  assert.ok(prompt.includes(spaced.path));
  assert.ok(prompt.includes(`- ${spaced.path} (${spaced.name}, 4.0 KB)`));
  assert.doesNotMatch(prompt, /tides two\\assets/);
});

test('project slugs are safe, unique and fall back to a brief timestamp', () => {
  const now = Date.UTC(2026, 10, 29, 11, 30, 0);
  const slug = projectSlugFor('The Tides: A Film', { now, random: () => 0.5 });
  assert.match(slug, /^[a-z0-9][a-z0-9._-]{0,63}$/);
  assert.ok(!slug.endsWith('.'));
  assert.ok(slug.startsWith('the-tides-a-film-'));
  assert.ok(slug.length <= 64);
  const long = projectSlugFor('x'.repeat(200), { now, random: () => 0.5 });
  assert.match(long, /^[a-z0-9][a-z0-9._-]{0,63}$/);
  assert.ok(long.length <= 64);
  const fallback = projectSlugFor('東京', { now, random: () => 0.25 });
  assert.match(fallback, /^brief-\d{8}-\d{6}-[a-z0-9]+$/);
  assert.notEqual(projectSlugFor('Tides', { now, random: () => 0.1 }), projectSlugFor('Tides', { now, random: () => 0.9 }));
});

test('pending and failed attachments block send and copy until resolved', () => {
  assert.equal(attachmentsBlockSend([]), false);
  assert.equal(attachmentsBlockSend([{ status: 'done' }]), false);
  assert.equal(attachmentsBlockSend([{ status: 'queued' }]), true);
  assert.equal(attachmentsBlockSend([{ status: 'uploading' }]), true);
  assert.equal(attachmentsBlockSend([{ status: 'error' }]), true);
  assert.match(attachmentBlockMessage([{ status: 'uploading' }]), /Wait for the uploads/);
  assert.match(attachmentBlockMessage([{ status: 'error' }]), /Retry or remove/);
  assert.equal(attachmentBlockMessage([{ status: 'done' }]), '');
  assert.equal(attachmentStatusText({ status: 'queued' }), 'Waiting to upload');
  assert.equal(attachmentStatusText({ status: 'uploading' }), 'Uploading…');
  assert.equal(attachmentStatusText({ status: 'done' }), 'Uploaded');
  assert.equal(attachmentStatusText({ status: 'error', error: 'Nope' }), 'Nope');
  const doneItem = { status: 'done', server: { project: 'tides-abc123', path: attachment.path } };
  assert.equal(attachmentSignature([], 'frozen-slug'), '');
  assert.match(attachmentSignature([doneItem], 'tides-abc123'), /tides-abc123/);
});

test('upload helpers build a same-origin raw upload request', () => {
  assert.equal(MAX_ATTACHMENT_BYTES, 104857600);
  const url = attachmentUrl('my-film', 'clip one & two.mp4', 'http://127.0.0.1:8000');
  assert.ok(url.startsWith('http://127.0.0.1:8000/api/composer/attachments?'));
  const parsed = new URL(url);
  assert.equal(parsed.searchParams.get('project'), 'my-film');
  assert.equal(parsed.searchParams.get('filename'), 'clip one & two.mp4');
  assert.match(uploadErrorMessage(413), /100 MiB/);
  assert.match(uploadErrorMessage(403), /upload token/);
  assert.match(uploadErrorMessage(404), /local launcher is required/);
  assert.equal(formatBytes(104857600), '100 MB');
});

test('API 404s stay unavailable even when the body is JSON', () => {
  const catalog = apiFailure(API.catalog, 404, { error: 'composer API is unavailable' });
  assert.equal(catalog.reachable, false);
  assert.equal(catalog.unavailable, true);
  assert.equal(catalog.message, 'composer API is unavailable');
  assert.equal(apiFailure(API.session, 404, { error: 'composer API is unavailable' }).reachable, false);
  assert.equal(apiFailure(API.session, 404, null).reachable, false);
  assert.equal(apiFailure(API.attachments, 404, { error: 'not found' }).reachable, false);
  const serverError = apiFailure(API.catalog, 500, { error: 'voice catalog is unavailable' });
  assert.equal(serverError.reachable, true);
  assert.equal(serverError.unavailable, false);
  assert.equal(apiFailure(API.catalog, 0, null).reachable, false);
  assert.equal(apiFailure(API.catalog, 200, null).reachable, true);
});

test('settings save an allowlisted payload only', () => {
  const values = {
    topic: 'Do not save this topic',
    instructions: 'Do not save these instructions',
    style: 'impasto',
    runtime: '2 minutes',
    language: 'French',
    voice: 'clone_fr',
    voiceName: 'Camille',
    narration: 'off',
    picture: 'both',
    subtitles: 'off',
    images: 'supplied',
    music: 'supplied',
    imageModel: 'gpt-image-2.5',
    projectSlug: 'do-not-save',
    attachments: [attachment]
  };
  const settings = settingsFromValues(values);
  assert.deepEqual(Object.keys(settings), ['style', 'runtime', 'language', 'voice', 'narration', 'picture', 'subtitles', 'images', 'music', 'storyboard', 'imageModel']);
  assert.deepEqual(settings.voice, { id: 'clone_fr', name: 'Camille' });
  const payload = savedSettingsPayload(values);
  assert.equal(payload.version, SETTINGS_VERSION);
  assert.deepEqual(payload.settings, settings);
  const raw = JSON.stringify(payload);
  assert.doesNotMatch(raw, /Do not save|do-not-save|farm\.png|attachments|token/i);
});

test('settings round-trip through storage and corrupted data is handled', () => {
  const storage = memoryStorage();
  assert.equal(loadSavedSettings(storage).status, 'empty');
  const values = { style: 'impasto', runtime: '90 seconds', language: 'English', voice: 'clone_2698781', voiceName: 'Aaron Ralby', storyboard: 'no', imageModel: 'gpt-image-2.6-flare' };
  const saved = saveSavedSettings(storage, values);
  assert.equal(saved.ok, true);
  const loaded = loadSavedSettings(storage);
  assert.equal(loaded.status, 'loaded');
  assert.equal(loaded.settings.storyboard, 'no');
  assert.deepEqual(loaded.settings, saved.settings);
  assert.equal(settingsEqual(loaded.settings, saved.settings), true);

  const legacy = memoryStorage({ [SETTINGS_KEY]: JSON.stringify({ version: SETTINGS_VERSION, settings: { style: 'impasto' } }) });
  assert.equal(loadSavedSettings(legacy).settings.storyboard, '');

  const badStoryboard = memoryStorage({ [SETTINGS_KEY]: JSON.stringify({ version: SETTINGS_VERSION, settings: { storyboard: 'maybe' } }) });
  assert.equal(loadSavedSettings(badStoryboard).status, 'error');

  const corrupt = memoryStorage({ [SETTINGS_KEY]: '{not json' });
  const corruptResult = loadSavedSettings(corrupt);
  assert.equal(corruptResult.status, 'error');
  assert.match(corruptResult.message, /could not be read/);
  assert.equal(corrupt.getItem(SETTINGS_KEY), null);

  const wrongVersion = memoryStorage({ [SETTINGS_KEY]: JSON.stringify({ version: 0, settings: {} }) });
  assert.equal(loadSavedSettings(wrongVersion).status, 'error');

  const wrongType = memoryStorage({ [SETTINGS_KEY]: JSON.stringify({ version: SETTINGS_VERSION, settings: { runtime: 5 } }) });
  assert.equal(loadSavedSettings(wrongType).status, 'error');

  const badModel = memoryStorage({ [SETTINGS_KEY]: JSON.stringify({ version: SETTINGS_VERSION, settings: { imageModel: 'gpt-image-2.6' } }) });
  assert.equal(loadSavedSettings(badModel).status, 'error');

  const badVoice = memoryStorage({ [SETTINGS_KEY]: JSON.stringify({ version: SETTINGS_VERSION, settings: { voice: { id: 'clone_1' } } }) });
  assert.equal(loadSavedSettings(badVoice).status, 'error');

  assert.equal(loadSavedSettings(null).status, 'unavailable');
  assert.equal(loadSavedSettings({ getItem() { throw new Error('denied'); } }).status, 'unavailable');
  assert.equal(saveSavedSettings({ setItem() { throw new Error('quota'); } }, values).ok, false);
  assert.equal(saveSavedSettings(null, values).ok, false);
});

test('saved settings accept the no-music choice and reject other values', () => {
  assert.equal(settingsFromValues({ music: 'none' }).music, 'none');
  const storage = memoryStorage();
  assert.equal(saveSavedSettings(storage, { music: 'none' }).ok, true);
  assert.equal(loadSavedSettings(storage).settings.music, 'none');
  const saved = memoryStorage({ [SETTINGS_KEY]: JSON.stringify({ version: SETTINGS_VERSION, settings: { music: 'none' } }) });
  assert.equal(loadSavedSettings(saved).settings.music, 'none');
  const bad = memoryStorage({ [SETTINGS_KEY]: JSON.stringify({ version: SETTINGS_VERSION, settings: { music: 'silent' } }) });
  assert.equal(loadSavedSettings(bad).status, 'error');
});

test('saved defaults and the new-brief plan keep settings but clear the brief', () => {
  const saved = settingsFromValues({ style: 'impasto', runtime: '2 minutes', voice: 'clone_fr', voiceName: 'Camille', storyboard: 'no', imageModel: 'gpt-image-2.5' });
  const plan = newBriefPlan(saved);
  assert.equal(plan.settings.storyboard, 'no');
  assert.equal(plan.topic, '');
  assert.equal(plan.instructions, '');
  assert.equal(plan.prompt, '');
  assert.deepEqual(plan.attachments, []);
  assert.equal(plan.projectSlug, '');
  assert.equal(plan.emptyState, true);
  assert.equal(plan.transcript, false);
  assert.deepEqual(plan.settings, saved);
  const defaults = newBriefPlan(null);
  assert.deepEqual(defaults.settings, defaultSettings());
  assert.equal(defaults.settings.imageModel, DEFAULT_IMAGE_MODEL);
});

test('copy status resets after a failed copy when the prompt changes', () => {
  assert.equal(copyStatusStale(true, 'new prompt', 'old prompt'), true);
  assert.equal(copyStatusStale(false, 'new prompt', 'old prompt'), false);
  assert.equal(copyStatusStale(true, 'same prompt', 'same prompt'), false);
});

test('copy is blocked while the sent brief or its attachments are stale', () => {
  assert.equal(sentPromptStale(false, 'brief-b', 'brief-a', 'att-b', 'att-a'), false);
  assert.equal(sentPromptStale(true, 'brief-a', 'brief-a', 'att-a', 'att-a'), false);
  assert.equal(sentPromptStale(true, 'brief-b', 'brief-a', 'att-a', 'att-a'), true);
  assert.equal(sentPromptStale(true, 'brief-a', 'brief-a', 'att-b', 'att-a'), true);
  assert.equal(sentPromptStale(true, 'brief-b', 'brief-a', 'att-b', 'att-a'), true);
});

test('copyPrompt uses the clipboard when it works', async () => {
  let copied = '';
  const ok = await copyPrompt('prompt text', {
    navigator: { clipboard: { writeText: async text => { copied = text; } } }
  });
  assert.equal(ok, true);
  assert.equal(copied, 'prompt text');
});

test('copyPrompt falls back when the clipboard is denied', async () => {
  let removed = false;
  const area = {
    value: '', style: {}, setAttribute() {}, select() {}, setSelectionRange() {},
    remove() { removed = true; }
  };
  const body = { appendChild() {} };
  const document = {
    body, documentElement: body,
    createElement() { return area; },
    execCommand() { return true; }
  };
  const ok = await copyPrompt('fallback text', {
    navigator: { clipboard: { writeText: async () => { throw new Error('denied'); } } },
    document
  });
  assert.equal(ok, true);
  assert.equal(area.value, 'fallback text');
  assert.equal(removed, true);
});

test('copyPrompt reports failure instead of pretending', async () => {
  const body = { appendChild() {} };
  const document = {
    body, documentElement: body,
    createElement() { return { value: '', style: {}, setAttribute() {}, select() {}, remove() {} }; },
    execCommand() { return false; }
  };
  const ok = await copyPrompt('text', {
    navigator: { clipboard: { writeText: async () => { throw new Error('denied'); } } },
    document
  });
  assert.equal(ok, false);
});

test('the composer only calls the same-origin local service', () => {
  const source = readFileSync(new URL('./assets/compose.js', import.meta.url), 'utf8');
  assert.equal(API.catalog, '/api/composer/catalog');
  assert.equal(API.session, '/api/composer/session');
  assert.equal(API.attachments, '/api/composer/attachments');
  assert.equal(API.projects, '/api/composer/projects');
  assert.equal(API.narration, '/api/composer/narration');
  assert.equal(API.narrationStatus, '/api/composer/narration/status');
  assert.equal(API.narrationSource, '/api/composer/narration/source');
  assert.equal(API.narrationStop, '/api/composer/narration/stop');
  assert.equal(API.narrationTakes, '/api/composer/narration/takes');
  assert.equal(API.narrationAudio, '/api/composer/narration/audio');
  assert.equal(API.narrationTranslation, '/api/composer/narration/translation');
  assert.equal(API.narrationTranslate, '/api/composer/narration/translate');
  assert.doesNotMatch(source, /https?:\/\//);
  assert.doesNotMatch(source, /a6api|ai33\.pro|images\/generations|text-to-speech/i);
  assert.doesNotMatch(source, /A6_API|AI33_API/);
  assert.doesNotMatch(source, /XMLHttpRequest|WebSocket|EventSource|sendBeacon/);
  assert.doesNotMatch(source, /fakepath/i);
  assert.match(source, /body: item\.file/);
  assert.match(source, /application\/octet-stream/);
  assert.match(source, /X-Composer-Token/);
  assert.equal((source.match(/saveSavedSettings\(storage, readValues/g) || []).length, 1, 'settings save only from the explicit button');
  assert.match(source, /saveButton\.addEventListener\('click'/);
  assert.match(source, /sentPromptStale\(state\.sent/);
  assert.match(source, /copyButton\.disabled = .*stale/);
  assert.match(source, /setAttribute\('aria-disabled', 'true'\)/);
  assert.match(source, /apiFailure\(path, response\.status, data\)/);
  assert.match(source, /attachButton\.disabled = state\.service === 'offline'/);
  assert.match(source, /X-Composer-Token'/);
  assert.match(source, /sourceRevision/);
  assert.match(source, /narrationSource/);
  assert.match(source, /narrationStop/);
  assert.match(source, /narrationTakes/);
  assert.match(source, /narrationAudio/);
  assert.match(source, /Stop after current line/);
  assert.match(source, /narrationWordAt/);
  assert.doesNotMatch(source, /Cancel job|Cancel narration/i);
});

test('narration helpers count sentences and name the exact paid voice', () => {
  const lines = [
    { id: 'l001', text: ' One sentence. ' },
    { id: 'l002', text: '' },
    { id: 'l003', text: 'Two.' }
  ];
  assert.equal(narrationSentenceCount(lines), 2);
  assert.equal(narrationSentenceCount([]), 0);
  assert.equal(narrationVoiceLabel({ id: 'clone_2698781', name: 'Aaron Ralby' }), 'Aaron Ralby (clone_2698781)');
  assert.equal(narrationVoiceLabel({ id: 'clone_x', name: '' }), 'clone_x');
  assert.equal(narrationVoiceLabel({}), 'the selected voice');
  assert.equal(narrationPaidText(1, { id: 'clone_x', name: 'Voice X' }), '1 line · Voice X (clone_x)');
  assert.equal(narrationPaidText(3, { id: 'clone_x', name: 'Voice X' }), '3 lines · Voice X (clone_x)');
  assert.equal(narrationWordCount('One two three.'), 3);
  assert.equal(narrationWordCount("Don't stop."), 2);
  assert.equal(narrationEstimateSeconds(26), 10);
  assert.equal(formatNarrationClock(0), '0:00');
  assert.equal(formatNarrationClock(65), '1:05');
});

test('legacy saved lines become editable source text instead of a blank editor', () => {
  const lines = Array.from({ length: 36 }, (_, index) => ({
    id: `l${String(index + 1).padStart(3, '0')}`,
    text: `Sentence ${index + 1} has enough words to stand alone.`
  }));
  const text = narrationImportedText(lines);
  assert.equal((text.match(/Sentence /g) || []).length, 36);
  assert.match(text, /^Sentence 1 /);
  assert.match(text, /Sentence 36 /);
  assert.equal(narrationImportedText(null), '');
  assert.equal(narrationImportedText([{ text: ' A ' }, { text: '' }, { text: 'B.' }]), 'A B.');
});

test('translation errors say when A6 is unavailable without a token', () => {
  assert.match(translationErrorMessage({ status: 0 }), /local launcher/i);
  assert.match(translationErrorMessage({ status: 404 }), /no A6 translation endpoint/i);
  assert.match(translationErrorMessage({ status: 503, message: 'A6_API is not set; Sinhala translation is unavailable.' }), /A6_API/);
  assert.equal(translationErrorMessage({ status: 502, message: 'A6 rejected the API key.' }), 'A6 rejected the API key.');
  assert.doesNotMatch(translationErrorMessage({ status: 503, message: 'A6_API is not set.' }), /Bearer|sk-/);
});

test('narration requests carry an exact paid confirmation and no token', () => {
  const request = narrationRequest({
    project: ' film ',
    lines: [
      { id: 'l001', text: ' First. ' },
      { id: 'l002', text: 'Second.', speed: 0.9 }
    ],
    voice: { id: 'clone_2698781', name: 'Aaron Ralby' },
    sourceRevision: ' rev-1 ',
    noAsr: true
  });
  assert.deepEqual(request, {
    project: 'film',
    sourceRevision: 'rev-1',
    voice: { id: 'clone_2698781', name: 'Aaron Ralby' },
    noAsr: true,
    confirm: { sentences: 2, voiceId: 'clone_2698781', voiceName: 'Aaron Ralby' }
  });
  assert.equal(Object.prototype.hasOwnProperty.call(request, 'token'), false);
  assert.equal(JSON.stringify(request).includes('AI33'), false);
  const retry = narrationRequest({
    project: 'film',
    lines: [{ id: 'l001', text: 'One.' }, { id: 'l002', text: 'Two.' }],
    voice: { id: 'clone_x', name: 'Voice X' },
    sourceRevision: 'rev-2',
    onlyIds: ['l002'],
    retryIds: ['l002']
  });
  assert.deepEqual(retry.onlyIds, ['l002']);
  assert.deepEqual(retry.retryIds, ['l002']);
  assert.equal(retry.confirm.sentences, 1);
});

test('narration review helpers find unfinished lines and word timings', () => {
  const lines = [
    { id: 'l001', text: 'One.' },
    { id: 'l002', text: 'Two.' },
    { id: 'l003', text: 'Three.' }
  ];
  const takes = [
    { id: 'l001', audio: true, status: 'complete', asr: { match: true } },
    { id: 'l002', audio: false, status: 'failed' },
    { id: 'l003', audio: true, status: 'complete', asr: { error: 'ASR failed' } }
  ];
  assert.deepEqual(narrationUnfinished(lines, takes), ['l002', 'l003']);
  assert.deepEqual(narrationFailed(lines, takes), ['l002']);
  const words = [['First', 0, 0.4], ['second', 0.4, 0.9], ['third', 1.2, 1.6]];
  assert.equal(narrationWordAt(words, 0.2), 0);
  assert.equal(narrationWordAt(words, 0.6), 1);
  assert.equal(narrationWordAt(words, 1.0), -1);
  assert.equal(narrationWordAt(words, 1.3), 2);
  assert.equal(narrationWordAt(words, 9), -1);
});

test('script words align greedily to Whisper word timings', () => {
  const script = 'Well, hello world again.';
  const words = [
    ['Well,', 0, 0.2],
    ['hello', 0.2, 0.5],
    ['wurld', 0.5, 0.8],
    ['again', 0.9, 1.2]
  ];
  assert.deepEqual(narrationScriptAlignment(script, words), [0, 1, -1, 3]);
  assert.equal(narrationScriptTokens(script).length, 4);
  assert.equal(narrationScriptTokens("Don't stop, now.").length, 3);
  assert.deepEqual(narrationScriptAlignment('One two three', []), []);
  assert.deepEqual(
    narrationScriptAlignment('One three', [['one', 0, 0.2], ['two', 0.2, 0.4], ['three', 0.4, 0.6]]),
    [0, -1, 1]
  );
  assert.deepEqual(
    narrationScriptAlignment('One two', [['ONE', 0, 0.2], ['two!', 0.2, 0.4]]),
    [0, 1]
  );
  assert.deepEqual(
    narrationScriptAlignment('One two', [
      ['um', 0, 0.1],
      ['one', 0.1, 0.3],
      ['two', 0.3, 0.5]
    ]),
    [-1, 0, 1]
  );
});

test('translation segments stay tied to stable source line ids', () => {
  const lines = [
    { id: 'l001', text: 'One.' },
    { id: 'l002', text: 'Two.' }
  ];
  assert.deepEqual(
    normalizeTranslationSegments([
      { id: 'l002', text: ' දෙක ' },
      { id: 'bad/id', text: 'unsafe' },
      { id: 'l001', text: ' එක ' },
      { id: 'l001', text: 'duplicate' }
    ], lines),
    [
      { id: 'l001', text: 'එක' },
      { id: 'l002', text: 'දෙක' }
    ]
  );
  assert.deepEqual(normalizeTranslationSegments([{ id: 'l003', text: 'x' }], lines), []);
  assert.deepEqual(
    normalizeTranslationSegments([{ id: 'l001', text: 'x' }], []),
    [{ id: 'l001', text: 'x' }]
  );
});

test('narration review compares English and Sinhala with line-targeted words', () => {
  const source = readFileSync(new URL('./assets/compose.js', import.meta.url), 'utf8');
  assert.match(source, /English script/);
  assert.match(source, /Sinhala translation/);
  assert.match(source, /Local transcript/);
  assert.match(source, /dataset\.translationLineId/);
  assert.match(source, /dataset\.scriptIndex/);
  assert.match(source, /dataset\.wordIndex/);
  assert.match(source, /cp-take-heard/);
  assert.match(source, /narrationTranslationLines\.hidden = !hasSegments/);
  assert.match(source, /narrationTranslationText\.textContent = hasSegments \? '' : translation\.output/);
  const render = source.slice(
    source.indexOf('const renderNarrationTakes'),
    source.indexOf('const updateNarrationTakeState')
  );
  assert.match(render, /grid\.append\(script, sinhala\)/);
  assert.match(render, /row\.append\(head, grid, heard\)/);
  assert.doesNotMatch(render, /grid\.append\(script, heard\)/);
});

test('narration line ids avoid collisions and stay safe', () => {
  assert.equal(narrationLineId([]), 'l001');
  assert.equal(narrationLineId([{ id: 'l001' }, { id: 'l003' }]), 'l002');
  assert.equal(narrationLineId([{ id: 'l001' }, { id: 'l002' }]), 'l003');
});

test('narration errors distinguish a running job from a transport failure', () => {
  assert.match(narrationErrorMessage(0), /reach the local launcher/);
  assert.match(narrationErrorMessage(403), /narration session/);
  assert.equal(narrationErrorMessage(409), 'Another narration job is already running. Wait for it to finish.');
  assert.equal(narrationErrorMessage(400, 'bad lines'), 'bad lines');
  assert.match(narrationErrorMessage(503), /helper is unavailable/);
});

test('the typed brief and its instructions drive the chat turn', () => {
  const parts = briefParts({ topic: '  A coffee farm\r\n  my family runs ', instructions: 'Warm, quiet.\nNo dates.' });
  assert.equal(parts.topic, 'A coffee farm\n  my family runs');
  assert.equal(parts.instructions, 'Warm, quiet.\nNo dates.');
  assert.equal(parts.hasBrief, true);
  assert.equal(briefParts({ topic: '   ' }).hasBrief, false);
  const turn = composeTurn({ topic: 'A pencil’s history' }, style);
  assert.equal(turn.ok, true);
  assert.equal(turn.hint, '');
  assert.match(turn.prompt, /Topic: A pencil’s history/);
  assert.equal(turn.brief.topic, 'A pencil’s history');
});

test('an empty brief is refused with a hint instead of a prompt', () => {
  const turn = composeTurn({ topic: '' }, style);
  assert.equal(turn.ok, false);
  assert.equal(turn.prompt, '');
  assert.equal(turn.hint, 'Add a brief first.');
});

test('the settings badge counts every non-default choice', () => {
  assert.equal(activeSettingCount({}), 0);
  assert.equal(activeSettingCount({ style: 'impasto', narration: 'off' }), 2);
  assert.equal(activeSettingCount({ instructions: 'Warm, quiet.', style: 'impasto' }), 2);
  assert.equal(activeSettingCount({ runtime: '90 seconds', language: 'French', images: 'generated' }), 3);
  assert.equal(activeSettingCount({ imageModel: 'gpt-image-2.6-flare' }), 0);
  assert.equal(activeSettingCount({ imageModel: 'gpt-image-2.5' }), 1);
  assert.equal(activeSettingCount({ storyboard: '' }), 0);
  assert.equal(activeSettingCount({ storyboard: 'no' }), 1);
});

test('language helpers keep English and other languages distinct', () => {
  assert.equal(isEnglish('English'), true);
  assert.equal(isEnglish('en-GB'), true);
  assert.equal(isEnglish('French'), false);
  assert.equal(isEnglish(''), false);
});
