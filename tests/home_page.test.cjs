// Run with node --test tests/home_page.test.cjs. What the start page chooses and says, from its script (voice_lab_home.js):
// which voices it shows first, the language a saved voice is asked to speak, the line it offers, and one recording at a time.
// tests/test_home_page.py goes through the page itself.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { englishPageText } = require('./page_source.cjs');

const source = fs.readFileSync(path.join(__dirname, '..', 'web', 'voice_lab_home.js'), 'utf8');
const shipped = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'web', 'voices', 'samples.json'), 'utf8'));
const samples = {
  engine: 'kokoro',
  engine_name: 'Kokoro 82M',
  picks: shipped.picks,
  lines: shipped.lines,
  scene: null,
  voices: shipped.voices.map((item) => ({ ...item, audio_url: '/voices/' + item.file })),
};

function node() {
  return {
    hidden: false,
    dataset: {},
    children: [],
    addEventListener() {},
    classList: { toggle() {}, contains: () => false },
    querySelectorAll: () => [],
  };
}
function page({ speakers = [], library = [], language = 'en', installed = [] } = {}) {
  const fields = { voice: { ...node(), options: installed.map((value) => ({ value })) } },
    sounds = [];
  const words = englishPageText();
  const context = vm.createContext({
    LabText: { ...words, language },
    $: (id) => fields[id] || (fields[id] = node()),
    document: { addEventListener() {}, querySelectorAll: () => [] },
    IntersectionObserver: class {},
    Audio: class {
      constructor() {
        sounds.push(this);
        this.paused = true;
      }
      play() {
        this.paused = false;
        return Promise.resolve();
      }
      pause() {
        this.paused = true;
      }
    },
    requestAnimationFrame: () => 1,
    cancelAnimationFrame() {},
    VoiceLabLibrary: { voices: () => library, engineName: (id) => id },
    VoiceLabWorkflows: { onlyRecordings: false },
    engineRows: {},
    modelCards: {},
    engineStatus: null,
    selectedValues: () => [],
  });
  vm.runInContext(source, context);
  context.voiceSamples = samples;
  context.homePage.speakers = speakers;
  return { context, fields, sounds };
}
const speaker = (number, more) => ({
  identity_id: 'voice-' + number,
  character: 'Mira ' + number + ' · Ferryman',
  label: 'Calm',
  model: 'voxcpm2',
  model_name: 'VoxCPM2',
  languages: ['English', 'Spanish'],
  made_from: 'recording',
  name: 'Mira ' + number,
  ready: true,
  why_not: null,
  ...more,
});
const names = (voices) => Array.from(voices, (voice) => voice.name);

test('a new Lab opens on twelve picks, and a few voices of its own come before them', () => {
  const { context: c } = page();
  assert.equal(c.homeFilter([]), 'picks');
  assert.deepEqual(names(c.shownVoices('picks', [])).slice(0, 4), ['Heart', 'Michael', 'Emma', 'George']);
  assert.equal(c.shownVoices('picks', []).length, 12);
  c.homePage.speakers = [speaker(1), speaker(2)];
  const own = c.ownVoices();
  assert.equal(c.homeFilter(own), 'picks');
  assert.deepEqual(names(c.shownVoices('picks', own)).slice(0, 3), ['Mira 1', 'Mira 2', 'Heart']);
  assert.equal(c.shownVoices('picks', own).length, 12, 'the rows stay full');
});

test('four voices of its own have a view to themselves, which the person can leave', () => {
  const { context: c } = page({ speakers: [1, 2, 3, 4].map((number) => speaker(number)) });
  const own = c.ownVoices();
  assert.equal(c.homeFilter(own), 'own');
  assert.deepEqual(names(c.shownVoices('own', own)), ['Mira 1', 'Mira 2', 'Mira 3', 'Mira 4']);
  assert.equal(names(c.shownVoices('picks', own))[0], 'Heart');
  c.homePage.filter = 'Spanish';
  assert.equal(c.homeFilter(own), 'Spanish');
  assert.deepEqual(names(c.shownVoices('Spanish', own)), ['Dora', 'Alex', 'Santa']);
  c.homePage.gender = 'female';
  assert.deepEqual(names(c.shownVoices('Spanish', own)), ['Dora']);
  c.homePage.filter = 'own';
  assert.equal(c.homeFilter([]), 'picks', 'the last of them is gone');
});

