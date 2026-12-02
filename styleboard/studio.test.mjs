import test from 'node:test';
import assert from 'node:assert/strict';

import {
  STUDIO_IMAGE_MODELS,
  channelHandoff,
  clearProjectState,
  handoffTitle,
  metadataHandoff,
  normalizeStudioInputs,
  parseScriptText,
  profileRefAfterEdit,
  researchStatusFor,
  runtimeTargetPlan,
  scriptExportRequest,
  scriptHandoff,
  shouldAutoPinResearch,
  studioButtonState,
  studioHandoff,
  studioRuntimeTarget,
  studioScopeMatches
} from './assets/studio.js';

const inputs = {
  channelProfile: 'Garden Lab is a channel about small-space food growing.',
  videoBrief: 'A nine-minute video about growing tomatoes in buckets.',
  competitorUrls: 'https://www.youtube.com/@one\nhttps://www.youtube.com/@two',
  thumbnailRefs: 'D:\\refs\\one.jpg\nhttps://example.com/two.jpg',
  thumbnailAuthorized: false,
  imageReferenceAuthorized: false,
  imageReference: ''
};

const authorizedInputs = {
  ...inputs,
  thumbnailAuthorized: true,
  imageReferenceAuthorized: true,
  imageReference: 'D:\\refs\\chosen.jpg',
  channelProfileId: 'rec_abc12345',
  channelProfileVersion: 2,
  channelProfileRevision: 'a'.repeat(64)
};

const A6_IDS = [
  'gpt-image-2.5',
  'gpt-image-2.5-flare',
  'gpt-image-2.5-sunburst',
  'gpt-image-2.6-flare',
  'gpt-image-2.6-sunburst'
];

test('the studio exposes only the five verified A6 image models', () => {
  assert.deepEqual(STUDIO_IMAGE_MODELS.map(model => model.id), A6_IDS);
  assert.ok(STUDIO_IMAGE_MODELS.every(model => model.name.startsWith('GPT Image')));
});

test('inputs are normalized into bounded lists and explicit authorizations', () => {
  const value = normalizeStudioInputs({
    channelProfile: '  Garden Lab\nchannel  ',
    videoBrief: 'A brief.\nSecond line.',
    competitorUrls: ' https://one.example \n\nhttps://two.example\n',
    thumbnailRefs: 'ref-a.jpg\r\nref-b.jpg',
    thumbnailAuthorized: true,
    imageReferenceAuthorized: true,
    imageReference: '  D:\\refs\\chosen.jpg  ',
    channelProfileId: '  rec_abc12345 ',
    channelProfileVersion: '2',
    channelProfileRevision: 'a'.repeat(64)
  });
  assert.equal(value.channelProfile, 'Garden Lab\nchannel');
  assert.equal(value.videoBrief, 'A brief.\nSecond line.');
  assert.deepEqual(value.competitorUrls, ['https://one.example', 'https://two.example']);
  assert.deepEqual(value.thumbnailRefs, ['ref-a.jpg', 'ref-b.jpg']);
  assert.equal(value.thumbnailAuthorized, true);
  assert.equal(value.imageReferenceAuthorized, true);
  assert.equal(value.imageReference, 'D:\\refs\\chosen.jpg');
  assert.equal(value.channelProfileId, 'rec_abc12345');
  assert.equal(value.channelProfileVersion, 2);
  assert.equal(value.channelProfileRevision, 'a'.repeat(64));
});

test('array inputs from saved records keep one reference per line', () => {
  const value = normalizeStudioInputs({
    competitorUrls: ['https://one.example', ' https://two.example '],
    thumbnailRefs: ['ref-a.jpg']
  });
  assert.deepEqual(value.competitorUrls, ['https://one.example', 'https://two.example']);
  assert.deepEqual(value.thumbnailRefs, ['ref-a.jpg']);
});

