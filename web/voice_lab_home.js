// The start page: every ready-made voice to hear before any model is installed, a line for the chosen voice to say, the sample
// scene as a recording, and the way back to recent work. The recordings are web/voices (GET /api/voice-samples); the same ones
// play beside the voice lists of Model studio and the Cast editor.
var PLAY_MARK =
  '<svg class="mark" viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 1.8v12.4c0 .8.9 1.3 1.6.8l9-6.2c.6-.4.6-1.2 0-1.6l-9-6.2c-.7-.5-1.6 0-1.6.8z"/></svg>';
var STOP_MARK = '<svg class="mark" viewBox="0 0 16 16" aria-hidden="true"><rect x="3" y="3" width="10" height="10" rx="1.5"/></svg>';
// A button's mark and words, written only when they change: the models' state arrives every few seconds, and a press that
// began on a button must still find it there.
function labelButton(button, mark, words) {
  if (button.dataset.shown === mark + words) return;
  button.dataset.shown = mark + words;
  button.innerHTML = mark;
  button.append(words);
}
var SHOWN_FIRST = 12, // tiles, so the line to speak stays near them in a narrow window
  BARS_DRAWN = 34;

/** @type {any} */
var voiceSamples = { engine: null, engine_name: null, voices: [], picks: [], lines: {}, scene: null };
var voiceSamplesRead = null;
function loadVoiceSamples() {
  voiceSamplesRead =
    voiceSamplesRead ||
    fetchJson('/api/voice-samples').then(
      function (answer) {
        voiceSamples = answer;
      },
      function () {
        voiceSamplesRead = null; // asked again the next time the page is shown
      }
    );
  return voiceSamplesRead;
}
function sampleOf(voice) {
  return voiceSamples.voices.find(function (item) {
    return item.voice === voice;
  });
}

// One recording plays at a time. `show` is told how far it is, and null once it has stopped: at its end, when its button is
// pressed again, when any other player of the page starts, and when the page is left.
/** @type {{audio: HTMLAudioElement | null, key: string | null, show: any, frame: number}} */
var samplePlayer = { audio: null, key: null, show: null, frame: 0 };
function stopSample() {
  var show = samplePlayer.show;
  cancelAnimationFrame(samplePlayer.frame);
  samplePlayer.key = samplePlayer.show = null;
  if (samplePlayer.audio) samplePlayer.audio.pause();
  if (show) show(null);
}
function playSample(key, url, show, failed) {
  var again = samplePlayer.key === key;
  stopSample();
  if (again) return;
  var audio = (samplePlayer.audio = samplePlayer.audio || new Audio());
  document.querySelectorAll('audio').forEach(function (other) {
    other.pause();
  });
  samplePlayer.key = key;
  samplePlayer.show = show;
  audio.src = url;
  audio.onended = stopSample;
  audio.play().catch(function (error) {
    // AbortError: another recording took this one's place before it began.
    if (samplePlayer.key !== key || error.name === 'AbortError') return;
    stopSample();
    if (failed) failed(LabText.t('home.sample_failed'));
  });
  (function step() {
    show({ seconds: audio.currentTime, part: audio.duration ? audio.currentTime / audio.duration : 0 });
    samplePlayer.frame = requestAnimationFrame(step);
  })();
}
document.addEventListener('play', stopSample, true);

/** What was pressed on the page (`filter`, `gender`, `allOwn`, `picked`), the chosen voice, and what the service answered.
 * @type {any} */
var homePage = {
  filter: '',
  gender: '',
  allOwn: false,
  picked: false,
  chosen: '',
  typed: false,
  offered: '',
  speakers: [],
  request: null,
  clip: null,
  made: null,
  bars: {},
};