test('of many voices of its own the page shows twelve by name, and all of them on request', () => {
  const { context: c } = page({ speakers: [...Array(14).keys()].map((number) => speaker(14 - number)) });
  const shown = () => names(c.shownVoices('own', c.ownVoices())).map((name) => Number(name.split(' ')[1]));
  assert.deepEqual(shown(), [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]);
  c.homePage.allOwn = true;
  assert.equal(shown().length, 14);
});

test('the first voice that can speak is chosen before anyone presses one', () => {
  const { context: c } = page({ speakers: [speaker(1, { ready: false }), speaker(2)] });
  const chosen = (voices) => c.firstToSpeak(voices).name;
  assert.equal(chosen(c.ownVoices()), 'Mira 2');
  c.homePage.speakers = [speaker(1, { ready: false })];
  assert.equal(chosen(c.shownVoices('picks', c.ownVoices())), 'Heart');
  assert.equal(chosen(c.ownVoices()), 'Mira 1', 'when none can, the first says what it needs');
  const { context: few } = page({ language: 'es', installed: ['af_heart', 'bf_emma'] });
  const picks = few.shownVoices('picks', []);
  assert.deepEqual([picks[0].name, few.firstToSpeak(picks).name], ['Dora', 'Heart'], 'Dora is not on this computer');
});

test('a page in Spanish begins with the Spanish voices', () => {
  const { context: c } = page({ language: 'es' });
  assert.deepEqual(
    Array.from(c.topPicks(), (item) => item.voice).slice(0, 4),
    ['ef_dora', 'em_alex', 'em_santa', 'af_heart']
  );
  assert.equal(c.topPicks().length, 12);
  assert.equal(c.ownVoice(speaker(1)).language, 'Spanish');
});

test('a saved voice shows its role and model, and plays its take, its recording, or the sample of its preset voice', () => {
  const { context: c } = page();
  const bare = c.ownVoice(speaker(1));
  assert.deepEqual([bare.name, bare.kind, bare.language, bare.audio], ['Mira 1', 'Ferryman · VoxCPM2', 'English', '']);
  const row = { identity_kind: 'reference', preferred_reference_available: true, preferred_reference_id: 'r1' };
  assert.equal(c.ownVoice(speaker(1), row).audio, '/api/references/r1/audio');
  assert.equal(c.ownVoice(speaker(1), { ...row, audition: { audio_url: '/api/takes/t1/audio' } }).audio, '/api/takes/t1/audio');
  const preset = c.ownVoice(speaker(1, { character: 'Mara' }), { identity_kind: 'fixed_voice', engine_options: { voice: 'bf_emma' } });
  assert.deepEqual([preset.kind, preset.language, preset.audio], ['Calm · VoxCPM2', 'British English', '/voices/bf_emma.mp3']);
  assert.equal(preset.bars.length, 34);
});

test("the sample scene's two characters are not listed as voices of one's own", () => {
  const { context: c } = page({ speakers: [speaker(1, { character: 'Edie (sample)' }), speaker(2)] });
  c.sampleState = { sample: { characters: [{ id: 'x', name: 'Edie (sample)' }] } };
  assert.deepEqual(names(c.ownVoices()), ['Mira 2']);
});

test('the line offered is in the language of the voice, and English when the Lab has none in it', () => {
  const { context: c } = page();
  assert.equal(c.lineFor('Italian'), shipped.lines.Italian);
  assert.equal(c.lineFor('Portuguese'), shipped.lines['Brazilian Portuguese']);
  assert.equal(c.lineFor('Japanese'), shipped.lines['American English']);
  assert.equal(c.lineFor(''), shipped.lines['American English']);
});

test('a ready-made voice needs its model, a saved voice says itself what it needs', () => {
  const { context: c } = page({ speakers: [speaker(1, { ready: false, why_not: 'It has no approved voice recording yet.' })] });
  const state = (id) => ({ ...c.homeVoiceState(c.homeVoice(id)) });
  assert.deepEqual(state('af_heart'), { ready: false, setup: false, why: '' }, 'not known yet');
  c.engineRows = { kokoro: { installation: { installed: false } } };
  assert.deepEqual(state('af_heart'), { ready: false, setup: true, why: '' });
  c.engineRows = { kokoro: { installation: { installed: true } } };
  assert.deepEqual(state('af_heart'), { ready: true, setup: false, why: '' });
  c.engineRows = { kokoro: { installation: { installed: true }, install_resume: {} } };
  assert.equal(state('af_heart').setup, true, 'half an install does not speak');
  assert.deepEqual(state('voice-1'), { ready: false, setup: false, why: 'It has no approved voice recording yet.' });
  c.homePage.chosen = 'af_heart';
  assert.equal(c.homeModelNeeded(), 'kokoro');
  c.homePage.chosen = 'voice-1';
  assert.equal(c.homeModelNeeded(), false);
  c.homePage.chosen = '';
  assert.equal(c.homeModelNeeded(), null);
});

