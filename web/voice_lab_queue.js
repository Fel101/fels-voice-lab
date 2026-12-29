/* The line for the model worker, on the page: each model request the page sends waits its turn under an id the page chose,
   and the Model worker panel in the side bar says what runs and what waits for it, with Stop and Cancel. The GPU light in
   the header says who holds the graphics card the apps of Fel's Studio share. */
(function (global) {
  'use strict';
  // The routes that use the model worker (api_spec.WAITING_ROUTES). The page's own requests to them always wait in line.
  var WORKER_ROUTES = [/^\/api\/(speak|stream|performance|load|unload|convert|prepare-reference|kokoro\/phonemize)$/,
    /^\/api\/engines\/[^/]+\/check$/];
  var WAIT_SECONDS = 3600;
  // What the panel says the worker is busy with, for each kind of work GET /api/queue names.
  var DOING = {'Clip':LabText.t('shell.a_clip_is_being_made'), 'Live clip':LabText.t('shell.a_live_clip_is_being'), 'Take':LabText.t('shell.a_take_is_being_made'),
    'Load':LabText.t('shell.a_model_is_loading'), 'Unload':LabText.t('shell.the_model_is_unloading'), 'Model test':LabText.t('shell.a_model_is_being_tested'),
    'Voice conversion':LabText.t('shell.a_voice_is_being_converted'), 'Voice recording':LabText.t('shell.a_voice_recording_is_being'),
    'Pronunciation preview':LabText.t('shell.a_pronunciation_is_being_previewed'), 'Drama studio take':LabText.t('shell.a_drama_studio_take_is'),
    'Device switch':LabText.t('shell.the_model_is_moving_to'), 'Idle unload':LabText.t('shell.an_idle_model_is_unloading'),
    'Voice design':LabText.t('shell.a_voice_is_being_designed')};
  var send = global.fetch, mine = {}, count = 0, timer = null, last = null, failure = '', failureUntil = 0, quiet = 0;

  /** @param {string} id @returns {any} */
  function el(id) { return global.document && global.document.getElementById(id); }
  function workerRoute(url) {
    var path = String(url).split('?')[0].replace(/^https?:\/\/[^/]+/, '');
    return WORKER_ROUTES.some(function (pattern) { return pattern.test(path); });
  }
  function newId() {
    count += 1;
    return 'page-' + Date.now().toString(36) + '-' + count + '-' + Math.random().toString(36).slice(2, 8);
  }
  // A worker request's fetch options, with wait_seconds in its JSON body and its id in X-Request-Id; null when it has no
  // JSON object to add to. A request that already says how long to wait, or names its own id, keeps them.
  function inLine(init) {
    if (!init || String(init.method || 'GET').toUpperCase() !== 'POST' || typeof init.body !== 'string') return null;
    var body;
    try { body = JSON.parse(init.body); } catch (error) { return null; }
    if (!body || typeof body !== 'object' || Array.isArray(body)) return null;
    if (!Object.prototype.hasOwnProperty.call(body, 'wait_seconds')) body.wait_seconds = WAIT_SECONDS;
    /** @type {Record<string, string>} */
    var headers = {}, id = null;
    if (init.headers && typeof init.headers.forEach === 'function') {
      init.headers.forEach(function (value, name) { headers[name] = value; });
    } else { Object.assign(headers, init.headers || {}); }
    Object.keys(headers).forEach(function (name) { if (name.toLowerCase() === 'x-request-id') id = headers[name]; });
    if (!id) { id = newId(); headers['X-Request-Id'] = id; }
    return {id:id, init:Object.assign({}, init, {headers:headers, body:JSON.stringify(body)})};
  }
  function fetchInLine(url, init) {
    var request = workerRoute(url) ? inLine(init) : null;
    if (!request) return send.call(global, url, init);
    mine[request.id] = true;
    soon();
    var answer = send.call(global, url, request.init);
    var settled = function () { delete mine[request.id]; soon(); };
    answer.then(settled, settled);
    return answer;
  }

  function doing(running) {
    if (running.priority === 'low') return LabText.t('shell.a_scene_batch_is_rendering');
    if (running.detail) return running.detail; // an install: "Kokoro 82M is being installed"
    return DOING[running.what] || LabText.t('shell.is_running', {request: running.what});
  }
  function modelName(engine) {
    var entry = ((global.catalog && global.catalog.engines) || []).find(function (item) { return item.id === engine; });
    return entry ? entry.name : engine;
  }
  // The panel's lines for a GET /api/queue answer: what runs, with Stop when it can be stopped; each of this page's waiting
  // requests, with Cancel; and how many others wait. `own` holds the ids of this page's requests.
  function describe(state, own) {
    if (!state) return [];
    var running = state.running, waiting = state.waiting || [], lines = [], others = 0;
    if (running) {
      lines.push({id:running.id, action:running.can_stop ? 'stop' : null,
        text:((running.engine
          ? LabText.t('shell.worker_now_with_model', {operation: running.what, model: modelName(running.engine), seconds: Math.round(running.seconds)})
          : LabText.t('shell.worker_now', {operation: running.what, seconds: Math.round(running.seconds)}))
          + (own[running.id] ? LabText.t('shell.request_owner') : ''))});
    }
    waiting.forEach(function (item, index) {
      if (!own[item.id]) { others += 1; return; }
      var ahead = index + (running ? 1 : 0);
      lines.push({id:item.id, action:'cancel', text:ahead === 0 ? LabText.t('shell.waiting_next_in_line')
        : LabText.t('shell.waiting_ahead_of_you', {ahead: ahead, current_request: running ? ' (' + doing(running) + ')' : ''})});
    });
    if (others) lines.push({id:'others', action:null, text:LabText.plural('shell.other_requests_wait', others)});
    return lines;
  }
  var BUTTONS = {stop:[LabText.t('shell.stop'), LabText.t('shell.stopping')], cancel:[LabText.t('shell.cancel'), LabText.t('shell.cancelling')]};
  function act(item, button) {
    button.disabled = true; button.textContent = BUTTONS[item.action][1]; failure = '';
    var failed = function (message) { failure = message; failureUntil = Date.now() + 10000; };
    send.call(global, '/api/queue/' + encodeURIComponent(item.id) + '/cancel', {method:'POST'}).then(function (response) {
      if (response.ok || response.status === 404) return null; // a 404: it finished, or left the line, meanwhile
      return response.json().then(function (answer) { failed(answer.error || LabText.t('shell.could_not_stop_it')); });
    }).catch(function (error) { failed(error.message); }).then(soon);
  }
  function render(state) {
    var panel = el('queuePanel'), list = el('queueItems');
    if (!panel || !list) return;
    if (failure && Date.now() > failureUntil) failure = '';
    var lines = describe(state, mine), signature = lines.map(function (item) { return item.id + ':' + item.action; }).join('|');
    // A batch leaves the worker free for a moment between its lines, so the panel hides at the second answer in a row with
    // nothing in it, not the first.
    quiet = lines.length ? 0 : quiet + 1;
    if (quiet === 1 && !failure) return;
    panel.hidden = !lines.length && !failure;
    // Rebuild only when the lines change, so a button keeps its focus while the seconds count.
    if (list.dataset.signature !== signature) {
      list.dataset.signature = signature;
      list.textContent = '';
      lines.forEach(function (item) {
        var row = global.document.createElement('p'), text = global.document.createElement('span');
        row.className = 'queue-item'; text.className = 'queue-text'; row.appendChild(text);
        if (item.action) {
          var button = global.document.createElement('button');
          button.type = 'button'; button.textContent = BUTTONS[item.action][0];
          button.addEventListener('click', function () { act(item, button); });
          row.appendChild(button);
        }
        if (item.action === 'stop') {
          var note = global.document.createElement('span');
          note.className = 'meta'; note.textContent = LabText.t('shell.stop_ends_it_now_the');
          row.appendChild(note);
        }
        list.appendChild(row);
      });
    }
    Array.prototype.forEach.call(list.querySelectorAll('.queue-text'), function (text, index) {
      text.textContent = lines[index].text;
    });
    if (el('queueError')) el('queueError').textContent = failure;
  }
  function busy() { return Object.keys(mine).length > 0 || !!(last && (last.running || (last.waiting || []).length)); }
  function schedule(delay) { clearTimeout(timer); timer = setTimeout(poll, delay); }
  function soon() { schedule(250); }
  // Every second while something runs or waits and once more after it, so the panel does not outlive its work; every eight
  // seconds otherwise, and not while the page is out of sight.
  function poll() {
    if (global.document && global.document.hidden) { schedule(2000); return; }
    send.call(global, '/api/queue').then(function (response) { return response.ok ? response.json() : null; })
      .then(function (state) { last = state; render(state); }).catch(function () {})
      .then(function () { schedule(busy() || quiet === 1 ? 1000 : 8000); });
  }

  // The GPU light in the header (GET /api/gpu): the graphics card the apps of Fel's Studio share. It says the card is free,
  // which app holds it and for what (shared, or one app alone), and who wants it alone; the times are in its details. No
  // light on a computer whose Lab runs on the CPU, unless another app holds the card.
  function clock(stamp) {
    var moment = new Date(stamp);
    return isNaN(moment.getTime()) ? '' : moment.toLocaleTimeString(LabText.language, {hour:'2-digit', minute:'2-digit'});
  }
  function gpuLight(state) {
    var holders = (state && state.holders) || [], alone = state && state.alone;
    if (!state || (state.device !== 'cuda' && !holders.length && !alone)) return {hidden:true, state:'free', text:'', details:''};
    var named = function (item) {
      return LabText.t(item.alone ? 'shell.gpu_alone' : 'shell.gpu_holder', {app: item.name, work: item.what || '?'});
    };
    var waiting = alone && !holders.some(function (item) { return item.alone && item.app === alone.app && item.pid === alone.pid; });
    var parts = [holders.length ? LabText.t('shell.gpu_in_use', {holders: LabText.list(holders.map(named))})
      : LabText.t('shell.gpu_free')];
    if (waiting) parts.push(LabText.t('shell.gpu_wants_alone', {app: alone.name}));
    var details = holders.map(function (item) { return LabText.t('shell.gpu_since', {holder: named(item), time: clock(item.since)}); });
    if (waiting) details.push(LabText.t('shell.gpu_wants_alone_since', {app: alone.name, time: clock(alone.since)}));
    var kind = alone || holders.some(function (item) { return item.alone; }) ? 'alone' : holders.length ? 'shared' : 'free';
    return {hidden:false, state:kind, text:parts.join(' · '), details:details.join('\n')};
  }
  function renderGpu(state) {
    var light = el('gpuLight');
    if (!light) return;
    var shown = gpuLight(state);
    light.hidden = shown.hidden;
    light.dataset.state = shown.state;
    light.title = shown.details;
    if (el('gpuLightText')) el('gpuLightText').textContent = shown.text;
    if (el('gpuLightDetails')) el('gpuLightDetails').textContent = shown.details ? ' ' + shown.details : '';
    var panelState = el('connectedGpuState');
    if (panelState) panelState.textContent = shown.details || shown.text
      || LabText.t(state ? 'system.lab_runs_on_cpu' : 'system.could_not_check_gpu');
  }
  // Every four seconds while the page is in sight.
  function pollGpu() {
    if (global.document && global.document.hidden) { setTimeout(pollGpu, 2000); return; }
    send.call(global, '/api/gpu').then(function (response) { return response.ok ? response.json() : null; })
      .then(renderGpu).catch(function () { renderGpu(null); })
      .then(function () { setTimeout(pollGpu, 4000); });
  }

  global.fetch = fetchInLine;
  global.VoiceLabQueue = {describe:describe, inLine:inLine, workerRoute:workerRoute, poll:poll, gpuLight:gpuLight,
    pollGpu:pollGpu, pending:function () { return Object.keys(mine); }};
  setTimeout(pollGpu, 0);
  schedule(0);
})(window);