function accentName(language) {
  return (
    {
      'American English': LabText.t('home.american'),
      'British English': LabText.t('home.british'),
      Spanish: LabText.t('home.spanish'),
      French: LabText.t('home.french'),
      Hindi: LabText.t('home.hindi'),
      Italian: LabText.t('home.italian'),
      'Brazilian Portuguese': LabText.t('home.portuguese'),
    }[language] || LabText.languageName(language)
  );
}
function speaksPageLanguage(language) {
  return LabText.languageTag(language).split('-')[0] === LabText.language.split('-')[0];
}
function readyMadeVoice(item) {
  return {
    id: item.voice,
    name: item.name,
    kind: accentName(item.language) + ' · ' + (item.gender === 'female' ? LabText.t('home.woman') : LabText.t('home.man')),
    language: item.language,
    gender: item.gender,
    audio: item.audio_url,
    bars: item.bars,
    own: null,
  };
}
// The language a saved voice is asked to speak: the page's when it has it, else English, else its first.
function ownLanguage(languages) {
  return (
    languages.find(speaksPageLanguage) ||
    languages.find(function (language) {
      return LabText.languageTag(language).split('-')[0] === 'en';
    }) ||
    languages[0] ||
    ''
  );
}
// A voice of the Cast library: `speaker` is its row of GET /api/voices, `row` that of the slower voice library, once read.
function ownVoice(speaker, row) {
  var parts = speaker.character.split(' · '),
    preset = row && row.identity_kind === 'fixed_voice' ? sampleOf((row.engine_options || {}).voice) : null,
    take = ((row || {}).audition || {}).audio_url,
    recording = row && row.preferred_reference_available ? '/api/references/' + row.preferred_reference_id + '/audio' : '';
  return {
    id: speaker.identity_id,
    name: parts[0],
    kind: (parts.slice(1).join(' · ') || speaker.label) + ' · ' + speaker.model_name,
    language: preset ? preset.language : ownLanguage(speaker.languages),
    gender: preset ? preset.gender : '',
    audio: take || recording || (preset ? preset.audio_url : ''),
    bars: !take && !recording && preset ? preset.bars : null,
    own: { speaker: speaker, row: row },
  };
}
// The Cast library's voices by name, but for the two of the sample scene, which are ready-made voices.
function ownVoices() {
  var sample = ((typeof sampleState !== 'undefined' && sampleState && sampleState.sample) || {}).characters || [],
    rows = new Map(
      VoiceLabLibrary.voices().map(function (row) {
        return [row.identity_id, row];
      })
    );
  return homePage.speakers
    .filter(function (speaker) {
      return !sample.some(function (character) {
        return character.name === speaker.character;
      });
    })
    .map(function (speaker) {
      return ownVoice(speaker, rows.get(speaker.identity_id));
    })
    .sort(function (one, other) {
      return (one.name + ' ' + one.kind).localeCompare(other.name + ' ' + other.kind, LabText.language, { numeric: true });
    });
}
// The first voices the page shows: on a page in another language its own voices lead.
function topPicks() {
  var local = voiceSamples.voices.filter(function (item) {
    return LabText.language !== 'en' && speaksPageLanguage(item.language);
  });
  return Array.from(new Set(local.concat(voiceSamples.picks.map(sampleOf)))).slice(0, SHOWN_FIRST);
}
// Four or more voices of one's own open the page; fewer come before the picks.
function homeFilter(own) {
  if (homePage.filter && (homePage.filter !== 'own' || own.length)) return homePage.filter;
  return own.length >= 4 ? 'own' : 'picks';
}
function shownVoices(filter, own) {
  if (filter === 'own') return homePage.allOwn ? own : own.slice(0, SHOWN_FIRST);
  var made = filter === 'picks' ? topPicks() : voiceSamples.voices;
  if (filter !== 'picks' && filter !== 'all') {
    made = made.filter(function (item) {
      return item.language === filter;
    });
  }
  if (filter === 'picks' && own.length < 4) made = made.slice(0, SHOWN_FIRST - own.length);
  else own = [];
  return own.concat(made.map(readyMadeVoice)).filter(function (voice) {
    return !homePage.gender || voice.gender === homePage.gender;
  });
}
// Whether a ready-made voice is on this computer, for Kokoro can be installed with a few of its voices. Model studio's list
// holds those that are, and the recordings' while there are none (VoiceLabWorkflows.showKokoroVoices).
function voiceIsInstalled(id) {
  var list = Array.from($('voice').options);
  return (
    !list.length ||
    !!VoiceLabWorkflows.onlyRecordings ||
    list.some(function (item) {
      return item.value === id;
    })
  );
}
// The voice the page has chosen before anyone presses one: the first that can speak now, for a ready-made voice is one press
// from it at most.
function firstToSpeak(voices) {
  return (
    voices.find(function (voice) {
      return voice.own ? voice.own.speaker.ready : voiceIsInstalled(voice.id);
    }) || voices[0]
  );
}
function homeVoice(id) {
  var item = sampleOf(id);
  if (item) return readyMadeVoice(item);
  return ownVoices().find(function (voice) {
    return voice.id === id;
  });
}

