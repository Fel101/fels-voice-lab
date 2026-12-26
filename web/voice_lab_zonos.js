// ZONOS3-Mini on the page: its panel in Model studio, its request and what the other pages ask about it. The page scripts find a
// model's own part in EnginePages by its engine id instead of naming the model.
var EnginePages = globalThis.EnginePages || {};
(function () {
  var engine = 'zonos3-mini';
  // Its sliders by the end of their ids: zonosPace is the setting pace.
  var sliders = ['Pace', 'Projection', 'Calm', 'Happy', 'Sad', 'Angry'];
  var ranges = ['Temperature'].concat(sliders);
  /** @param {string} id @returns {any} */
  function el(id) { return document.getElementById('zonos' + id); }
  function values() {
    ranges.forEach(function (name) { el(name + 'V').textContent = Number(el(name).value).toFixed(2); });
  }
  // The languages the service offers for it, once they are known; the one chosen stays chosen.
  function fillLanguages() {
    var languages = (performanceCapabilitiesByEngine[engine] || {}).languages || [], select = el('Language'), before = select.value;
    if (!languages.length || languages.length === select.options.length) { return; }
    select.textContent = '';
    languages.forEach(function (language) { option(select, language, languageOptionLabel(engine, language)); });
    select.value = languages.indexOf(before) >= 0 ? before : 'English';
  }
  EnginePages[engine] = {
    name: 'ZONOS3-Mini',
    panel: 'zonosPanel',
    hint: function () { return LabText.t('studio.zonos_clones_a_voice_recording'); },
    needsRecording: function () { return LabText.t('studio.zonos_choose_a_recording_or'); },
    // Voice cloning: what its picker says, the sample rate a new recording is kept at, and that it takes no
    // acting direction and needs no transcript.
    clones: true,
    cloneHelp: function () { return LabText.t('studio.zonos_no_words_needed'); },
    cloneRate: 44100,
    directed: false,
    needsTranscript: false,
    reference: 'zonosReference',
    show: function () {
      el('ReferenceWrap').hidden = el('OwnVoice').checked;
      fillLanguages();
      values();
    },
    /** The body of POST /api/speak. @returns {any} */
    body: function (text) {
      var own = el('OwnVoice').checked;
      /** @type {any} */
      var body = { engine: engine, text: text, language: el('Language').value, clone: !own, seed: Number(el('Seed').value), temperature: Number(el('Temperature').value) };
      if (!own) { body.reference_path = el('Reference').value; }
      sliders.forEach(function (name) { body[name.toLowerCase()] = Number(el(name).value); });
      return body;
    },
    /** Use in Model studio: a saved voice, in the language and with the settings of its audition. */
    open: function (audition) {
      el('OwnVoice').checked = false;
      if (Array.from(el('Language').options).some(function (item) { return item.value === audition.language; })) { el('Language').value = audition.language; }
      ranges.concat('Seed').forEach(function (name) {
        var kept = (audition.settings || {})[name.toLowerCase()];
        if (kept !== undefined) { el(name).value = kept; }
      });
    },
    start: function () {
      el('OwnVoice').addEventListener('change', refresh);
      ranges.forEach(function (name) { el(name).addEventListener('input', values); });
    },
  };
})();