test('channel research handoff requires the agent to run YouTube MCP and withholds unauthorised references', () => {
  const prompt = channelHandoff(inputs);
  assert.match(prompt, /YouTube MCP is the primary source for channel and video metadata and transcripts/i);
  assert.match(prompt, /resolve the channel/i);
  assert.match(prompt, /recent and popular videos/i);
  assert.match(prompt, /video details and summaries/i);
  assert.match(prompt, /transcripts? in the original language/i);
  assert.match(prompt, /recent and popular mix of 2–3 videos per competitor/i);
  assert.match(prompt, /Browser Neo/i);
  assert.match(prompt, /TinyFish/i);
  assert.match(prompt, /Keyword Planner only if it is available/i);
  assert.match(prompt, /US market, low competition, and more than 10,000 monthly searches/i);
  assert.match(prompt, /never fabricate/i);
  assert.match(prompt, /disclose/i);
  assert.match(prompt, /timestamps only when the transcript provides them/i);
  assert.match(prompt, /competitor inspiration only/i);
  assert.match(prompt, /do not copy/i);
  assert.match(prompt, /Garden Lab is a channel/);
  assert.match(prompt, /https:\/\/www\.youtube\.com\/@one/);
  assert.match(prompt, /Competitor thumbnail references: withheld/i);
  assert.doesNotMatch(prompt, /D:\\refs\\one\.jpg/);
  assert.doesNotMatch(prompt, /https:\/\/example\.com\/two\.jpg/);
  assert.match(prompt, /No image-generation authorization is granted/i);
  assert.doesNotMatch(prompt, /do not call YouTube MCP/i);
  assert.match(prompt, /must run the read-only research tools/i);
  for (const id of A6_IDS) assert.ok(prompt.includes(id), `missing ${id}`);
  assert.doesNotMatch(prompt, /Gemini 2\.[56]/i);
  assert.match(prompt, /channel research brief/i);
});

test('initial competitor setup works without a video brief and researches channel thumbnails', () => {
  const prompt = channelHandoff({
    channelProfile: 'Garden Lab is a channel about small-space food growing.',
    competitorUrls: 'https://www.youtube.com/@one',
    thumbnailAuthorized: false,
    imageReferenceAuthorized: false
  });
  assert.match(prompt, /No video brief is set/i);
  assert.match(prompt, /initial competitor setup/i);
  assert.match(prompt, /two or three thumbnails/i);
  assert.match(prompt, /from each competitor channel/i);
  assert.match(prompt, /youtube_video_details/i);
  assert.match(prompt, /youtube_video_summary/i);
  assert.match(prompt, /youtube_transcript/i);
  assert.match(prompt, /Browser Neo/i);
  assert.match(prompt, /never download, copy, or reproduce/i);
  assert.doesNotMatch(prompt, /Add a video brief/i);
});

test('channel thumbnail wording requires both authorization and references', () => {
  const unauthorised = channelHandoff({ ...inputs, thumbnailAuthorized: false });
  assert.match(unauthorised, /No usable user thumbnail references are supplied/i);
  assert.doesNotMatch(unauthorised, /Use the supplied thumbnail references only as analysis context/i);
  const authorized = channelHandoff(authorizedInputs);
  assert.match(authorized, /Use the supplied thumbnail references only as analysis context/i);
  assert.doesNotMatch(authorized, /No usable user thumbnail references are supplied/i);
  const authorizedWithoutRefs = channelHandoff({ ...authorizedInputs, thumbnailRefs: '' });
  assert.match(authorizedWithoutRefs, /No usable user thumbnail references are supplied/i);
});