// Makes a row of buttons what `wanted` says ({key, make} for each), and makes only those again whose key changed: a press that
// began on one of the others still counts, and the keyboard keeps its place.
function redrawButtons(box, attribute, wanted) {
  var focused = /** @type {HTMLElement} */ (document.activeElement),
    value = box.contains(focused) ? focused.dataset[attribute] : undefined;
  wanted.forEach(function (item, index) {
    var old = /** @type {HTMLElement} */ (box.children[index]);
    if (old && old.dataset.drawn === item.key) return;
    var button = item.make();
    button.dataset.drawn = item.key;
    if (old) old.replaceWith(button);
    else box.append(button);
  });
  while (box.children.length > wanted.length) box.lastElementChild.remove();
  if (value === undefined || box.contains(document.activeElement)) return;
  Array.from(box.children).some(function (item) {
    if (item.dataset[attribute] !== value) return false;
    item.focus();
    return true;
  });
}
function filterChip(value, label, on, count) {
  var chip = document.createElement('button');
  chip.type = 'button';
  chip.className = 'chip';
  chip.dataset.filter = value;
  chip.setAttribute('aria-pressed', String(on));
  chip.append(label);
  if (count) {
    var number = document.createElement('small');
    number.textContent = String(count);
    chip.append(' ', number);
  }
  chip.addEventListener('click', function () {
    if (value === 'female' || value === 'male') homePage.gender = on ? '' : value;
    else homePage.filter = value;
    renderHomeVoices();
  });
  return chip;
}
function renderFilters(filter, own) {
  var box = $('homeFilters'),
    counts = new Map(),
    chips = [];
  voiceSamples.voices.forEach(function (item) {
    counts.set(item.language, (counts.get(item.language) || 0) + 1);
  });
  function add(value, label, on, count) {
    chips.push({
      key: [value, on, count].join(),
      make: function () {
        return filterChip(value, label, on, count);
      },
    });
  }
  if (own.length) add('own', LabText.t('home.yours'), filter === 'own', own.length);
  if (voiceSamples.voices.length) {
    add('picks', LabText.t('home.top_picks'), filter === 'picks');
    add('all', LabText.t('home.all'), filter === 'all', voiceSamples.voices.length);
    Array.from(counts.keys())
      .sort(function (one, other) {
        return Number(speaksPageLanguage(other)) - Number(speaksPageLanguage(one));
      })
      .forEach(function (language) {
        add(language, accentName(language), filter === language, counts.get(language));
      });
    if (filter !== 'own') {
      // Whether a saved voice is a woman's or a man's is not recorded.
      chips.push({
        key: 'gap',
        make: function () {
          var gap = document.createElement('span');
          gap.className = 'chip-gap';
          return gap;
        },
      });
      add('female', LabText.t('home.women'), homePage.gender === 'female');
      add('male', LabText.t('home.men'), homePage.gender === 'male');
    }
  }
  redrawButtons(box, 'filter', chips);
}
function barsPicture(bars) {
  return bars
    .map(function (height, index) {
      var y = (12 - height * 12).toFixed(1);
      return '<rect x="' + (index * 3 + 0.5) + '" width="1.9" y="' + y + '" height="' + (height * 24).toFixed(1) + '"/>';
    })
    .join('');
}
function voiceTile(voice) {
  var tile = document.createElement('button'),
    bars = voice.bars || homePage.bars[voice.audio] || new Array(BARS_DRAWN).fill(0.07);
  tile.type = 'button';
  tile.className = 'voice-tile';
  tile.dataset.voice = voice.id;
  tile.innerHTML =
    '<span class="dot">' +
    (voice.audio ? PLAY_MARK : '') +
    '</span><svg class="bars" viewBox="0 0 ' +
    BARS_DRAWN * 3 +
    ' 24" preserveAspectRatio="none" aria-hidden="true">' +
    barsPicture(bars) +
    '</svg><span class="name"></span><span class="kind"></span>';
  tile.querySelector('.name').textContent = voice.name;
  tile.querySelector('.kind').textContent = voice.kind;
  tile.setAttribute(
    'aria-label',
    voice.audio
      ? LabText.t('home.tile_label', { name: voice.name, kind: voice.kind })
      : LabText.t('home.tile_label_silent', { name: voice.name, kind: voice.kind })
  );
  tile.addEventListener('click', function () {
    homePage.picked = true;
    chooseVoice(voice.id);
    if (!voice.audio) return stopSample();
    $('homeVoicesStatus').textContent = '';
    playSample(
      'voice ' + voice.id,
      voice.audio,
      function (state) {
        showTilePlaying(voice.id, state);
      },
      function (problem) {
        $('homeVoicesStatus').textContent = problem;
      }
    );
  });
  return tile;
}
function homeTile(id) {
  return Array.from($('homeVoices').children).find(function (tile) {
    return tile.dataset.voice === id;
  });
}
function showTilePlaying(id, state) {
  var tile = homeTile(id);
  if (!tile) return;
  var dot = tile.querySelector('.dot'),
    playing = !!state;
  if (tile.classList.contains('playing') !== playing) {
    tile.classList.toggle('playing', playing);
    dot.innerHTML = playing ? STOP_MARK : PLAY_MARK;
  }
  tile.querySelectorAll('rect').forEach(function (bar, index) {
    bar.classList.toggle('on', playing && index < state.part * BARS_DRAWN);
  });
}
// The waveform of a saved voice's recording is measured here, once, when its tile is first shown.
async function measureBars(url) {
  var answer = await fetch(url),
    context = new OfflineAudioContext(1, 1, 8000),
    sound = (await context.decodeAudioData(await answer.arrayBuffer())).getChannelData(0),
    size = Math.max(1, Math.floor(sound.length / BARS_DRAWN)),
    heights = new Array(BARS_DRAWN).fill(0).map(function (_, index) {
      var part = sound.subarray(index * size, (index + 1) * size);
      return Math.sqrt(
        part.reduce(function (sum, value) {
          return sum + value * value;
        }, 0) / Math.max(1, part.length)
      );
    }),
    top = Math.max.apply(null, heights) || 1;
  return heights.map(function (height) {
    return Math.max(0.07, Math.pow(height / top, 0.75));
  });
}
// One at a time, and only for tiles that have come into view.
var barsMeasured = Promise.resolve();
var tilesSeen = new IntersectionObserver(function (entries) {
  entries.forEach(function (entry) {
    if (!entry.isIntersecting) return;
    tilesSeen.unobserve(entry.target);
    var id = /** @type {HTMLElement} */ (entry.target).dataset.voice;
    barsMeasured = barsMeasured.then(function () {
      return drawMeasuredBars(id);
    });
  });
});
async function drawMeasuredBars(id) {
  var voice = homeVoice(id);
  if (!voice || !homeTile(id)) return;
  try {
    homePage.bars[voice.audio] = homePage.bars[voice.audio] || (await measureBars(voice.audio));
  } catch (_) {
    return; // its tile keeps the flat line; pressing it says whether it plays
  }
  if (homeTile(id)) homeTile(id).querySelector('.bars').innerHTML = barsPicture(homePage.bars[voice.audio]);
}
function renderHomeVoices() {
  var own = ownVoices(),
    filter = homeFilter(own),
    voices = shownVoices(filter, own),
    box = $('homeVoices'),
    more = $('homeShowAll'),
    stays = !voices.length || (homePage.picked && homeVoice(homePage.chosen));
  renderFilters(filter, own);
  redrawButtons(
    box,
    'voice',
    voices.map(function (voice) {
      return {
        key: [voice.id, voice.name, voice.kind, voice.audio].join('\n'),
        make: function () {
          return voiceTile(voice);
        },
      };
    })
  );
  voices.forEach(function (voice, index) {
    if (voice.audio && !voice.bars && !homePage.bars[voice.audio]) tilesSeen.observe(box.children[index]);
  });
  $('homeVoicesFoot').textContent = !voiceSamples.voices.length
    ? LabText.t('home.no_samples')
    : !voices.length
      ? LabText.t('home.no_voice_fits')
      : filter === 'own'
        ? LabText.t('home.own_voices_from_cast')
        : LabText.t('home.synthetic', { model: voiceSamples.engine_name });
  more.hidden = filter !== 'own' || own.length === voices.length;
  labelButton(more, '', LabText.t('home.show_all', { count: own.length }));
  chooseVoice(stays ? homePage.chosen : firstToSpeak(voices).id);
}
// The arrow keys move between the tiles, and up and down by a row.
function moveBetweenTiles(event) {
  var tiles = Array.from($('homeVoices').children),
    at = tiles.indexOf(event.target.closest('.voice-tile'));
  if (at < 0 || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  var across = tiles.filter(function (tile) {
      return tile.offsetTop === tiles[0].offsetTop;
    }).length,
    step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -across, ArrowDown: across }[event.key];
  if (!step) return;
  event.preventDefault();
  if (tiles[at + step]) tiles[at + step].focus();
}