test('a ready-made voice that Kokoro was installed without can be heard, and the page says how to add it', () => {
  const { context: c } = page({ installed: ['af_heart'] });
  const state = (id) => c.homeVoiceState(c.homeVoice(id));
  assert.equal(state('ef_dora').why, '', 'not known yet');
  c.engineRows = { kokoro: { installation: { installed: true } } };
  assert.equal(state('af_heart').ready, true);
  assert.deepEqual([state('ef_dora').ready, state('ef_dora').setup], [false, false]);
  assert.match(state('ef_dora').why, /^Dora is not among the voices .* tools\\setup-kokoro\.bat --voices ef_dora in /);
  assert.equal(c.homeVoice('ef_dora').audio, '/voices/ef_dora.mp3');
  c.VoiceLabWorkflows.onlyRecordings = true; // just installed: the list of the recordings is about to be replaced
  assert.equal(state('ef_dora').ready, true);
});

test('a saved voice speaks by its name, and its clip remembers where the voice came from', () => {
  const row = { origin: 'My own voice', allowed_use: 'Anything', preferred_reference_id: 'r1' };
  const { context: c } = page({ speakers: [speaker(1)], library: [{ identity_id: 'voice-1', ...row }] });
  const body = c.homeRequest(c.homeVoice('voice-1'), 'Hello.');
  assert.deepEqual({ ...body }, { voice: 'Mira 1', text: 'Hello.', language: 'English' });
  assert.deepEqual(JSON.parse(JSON.stringify(c.homeRecord(c.homeVoice('voice-1'), body))), {
    engine: 'voxcpm2',
    voice: 'Mira 1',
    text: 'Hello.',
    language: 'English',
    _reference_provenance: { origin: 'My own voice', allowed_use: 'Anything', reference_version_id: 'r1' },
  });
  const made = c.homeRequest(c.homeVoice('ef_dora'), 'Hola.');
  assert.deepEqual({ ...made }, { engine: 'kokoro', voice: 'ef_dora', language: 'Spanish', text: 'Hola.', speed: 1 });
  assert.equal(c.homeRecord(c.homeVoice('ef_dora'), made), made);
});

test('a voice given to a character that failed half way is finished by the next press, not made twice', async () => {
  const { context: c, fields } = page(),
    asked = [];
  let answers = 1; // how many requests succeed before one is lost
  c.fetchJson = async (url, body) => {
    asked.push(url);
    if (!answers--) throw new Error('The connection was lost.');
    return url === '/api/characters' ? { character: { id: 'c1', name: body.name } } : { identity: { id: 'i1' } };
  };
  c.refreshCast = async (character, identity) => asked.push(character + ' ' + identity);
  c.homePage.chosen = 'bm_george';
  c.$('homeCharacter').value = 'Tobin';
  const press = () => c.giveVoiceToCharacter({ preventDefault() {} });
  await press();
  assert.equal(fields.homeSpeakStatus.textContent, 'The connection was lost.');
  assert.equal(fields.homeCharacter.value, 'Tobin', 'the name is still there to press again');
  answers = 9;
  await press();
  assert.deepEqual(asked, [
    '/api/characters',
    '/api/characters/c1/identities',
    '/api/characters/c1/identities',
    '/api/identities/i1/update',
    'c1 i1',
  ]);
  assert.match(fields.homeSpeakStatus.textContent, /^Tobin is in the Cast library now/);
  c.$('homeCharacter').value = 'Tobin';
  await press();
  assert.equal(asked.filter((url) => url === '/api/characters').length, 2, 'another character may have the same name');
});

test('one recording plays at a time, and pressing it again stops it', () => {
  const { context: c, sounds } = page();
  const heard = [];
  const show = (name) => (state) => heard.push(name + (state ? ' plays' : ' stops'));
  c.playSample('one', '/voices/af_heart.mp3', show('one'));
  c.playSample('two', '/voices/bf_emma.mp3', show('two'));
  assert.deepEqual(heard, ['one plays', 'one stops', 'two plays']);
  assert.equal(sounds.length, 1);
  assert.equal(sounds[0].src, '/voices/bf_emma.mp3');
  c.playSample('two', '/voices/bf_emma.mp3', show('two'));
  assert.deepEqual([heard.at(-1), sounds[0].paused, c.samplePlayer.key], ['two stops', true, null]);
});