test('script and metadata handoffs consume the saved competitor research by reference and content', () => {
  const researchText = 'Saved competitor research: channel one opens with a cold open, channel two uses lists.';
  const pinned = {
    ...authorizedInputs,
    channelResearchId: 'rec_research1',
    channelResearchVersion: 3,
    channelResearchRevision: 'b'.repeat(64),
    channelResearchText: researchText
  };
  for (const prompt of [scriptHandoff(pinned), metadataHandoff(pinned)]) {
    assert.match(prompt, /Saved competitor research \(pinned\)/);
    assert.match(prompt, /kind: channel/);
    assert.match(prompt, /id: rec_research1/);
    assert.match(prompt, /version: 3/);
    assert.match(prompt, new RegExp(`revision: ${'b'.repeat(64)}`));
    assert.match(prompt, new RegExp(researchText.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')));
    assert.match(prompt, /Channel profile ID: rec_abc12345/);
    assert.match(prompt, /revision a/);
  }
});

test('the script handoff uses the script and humanizer skills and checks the runtime target', () => {
  const prompt = scriptHandoff({ ...inputs, runtimeTarget: '9 minutes' });
  assert.match(prompt, /\/voiceover-script/);
  assert.match(prompt, /\/humanizer/);
  assert.match(prompt, /Target runtime: 9 minutes \(about 1,350 words/i);
  assert.match(prompt, /2\.5 English words per second|150 words per minute/i);
  assert.match(prompt, /more than 10 percent|10%/i);
  assert.match(prompt, /estimated runtime/i);
  assert.match(prompt, /Evidence appendix/i);
  assert.match(prompt, /separate/i);
});

test('the metadata handoff uses the metadata skill and carries the runtime and research pins', () => {
  const prompt = metadataHandoff({
    ...inputs,
    runtimeTarget: '1,350 words',
    channelResearchId: 'rec_research1',
    channelResearchVersion: 3,
    channelResearchRevision: 'b'.repeat(64),
    channelResearchText: 'Saved competitor research content.'
  });
  assert.match(prompt, /\/youtube-metadata/);
  assert.match(prompt, /Target runtime: 1,350 words/);
  assert.match(prompt, /Saved competitor research \(pinned\)/);
  assert.match(prompt, /rec_research1/);
});

test('runtime targets expose an estimated words or minutes plan', () => {
  assert.deepEqual(runtimeTargetPlan('9 minutes'), {
    ok: true,
    label: '9 minutes',
    minutes: 9,
    words: 1350
  });
  assert.deepEqual(runtimeTargetPlan('1,350 words'), {
    ok: true,
    label: '1,350 words',
    minutes: 9,
    words: 1350
  });
  assert.equal(runtimeTargetPlan('about ten minutes').ok, false);
  assert.equal(runtimeTargetPlan('').ok, false);
});

test('the studio runtime target falls back to the composer runtime only when blank', () => {
  assert.equal(studioRuntimeTarget('', '2 minutes'), '2 minutes');
  assert.equal(studioRuntimeTarget('   ', '2 minutes'), '2 minutes');
  assert.equal(studioRuntimeTarget(' 9 minutes ', '2 minutes'), '9 minutes');
  assert.equal(studioRuntimeTarget('', ''), '');
});

test('applying a record without pinned research resets the research status', () => {
  assert.deepEqual(researchStatusFor(null), {
    text: 'No saved competitor research pinned.',
    kind: ''
  });
  assert.deepEqual(researchStatusFor({ id: 'rec_research1', version: 3 }), {
    text: 'Pinned competitor research rec_research1 version 3.',
    kind: 'ok'
  });
});

test('saving channel research keeps an explicit pin instead of auto-pinning', () => {
  assert.equal(shouldAutoPinResearch(null), true);
  assert.equal(shouldAutoPinResearch({ id: 'rec_research1', version: 3, revision: 'b'.repeat(64) }), false);
});

test('button availability reflects the inputs that exist', () => {
  let state = studioButtonState({});
  assert.equal(state.generateChannel, false);
  assert.equal(state.generateScript, false);
  assert.equal(state.generateMetadata, false);
  assert.equal(state.saveResult, false);
  assert.equal(state.saveEvidence, false);
  state = studioButtonState({
    project: 'film',
    kind: 'channel',
    channelProfile: 'Garden Lab',
    competitorUrls: 'https://www.youtube.com/@one',
    result: 'Returned channel research.'
  });
  assert.equal(state.generateChannel, true);
  assert.equal(state.generateScript, false);
  assert.equal(state.generateMetadata, false);
  assert.equal(state.saveResult, true);
  assert.equal(state.saveEvidence, false);
  state = studioButtonState({
    project: 'film',
    channelProfile: 'Garden Lab',
    videoBrief: 'Tomatoes in buckets.',
    evidence: 'Claim | Source | Retrieved'
  });
  assert.equal(state.generateScript, true);
  assert.equal(state.generateMetadata, true);
  assert.equal(state.saveEvidence, true);
});

test('editing a loaded profile invalidates a stale profile pin', () => {
  const ref = { id: 'rec_abc12345', version: 2, revision: 'a'.repeat(64) };
  assert.equal(profileRefAfterEdit(ref, 'Garden Lab edited', 'Garden Lab pinned'), null);
  assert.deepEqual(profileRefAfterEdit(ref, 'Garden Lab pinned', 'Garden Lab pinned'), ref);
  assert.equal(profileRefAfterEdit(null, 'Garden Lab', 'Garden Lab'), null);
});

test('authorised thumbnail and single-image references are included explicitly', () => {
  const prompt = channelHandoff(authorizedInputs);
  assert.match(prompt, /Authorized competitor thumbnail references/i);
  assert.match(prompt, /D:\\refs\\one\.jpg/);
  assert.match(prompt, /https:\/\/example\.com\/two\.jpg/);
  assert.match(prompt, /D:\\refs\\chosen\.jpg/);
  assert.match(prompt, /single reference image/i);
  assert.match(prompt, /paid gate/i);
  assert.match(prompt, /authorized/i);
});

test('a competitor image reference is withheld without thumbnail authorization', () => {
  const prompt = channelHandoff({
    ...inputs,
    imageReferenceAuthorized: true,
    imageReference: 'D:\\refs\\one.jpg',
    thumbnailAuthorized: false
  });
  assert.doesNotMatch(prompt, /D:\\refs\\one\.jpg/);
  assert.match(prompt, /without confirmed thumbnail authorization/i);
  assert.match(prompt, /do not use or send it/i);
});

test('handoffs preserve the pinned channel profile identity', () => {
  const prompt = channelHandoff(authorizedInputs);
  assert.match(prompt, /Channel profile ID: rec_abc12345/);
  assert.match(prompt, /pinned version 2/i);
  assert.match(prompt, new RegExp(`revision ${'a'.repeat(64)}`));
});

test('keyword requirements direct natural use and a no-qualifying-terms outcome', () => {
  const script = scriptHandoff(inputs);
  const metadata = metadataHandoff(inputs);
  assert.match(script, /qualifying keyword naturally in the spoken narration/i);
  assert.match(script, /no qualifying term/i);
  assert.match(metadata, /naturally in the title and description/i);
  assert.match(metadata, /no qualifying terms/i);
  assert.match(metadata, /do not invent keyword metrics/i);
});

test('thumbnail prompt text is allowed even when image generation is not authorised', () => {
  const prompt = metadataHandoff(inputs);
  assert.match(prompt, /Three distinct thumbnail prompts/i);
  assert.match(prompt, /thumbnail prompts? (?:are|is) (?:text-only|allowed)|may still write thumbnail prompts/i);
  assert.match(prompt, /No image-generation authorization is granted/i);
  assert.doesNotMatch(prompt, /do not propose, request, or start generated stills/i);
});

test('project scope guards ignore responses from an older project or epoch', () => {
  assert.equal(studioScopeMatches('film', 3, 'film', 3), true);
  assert.equal(studioScopeMatches('film', 3, 'other', 3), false);
  assert.equal(studioScopeMatches('film', 3, 'film', 4), false);
});

test('clearing a project view removes project-scoped work but keeps the project id', () => {
  const cleared = clearProjectState({
    project: 'film',
    handoff: 'old handoff',
    kind: 'channel',
    inputs: { channelProfile: 'old' },
    records: [{ version: 1 }],
    parsed: { ok: true, sentences: [{ id: 'l001', text: 'One.' }] },
    saving: true,
    exporting: true
  });
  assert.equal(cleared.project, 'film');
  assert.equal(cleared.handoff, '');
  assert.equal(cleared.kind, '');
  assert.equal(cleared.inputs, null);
  assert.deepEqual(cleared.records, []);
  assert.equal(cleared.parsed.ok, false);
  assert.deepEqual(cleared.parsed.sentences, []);
  assert.equal(cleared.saving, false);
  assert.equal(cleared.exporting, false);
});

test('script research handoff asks for spoken narration only', () => {
  const prompt = scriptHandoff(inputs);
  assert.match(prompt, /spoken narration only/i);
  assert.match(prompt, /Do not produce titles, descriptions, tags, chapters, thumbnail copy, sources, or metadata/i);
  assert.match(prompt, /complete sentences/i);
  assert.match(prompt, /one sentence per line/i);
  assert.match(prompt, /YouTube MCP is the primary source for channel and video metadata and transcripts/i);
  assert.match(prompt, /recent and popular mix of 2–3 videos per competitor/i);
  assert.match(prompt, /Browser Neo/i);
  assert.match(prompt, /TinyFish/i);
  assert.match(prompt, /Keyword Planner only if it is available/i);
  assert.match(prompt, /US market, low competition, and more than 10,000 monthly searches/i);
  assert.match(prompt, /timestamps only when the transcript provides them/i);
  assert.match(prompt, /competitor inspiration only/i);
  assert.match(prompt, /never fabricate/i);
  assert.match(prompt, /Competitor thumbnail references: withheld/i);
  assert.doesNotMatch(prompt, /D:\\refs\\one\.jpg/);
  assert.match(prompt, /must run the read-only research tools/i);
  assert.doesNotMatch(prompt, /do not call YouTube MCP/i);
  for (const id of A6_IDS) assert.ok(prompt.includes(id), `missing ${id}`);
  assert.doesNotMatch(prompt, /Gemini 2\.[56]/i);
  assert.doesNotMatch(prompt, /metadata packet/i);
});

test('metadata handoff is required, distinct and carries the metadata contract', () => {
  const prompt = metadataHandoff(inputs);
  assert.match(prompt, /Metadata is required and distinct from the narration/i);
  assert.match(prompt, /do not paste the narration/i);
  assert.match(prompt, /100 characters or fewer/i);
  assert.match(prompt, /5000 characters or fewer/i);
  assert.match(prompt, /500 characters in total, comma-separated/i);
  assert.match(prompt, /pinned comment/i);
  assert.match(prompt, /three distinct thumbnail prompts/i);
  assert.match(prompt, /US-market terms with low competition and more than 10,000 monthly searches/i);
  assert.match(prompt, /YouTube MCP is the primary source for channel and video metadata and transcripts/i);
  assert.match(prompt, /recent and popular mix of 2–3 videos per competitor/i);
  assert.match(prompt, /Browser Neo/i);
  assert.match(prompt, /TinyFish/i);
  assert.match(prompt, /Keyword Planner only if it is available/i);
  assert.match(prompt, /timestamps only when the transcript provides them/i);
  assert.match(prompt, /never fabricate/i);
  assert.match(prompt, /competitor inspiration only/i);
  assert.match(prompt, /Competitor thumbnail references: withheld/i);
  assert.doesNotMatch(prompt, /D:\\refs\\one\.jpg/);
  assert.match(prompt, /must run the read-only research tools/i);
  assert.doesNotMatch(prompt, /do not call YouTube MCP/i);
  for (const id of A6_IDS) assert.ok(prompt.includes(id), `missing ${id}`);
  assert.doesNotMatch(prompt, /Gemini 2\.[56]/i);
  assert.doesNotMatch(prompt, /spoken narration only/i);
});

test('the three handoffs are distinct documents', () => {
  const channel = channelHandoff(inputs);
  const script = scriptHandoff(inputs);
  const metadata = metadataHandoff(inputs);
  assert.notEqual(channel, script);
  assert.notEqual(channel, metadata);
  assert.notEqual(script, metadata);
  assert.match(channel, /Channel research/);
  assert.match(script, /Script research/);
  assert.match(metadata, /Metadata research/);
  assert.equal(handoffTitle('channel'), 'Channel research');
  assert.equal(handoffTitle('script'), 'Script research');
  assert.equal(handoffTitle('metadata'), 'Metadata research');
  assert.equal(handoffTitle('profile'), 'Channel profile');
  assert.match(studioHandoff('script', inputs), /spoken narration only/i);
});

test('plain narration is split into complete numbered sentences', () => {
  const result = parseScriptText('First sentence. Second sentence! Third?');
  assert.equal(result.ok, true);
  assert.deepEqual(result.sentences, [
    { id: 'l001', text: 'First sentence.' },
    { id: 'l002', text: 'Second sentence!' },
    { id: 'l003', text: 'Third?' }
  ]);
});

test('a JSON array of sentence objects is accepted only with id and text', () => {
  const result = parseScriptText(JSON.stringify([
    { id: 'opening', text: 'One complete sentence.' },
    { id: 'close', text: 'Another complete sentence.' }
  ]));
  assert.equal(result.ok, true);
  assert.deepEqual(result.sentences, [
    { id: 'opening', text: 'One complete sentence.' },
    { id: 'close', text: 'Another complete sentence.' }
  ]);
});

test('invalid or unsupported script structures are rejected', () => {
  for (const value of [
    '',
    '   ',
    '{"sentences":[{"id":"l001","text":"One."}]}',
    '[]',
    '[{"id":"l001","text":"One.","source":"https://example.com"}]',
    '[{"id":"l001","text":"One.","metadata":{"title":"A title"}}]',
    '[{"id":"../escape","text":"One."}]',
    '[{"id":"l001","text":""}]',
    '[{"id":"l001","text":"One."},{"id":"l001","text":"Two."}]',
    '[{"id":"l001"}]',
    '[not json'
  ]) {
    const result = parseScriptText(value);
    assert.equal(result.ok, false, `accepted: ${value}`);
    assert.ok(result.error, `no error: ${value}`);
  }
});

test('sentence whitespace is collapsed before the export limits are checked', () => {
  const result = parseScriptText(JSON.stringify([
    { id: 'l001', text: '  One   sentence\nwith a break.  ' }
  ]));
  assert.equal(result.ok, true);
  assert.equal(result.sentences[0].text, 'One sentence with a break.');
  const padded = `a${' '.repeat(5000)}b.`;
  const accepted = parseScriptText(JSON.stringify([{ id: 'l001', text: padded }]));
  assert.equal(accepted.ok, true);
  assert.equal(accepted.sentences[0].text, 'a b.');
});

test('very long or too many sentences are rejected before export', () => {
  const longText = `${'word '.repeat(900).trim()}.`;
  const longResult = parseScriptText(longText);
  assert.equal(longResult.ok, false);
  const many = Array.from({ length: 501 }, (_, index) => `Sentence ${index + 1}.`);
  const manyResult = parseScriptText(many.join(' '));
  assert.equal(manyResult.ok, false);
});

test('export requests require explicit approval and carry the exact count', () => {
  const parsed = parseScriptText('One. Two.');
  assert.equal(parsed.ok, true);
  assert.equal(scriptExportRequest({ project: 'film', sentences: parsed.sentences }).ok, false);
  assert.equal(scriptExportRequest({ project: 'film', sentences: parsed.sentences, approved: false }).ok, false);
  assert.equal(scriptExportRequest({ project: '', sentences: parsed.sentences, approved: true }).ok, false);
  const request = scriptExportRequest({ project: 'film', sentences: parsed.sentences, approved: true });
  assert.equal(request.ok, true);
  assert.equal(request.payload.project, 'film');
  assert.equal(request.payload.approved, true);
  assert.equal(request.payload.approval.sentenceCount, 2);
  assert.deepEqual(request.payload.sentences, parsed.sentences);
  assert.ok(request.payload.sentences.every(line => Object.keys(line).sort().join(',') === 'id,text'));
});