// What the chosen voice needs before it can speak: nothing (ready), its model set up (the first-run note does that), or what
// the service says about a saved voice (why).
function homeVoiceState(voice) {
  if (voice.own) {
    return { ready: voice.own.speaker.ready, setup: false, why: voice.own.speaker.why_not || '' };
  }
  var model = engineRows[voiceSamples.engine];
  if (!model) return { ready: false, setup: false, why: '' }; // the models' state has not arrived yet
  var installed = !!(model.installation || {}).installed && !model.install_resume;
  if (installed && !voiceIsInstalled(voice.id)) {
    return { ready: false, setup: false, why: LabText.t('home.voice_not_installed', { name: voice.name, voice: voice.id }) };
  }
  return { ready: installed, setup: !installed, why: '' };
}
// Which model the first-run note offers on this page: the chosen ready-made voice's, none for a saved voice (false), and
// any that can speak while there is nothing to choose (null).
function homeModelNeeded() {
  var voice = homeVoice(homePage.chosen);
  return !voice ? null : voice.own ? false : voiceSamples.engine;
}
function lineFor(language) {
  var names = Object.keys(voiceSamples.lines),
    name =
      names.find(function (item) {
        return item === language || (language && item.endsWith(' ' + language));
      }) || names[0];
  return voiceSamples.lines[name] || '';
}
function chooseVoice(id) {
  if (id !== homePage.chosen) dropHomeClip();
  homePage.chosen = id;
  Array.from($('homeVoices').children).forEach(function (tile) {
    tile.setAttribute('aria-pressed', String(tile.dataset.voice === id));
  });
  renderHomeLine();
}
function renderHomeLine() {
  var voice = homeVoice(homePage.chosen);
  $('homeComposer').hidden = !voice && !voiceSamples.voices.length && !engineStatus;
  $('homeLineTools').hidden = !voice;
  if (voice) {
    var state = homeVoiceState(voice),
      speak = $('homeSpeak'),
      line = $('homeLine'),
      offer = voice.id + '\n' + lineFor(voice.language);
    $('homeChosenName').textContent = voice.name;
    $('homeChosenKind').textContent = voice.kind;
    // The line to try is put in once for each voice, so a box just emptied stays empty for one's own words.
    if (!homePage.typed && homePage.offered !== offer) line.value = lineFor(voice.language);
    homePage.offered = offer;
    line.lang = LabText.languageTag(voice.language);
    speak.hidden = state.setup;
    speak.disabled = !!homePage.request || !state.ready;
    if (homePage.request) labelButton(speak, '', LabText.t('home.speaking', { name: homePage.request.name }));
    else labelButton(speak, PLAY_MARK, LabText.t('home.speak_it_as', { name: voice.name }));
    $('homeWhyNot').textContent = state.why;
    // A saved voice opens elsewhere by its row of the voice library, which arrives a moment later.
    $('homeStudio').hidden = !state.ready || (!!voice.own && !voice.own.row);
    $('homePerformWith').hidden = !voice.own || !voice.own.row || !state.ready;
    $('homeClipTools').hidden = !homePage.clip;
    $('homeGiveOpen').hidden = !homePage.clip || !!voice.own;
    $('homeLead').textContent = state.setup ? LabText.t('home.lead_new') : LabText.t('home.lead_ready');
  }
  if (engineStatus) renderFirstRun(engineStatus);
  // Nothing here can set the model up (a paused service, another system): the way to its card, in words.
  if (voice && homeVoiceState(voice).setup && $('firstRun').hidden) {
    $('homeWhyNot').textContent = LabText.t('home.install_model_first', { model: voiceSamples.engine_name });
  }
}

