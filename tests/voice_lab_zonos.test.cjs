// web/voice_lab_zonos.js: ZONOS3-Mini's own part of the page, and the shared scripts that ask it.
const {englishPageText, pageSource} = require('./page_source.cjs');
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const script = fs.readFileSync(path.join(__dirname, '..', 'web', 'voice_lab_zonos.js'), 'utf8');
const page = pageSource();
const NAMES = ['Pace', 'Projection', 'Calm', 'Happy', 'Sad', 'Angry'];

function harness() {
  const nodes = {};
  const node = id => nodes[id] || (nodes[id] = {id, value: '0', checked: false, hidden: false, options: [], handlers: {}, text: '',
    get textContent() { return this.text; }, set textContent(value) { this.text = value; this.options = []; },
    addEventListener(type, fn) { this.handlers[type] = fn; }});
  Object.assign(node('zonosSeed'), {value: '42'});
  Object.assign(node('zonosTemperature'), {value: '0.75'});
  Object.assign(node('zonosReference'), {value: 'reference/af_heart.wav'});
  Object.assign(node('zonosLanguage'), {value: 'English', options: [{value: 'English'}]});
  const calls = [];
  const context = vm.createContext({LabText: englishPageText(), document: {getElementById: node}, performanceCapabilitiesByEngine: {},
    languageOptionLabel: (engine, language) => `${language} for ${engine}`, refresh: () => calls.push('refresh'),
    option: (select, value, text) => select.options.push({value, text})});
  vm.runInContext(script, context);
  return {context, node, calls, own: context.EnginePages['zonos3-mini']};
}
const plain = value => JSON.parse(JSON.stringify(value));

test('the request carries the recording, the language and every slider under its setting name', () => {
  const h = harness();
  h.node('zonosHappy').value = '0.5';
  h.node('zonosPace').value = '-0.25';
  assert.deepEqual(plain(h.own.body('Hello.')), {engine: 'zonos3-mini', text: 'Hello.', language: 'English', clone: true, seed: 42,
    temperature: 0.75, reference_path: 'reference/af_heart.wav', pace: -0.25, projection: 0, calm: 0, happy: 0.5, sad: 0, angry: 0});
  h.node('zonosOwnVoice').checked = true;
  const own = h.own.body('Hello.');
  assert.equal(own.clone, false);
  assert.equal('reference_path' in own, false);
});

test('the panel lists the languages the service offers once they are known and keeps the one chosen', () => {
  const h = harness();
  h.own.show();
  assert.deepEqual(h.node('zonosLanguage').options.map(item => item.value), ['English']);
  h.context.performanceCapabilitiesByEngine['zonos3-mini'] = {languages: ['English', 'French', 'Spanish']};
  h.node('zonosLanguage').value = 'French';
  h.own.show();
  assert.deepEqual(h.node('zonosLanguage').options.map(item => item.text), ['English for zonos3-mini', 'French for zonos3-mini', 'Spanish for zonos3-mini']);
  assert.equal(h.node('zonosLanguage').value, 'French');
  assert.equal(h.node('zonosReferenceWrap').hidden, false);
  h.node('zonosOwnVoice').checked = true;
  h.own.show();
  assert.equal(h.node('zonosReferenceWrap').hidden, true);
});

test('moving a slider shows its value, and speaking without a recording redraws the panel', () => {
  const h = harness();
  h.own.start();
  h.node('zonosCalm').value = '0.6';
  h.node('zonosCalm').handlers.input();
  assert.equal(h.node('zonosCalmV').textContent, '0.60');
  h.node('zonosOwnVoice').handlers.change();
  assert.deepEqual(h.calls, ['refresh']);
});

test('opening a saved voice takes its language and settings, and never the made-up voice', () => {
  const h = harness();
  h.node('zonosLanguage').options.push({value: 'Spanish'});
  h.node('zonosOwnVoice').checked = true;
  h.own.open({language: 'Spanish', settings: {seed: 9, happy: 0.4}});
  assert.deepEqual([h.node('zonosOwnVoice').checked, h.node('zonosLanguage').value, h.node('zonosSeed').value, h.node('zonosHappy').value, h.node('zonosPace').value],
    [false, 'Spanish', 9, 0.4, '0']);
  h.own.open({language: 'Welsh'});
  assert.equal(h.node('zonosLanguage').value, 'Spanish');
});

test('the panel in serve.html has every control the script uses, and the script loads before the pages that ask it', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'web', 'serve.html'), 'utf8');
  for (const id of ['Panel', 'OwnVoice', 'ReferenceWrap', 'Reference', 'Language', 'Seed', 'Temperature', 'TemperatureV', ...NAMES, ...NAMES.map(name => name + 'V')]) {
    assert.ok(html.includes(`id="zonos${id}"`), id);
  }
  for (const later of ['voice_workflows.js', 'voice_library.js', 'voice_lab_studio.js', 'voice_lab_generate.js', 'voice_lab_app.js']) {
    assert.ok(html.indexOf('/voice_lab_zonos.js') < html.indexOf('/' + later), later);
  }
});

test('Generate sends the model\'s own request, and asks for a recording when none is chosen', () => {
  const h = harness();
  const fields = {engine: {value: 'zonos3-mini'}, text: {value: 'Keep the gate closed.'}};
  Object.assign(h.context, {$: id => fields[id] || h.node(id), qwenModeFor: () => null, selectedValues: () => []});
  const start = page.indexOf('function bodyForRequest()');
  vm.runInContext(page.slice(start, page.indexOf('function makeHistory(', start)), h.context);
  assert.equal(h.context.bodyForRequest().text, 'Keep the gate closed.');
  h.node('zonosReference').value = '';
  const speech = page.indexOf('function requestSpeech()');
  vm.runInContext(page.slice(speech, page.indexOf('var historyBody', speech)) + '}', h.context);
  h.context.requestSpeech();
  assert.equal(h.node('err').textContent, englishPageText().t('studio.zonos_choose_a_recording_or'));
});