function dropHomeClip() {
  var player = $('homePlayer');
  if (homePage.clip) URL.revokeObjectURL(homePage.clip.url);
  homePage.clip = null;
  player.pause();
  player.removeAttribute('src');
  player.hidden = true;
  $('homeGive').hidden = true;
  $('homeSpeakStatus').textContent = '';
}
// A saved voice speaks by the name GET /api/voices gives it, which keeps no take; a ready-made one by its model's own fields.
function homeRequest(voice, text) {
  if (!voice.own) return { engine: voiceSamples.engine, voice: voice.id, language: voice.language, text: text, speed: 1 };
  /** @type {Record<string, any>} */
  var body = { voice: voice.own.speaker.name, text: text };
  if (voice.language) body.language = voice.language;
  return body;
}
// The request as Recent clips keeps it: with the model, and with where a cloned voice came from.
function homeRecord(voice, body) {
  if (!voice.own) return body;
  var row = voice.own.row || {},
    record = Object.assign({ engine: voice.own.speaker.model }, body);
  if (voice.own.speaker.made_from !== 'model') {
    record._reference_provenance = {
      origin: row.origin || LabText.t('studio.unknown_source'),
      allowed_use: row.allowed_use || LabText.t('home.use_unknown'),
      reference_version_id: row.preferred_reference_id || null,
    };
  }
  return record;
}
async function speakHomeLine() {
  var voice = homeVoice(homePage.chosen),
    status = $('homeSpeakStatus'),
    text = $('homeLine').value.trim();
  if (!voice || homePage.request) return;
  if (!text) {
    status.textContent = LabText.t('home.write_a_line_first');
    $('homeLine').focus();
    return;
  }
  stopSample();
  dropHomeClip();
  firstRun.ready = null;
  var started = performance.now(),
    request = { name: voice.name, controller: new AbortController() },
    body = homeRequest(voice, text);
  homePage.request = request;
  homePage.picked = true; // the clip will be this voice's, so the page no longer changes the choice with the filter
  renderHomeLine();
  var ticker = setInterval(function () {
    var seconds = Math.round((performance.now() - started) / 1000);
    if (seconds < 3) return;
    status.textContent = LabText.t('home.first_line_takes_longest', { seconds: seconds });
    $('homeStop').hidden = false;
  }, 500);
  try {
    var response = await fetch('/api/speak', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: request.controller.signal,
    });
    if (!response.ok) throw new Error(LabText.error(await response.json(), response.status));
    var timing = {
        audio_seconds: response.headers.get('X-Audio-Seconds'),
        generation_seconds: response.headers.get('X-Gen-Seconds'),
      },
      blob = await response.blob();
    keepHomeClip(blob, voice, homeRecord(voice, body), timing);
  } catch (error) {
    status.textContent = error.name === 'AbortError' ? LabText.t('home.stopped_waiting') : error.message;
  } finally {
    clearInterval(ticker);
    $('homeStop').hidden = true;
    homePage.request = null;
    renderHomeLine();
  }
}
function keepHomeClip(blob, voice, record, timing) {
  var meta = LabText.t('studio.generation_timing', timing) + ' / ' + voice.name,
    player = $('homePlayer'),
    link = $('homeSave');
  makeHistory(blob, record, meta);
  persistHistory(blob, record, meta).catch(function (error) {
    $('homeSpeakStatus').textContent += LabText.t('studio.local_history_was_not_saved', { message: error.message });
  });
  if (homePage.chosen !== voice.id) {
    $('homeSpeakStatus').textContent = LabText.t('home.clip_is_in_recent', { name: voice.name }); // another was chosen meanwhile
    return;
  }
  $('homeSpeakStatus').textContent = LabText.t('home.spoken', timing);
  homePage.clip = { url: URL.createObjectURL(blob) };
  link.href = homePage.clip.url;
  link.download = voice.name.replace(/[<>:"/\\|?*]/g, '-') + '.wav';
  player.src = homePage.clip.url;
  player.hidden = false;
  player.play().catch(function () {}); // a browser that wants another press: the player is there
}
// The chosen voice, its language and the line, in Model studio with all its settings.
async function openHomeVoiceInStudio() {
  var voice = homeVoice(homePage.chosen),
    text = $('homeLine').value;
  try {
    if (voice.own) await VoiceLabLibrary.openVoice(voice.own.row, 'studio');
    else {
      $('engine').value = voiceSamples.engine;
      Array.from($('voice').options).forEach(function (item) {
        item.selected = item.value === voice.id;
      });
      $('kokoroLanguage').value = voice.language;
      refresh();
      location.hash = '#studio';
    }
    $('text').value = text;
  } catch (error) {
    $('homeSpeakStatus').textContent = error.message;
  }
}
async function performHomeLine() {
  var voice = homeVoice(homePage.chosen),
    text = $('homeLine').value;
  try {
    await VoiceLabLibrary.openVoice(voice.own.row, 'perform');
    $('performText').value = text;
  } catch (error) {
    $('homeSpeakStatus').textContent = error.message;
  }
}
// A new character with the chosen ready-made voice, approved: the person has just heard it and picked it.
async function giveVoiceToCharacter(event) {
  event.preventDefault();
  var voice = homeVoice(homePage.chosen),
    name = $('homeCharacter').value.trim(),
    button = $('homeGiveSave'),
    status = $('homeSpeakStatus');
  if (!name || button.disabled) return;
  button.disabled = true;
  // What an earlier press made before it failed is used again, so pressing twice does not make the character twice.
  var made = homePage.made;
  if (!made || made.name !== name || made.voice !== voice.id) made = homePage.made = { name: name, voice: voice.id };
  try {
    if (!made.character) {
      made.character = (await fetchJson('/api/characters', { name: name, description: '', tags: [] })).character;
    }
    if (!made.identity) {
      made.identity = (
        await fetchJson('/api/characters/' + made.character.id + '/identities', {
          engine_id: voiceSamples.engine,
          label: voice.name,
          voice: voice.id,
        })
      ).identity;
    }
    await fetchJson('/api/identities/' + made.identity.id + '/update', { status: 'approved' });
    homePage.made = null;
    $('homeGive').hidden = true;
    $('homeCharacter').value = '';
    await refreshCast(made.character.id, made.identity.id);
    status.textContent = LabText.t('home.character_made', { character: name, voice: voice.name });
  } catch (error) {
    status.textContent = error.message;
  } finally {
    button.disabled = false;
  }
}
// Words that become a voice: the first installed model that designs one, or the models that can.
function openVoiceDesign() {
  var designer = Object.keys(modelCards).find(function (id) {
    return ((modelCards[id].facts || {}).voices || {}).designs && ((engineRows[id] || {}).installation || {}).installed;
  });
  if (!designer) {
    location.hash = '#models';
    if (!$('modelFilterDesign').checked) $('modelFilterDesign').click();
    return;
  }
  $('engine').value = designer;
  ['mode', 'voxMode', 'dramaMode'].forEach(function (id) {
    $(id).value = 'design';
  });
  refresh();
  location.hash = '#studio';
}

function reducedMotion() {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}
function showSceneLine(index) {
  var box = $('homeSceneLines'),
    line = box.children[index];
  Array.from(box.children).forEach(function (item, at) {
    item.classList.toggle('now', at === index);
  });
  box.scrollTo({
    top: line ? line.offsetTop - box.clientHeight / 2 + line.offsetHeight / 2 : 0,
    behavior: reducedMotion() ? 'auto' : 'smooth',
  });
}
function renderHomeScene() {
  var scene = voiceSamples.scene,
    box = $('homeSceneLines');
  $('homeScene').classList.toggle('silent', !scene);
  $('homeScenePlay').hidden = box.hidden = !scene;
  if (!scene || box.children.length) return;
  labelButton($('homeScenePlay'), PLAY_MARK, LabText.t('home.play_the_scene'));
  scene.lines.forEach(function (line) {
    var row = document.createElement('li'),
      who = document.createElement('span'),
      text = document.createElement('span');
    who.className = 'who';
    who.textContent = line.speaker;
    text.textContent = line.text;
    text.lang = 'en';
    row.append(who, ' ', text);
    box.append(row);
  });
}
function playHomeScene() {
  var button = $('homeScenePlay'),
    scene = voiceSamples.scene,
    shown = -1;
  $('homeSampleStatus').textContent = '';
  playSample(
    'scene',
    scene.audio_url,
    function (state) {
      if (!state) {
        labelButton(button, PLAY_MARK, LabText.t('home.play_the_scene'));
        showSceneLine(-1);
        return;
      }
      labelButton(button, STOP_MARK, LabText.t('home.stop'));
      var now = scene.lines.findIndex(function (line) {
        return state.seconds >= line.start && state.seconds < line.end;
      });
      if (now >= 0 && now !== shown) {
        shown = now;
        showSceneLine(now);
      }
    },
    function (problem) {
      $('homeSampleStatus').textContent = problem;
    }
  );
}

// Recent work: the newest project with a button of its own, and the four before it.
function renderRecentWork(projects) {
  var newest = projects[0],
    list = $('homeRecent');
  $('homeContinue').hidden = !newest;
  list.replaceChildren();
  $('homeAlso').hidden = projects.length < 2;
  if (!newest) return;
  $('homeNewest').textContent = newest.title;
  $('homeNewestFacts').textContent =
    projectKindName(newest.kind) +
    ' · ' +
    LabText.t('projects.last_changed', { date: LabText.dateTime(new Date(newest.updated_at)) });
  $('homeOpenNewest').textContent =
    { book: LabText.t('home.open_the_book'), dub: LabText.t('home.open_the_dub') }[newest.kind] || LabText.t('home.open_the_scene');
  $('homeOpenNewest').onclick = function () {
    openProductionProject(newest.kind, newest.id);
  };
  projects.slice(1).forEach(function (project) {
    var row = document.createElement('li'),
      link = document.createElement('a');
    link.href = project.kind === 'book' ? '#books' : '#scenes';
    link.textContent = project.title;
    link.title = projectKindName(project.kind);
    link.addEventListener('click', function (event) {
      event.preventDefault();
      openProductionProject(project.kind, project.id);
    });
    row.append(link);
    list.append(row);
  });
}
function readSpeakers() {
  return fetchJson('/api/voices').then(
    function (answer) {
      homePage.speakers = answer.voices.filter(function (voice) {
        return voice.kind === 'cast';
      });
    },
    function () {} // the page then offers the ready-made voices alone; the Cast library says what is wrong
  );
}
function refreshHome() {
  return Promise.all([
    Promise.all([loadVoiceSamples(), readSpeakers()]).then(function () {
      renderHomeVoices();
      renderHomeScene();
    }),
    fetchJson('/api/projects/recent').then(
      function (result) {
        $('homeStatus').textContent = '';
        renderRecentWork(result.projects);
      },
      function () {
        $('homeStatus').textContent = LabText.t('home.recent_work_could_not_be');
      }
    ),
  ]);
}
// The Cast library was read, or read again after a change (VoiceLabLibrary.refresh).
function castVoicesChanged() {
  if ($('home').hidden || !voiceSamplesRead) return;
  Promise.all([voiceSamplesRead, readSpeakers()]).then(renderHomeVoices);
}
// Kokoro's voices on this computer were read (VoiceLabWorkflows.showKokoroVoices). A page not drawn yet draws them itself.
function installedVoicesRead() {
  if (!$('home').hidden && $('homeVoices').children.length) renderHomeVoices();
}

// Under a list of ready-made voices, a button that plays the one just picked.
var hearButtons = [];
function wireHearButton(listId, buttonId) {
  var list = $(listId),
    button = $(buttonId),
    entry = { last: '', picked: [], render: render };
  function render() {
    var picked = selectedValues(list),
      added = picked.find(function (voice) {
        return entry.picked.indexOf(voice) < 0;
      });
    if (added || picked.indexOf(entry.last) < 0) entry.last = added || picked[0] || '';
    entry.picked = picked;
    var sample = sampleOf(entry.last);
    button.hidden = !sample;
    if (!sample) return;
    var playing = samplePlayer.key === buttonId + ' ' + sample.voice;
    labelButton(button, playing ? STOP_MARK : PLAY_MARK, LabText.t('home.hear_voice', { name: sample.name }));
  }
  list.addEventListener('change', function () {
    stopSample();
    render();
  });
  button.addEventListener('click', function () {
    var shown = null;
    playSample(buttonId + ' ' + entry.last, sampleOf(entry.last).audio_url, function (state) {
      if (shown === !!state) return;
      shown = !!state;
      render();
    });
  });
  hearButtons.push(entry);
}
function renderHearButtons() {
  hearButtons.forEach(function (entry) {
    entry.render();
  });
}

$('homeVoices').addEventListener('keydown', moveBetweenTiles);
$('homeShowAll').addEventListener('click', function () {
  homePage.allOwn = true;
  renderHomeVoices();
  $('homeVoices').children[SHOWN_FIRST].focus(); // the button is gone, so the keyboard goes on where it was
});
$('homeLine').addEventListener('input', function () {
  homePage.typed = !!this.value.trim();
});
$('homeSpeak').addEventListener('click', speakHomeLine);
$('homeStop').addEventListener('click', function () {
  if (homePage.request) homePage.request.controller.abort();
});
$('homeStudio').addEventListener('click', openHomeVoiceInStudio);
$('homePerformWith').addEventListener('click', performHomeLine);
$('homeGiveOpen').addEventListener('click', function () {
  $('homeGive').hidden = !$('homeGive').hidden;
  if (!$('homeGive').hidden) $('homeCharacter').focus();
});
$('homeGive').addEventListener('submit', giveVoiceToCharacter);
$('homeDesign').addEventListener('click', openVoiceDesign);
$('homeScenePlay').addEventListener('click', playHomeScene);
$('homeImportScript').addEventListener('click', function () {
  $('sceneScriptImport').open = true;
  requestAnimationFrame(function () {
    $('sceneImportFile').focus();
  });
});
wireHearButton('voice', 'voiceHear');
wireHearButton('fixedVoice', 'fixedVoiceHear');
