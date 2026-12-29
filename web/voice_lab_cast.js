// Voice Lab cast: reference versions, voice identities, performance controls and saved takes.
var castCharacters = [];
var castLoaded = false;
var referenceSourceFile = null, referenceSourceBlob = null, referenceBuffer = null, referenceObjectUrl = null, micStream = null, micContext = null, micProcessor = null, micChunks = [];
var referenceLoadRevision = 0, referencePreviewRevision = 0, referenceDecodePending = false, castMicTimer = null;
function setReferencePlayer(blob) {
  if(referenceObjectUrl){URL.revokeObjectURL(referenceObjectUrl);referenceObjectUrl=null;}
  if(blob){referenceObjectUrl=URL.createObjectURL(blob);$('referencePlayer').src=referenceObjectUrl;}
  else{$('referencePlayer').pause();$('referencePlayer').removeAttribute('src');$('referencePlayer').load();}
}
function clearReferenceEditor() {
  referenceLoadRevision++;
  referencePreviewRevision++;
  referenceSourceFile=null;referenceSourceBlob=null;referenceBuffer=null;
  if(micProcessor){micProcessor.onaudioprocess=null;micProcessor.disconnect();micProcessor=null;}
  if(micStream){micStream.getTracks().forEach(function(track){track.stop();});micStream=null;}
  if(micContext){micContext.close().catch(function(){});micContext=null;}
  clearTimeout(castMicTimer);castMicTimer=null;
  micChunks=[];$('micStart').hidden=false;$('micStop').hidden=true;$('micStart').disabled=false;
  referenceDecodePending=false;$('saveReference').disabled=false;$('saveReferenceVersion').disabled=false;$('previewReference').disabled=false;
  $('referenceFile').value='';$('referenceTranscript').value='';$('referenceOrigin').value='';$('referenceAllowedUse').value='';
  $('referenceReleaseExpiry').hidden=true;$('referenceReleaseExpiry').textContent='';
  setReferencePlayer(null);
  $('referenceAnalysis').textContent=LabText.t('cast.no_recording_loaded');$('referenceStatus').textContent='';
  $('trimStart').value='0';$('trimEnd').value='';$('noiseReductionEnabled').checked=false;syncNoiseReductionFields();
  var canvas=$('referenceWave');canvas.getContext('2d').clearRect(0,0,canvas.width,canvas.height);
}
var audioContext = null;
function activeCharacter() { return castCharacters.find(function (item) { return item.id === $('characterSelect').value; }) || null; }
function activeIdentity() {
  var character = activeCharacter();
  return character && character.identities.find(function (item) { return item.id === $('identitySelect').value; }) || null;
}
function performanceCharacter() { return castCharacters.find(function (item) { return item.id === $('performCharacter').value; }) || null; }
function performanceIdentity() {
  var character = performanceCharacter();
  return character && character.identities.find(function (item) { return item.id === $('performIdentity').value; }) || null;
}
function apiAudioContext() {
  if (!audioContext || audioContext.state==='closed') { var AudioCtor = window.AudioContext || window.webkitAudioContext; if (AudioCtor) { audioContext = new AudioCtor(); } }
  if (!audioContext) { throw new Error(LabText.t('cast.this_browser_cannot_decode_the')); }
  if (audioContext.state === 'suspended') { audioContext.resume(); }
  return audioContext;
}
function decodeBlob(blob) {
  return blob.arrayBuffer().then(function (bytes) { return apiAudioContext().decodeAudioData(bytes); });
}
function bufferAnalysis(buffer) {
  var peak = 0, sum = 0, clipped = 0, count = 0;
  for (var channel = 0; channel < buffer.numberOfChannels; channel++) {
    var data = buffer.getChannelData(channel);
    for (var i = 0; i < data.length; i++) { var v = Math.abs(data[i]); peak = Math.max(peak, v); sum += v*v; if (v >= 0.999) { clipped++; } count++; }
  }
  return {peak:peak, rms:Math.sqrt(sum / Math.max(1,count)), clipped:clipped, seconds:buffer.duration};
}
var drawnReference = null;  // what the waveform shows, so that a change of theme can draw it again
function drawReferenceWave(buffer, startSeconds, endSeconds) {
  drawnReference = [buffer, startSeconds, endSeconds];
  var canvas = $('referenceWave'), ctx = canvas.getContext('2d'), width = canvas.width, height = canvas.height;
  ctx.clearRect(0, 0, width, height); ctx.fillStyle = getComputedStyle(document.body).getPropertyValue('--bg'); ctx.fillRect(0,0,width,height);
  if (!buffer) { return; }
  var begin = Math.max(0, Math.floor((startSeconds || 0) * buffer.sampleRate));
  var finish = Math.min(buffer.length, Math.ceil((endSeconds || buffer.duration) * buffer.sampleRate));
  if (finish <= begin) { return; }
  ctx.strokeStyle = getComputedStyle(document.body).getPropertyValue('--line'); ctx.beginPath(); ctx.moveTo(0,height/2); ctx.lineTo(width,height/2); ctx.stroke();
  var data = buffer.getChannelData(0), step = Math.max(1, Math.floor((finish - begin) / width));
  ctx.strokeStyle = getComputedStyle(document.body).getPropertyValue('--accent'); ctx.beginPath();
  for (var x = 0; x < width; x++) {
    var low = 1, high = -1, from = begin + x*step, to = Math.min(finish,from+step);
    for (var j=from;j<to;j++) { var sample=data[j]; low=Math.min(low,sample); high=Math.max(high,sample); }
    ctx.moveTo(x,(1-high)*height/2); ctx.lineTo(x,(1-low)*height/2);
  }
  ctx.stroke();
  var a = Math.max(0, begin/buffer.sampleRate), b = Math.min(buffer.duration,finish/buffer.sampleRate);
  ctx.fillStyle = 'rgba(138,79,255,0.12)'; ctx.fillRect(a/buffer.duration*width,0,Math.max(0,(b-a)/buffer.duration*width),height);
}
function wavBlob(buffer, startSeconds, endSeconds, targetRate, channelMode) {
  var start = Math.max(0,Math.floor(startSeconds*buffer.sampleRate)), end = Math.min(buffer.length,Math.ceil(endSeconds*buffer.sampleRate));
  var outRate = targetRate || buffer.sampleRate, count = Math.max(1,Math.floor((end-start)*outRate/buffer.sampleRate));
  var sourceChannels = [];
  for (var c=0;c<buffer.numberOfChannels;c++) { sourceChannels.push(buffer.getChannelData(c)); }
  var dataBytes = count*2, bytes = new ArrayBuffer(44+dataBytes), view = new DataView(bytes), at=0;
  function writeText(text) { for(var k=0;k<text.length;k++) view.setUint8(at++,text.charCodeAt(k)); }
  writeText('RIFF'); view.setUint32(at,36+dataBytes,true); at+=4; writeText('WAVE'); writeText('fmt '); view.setUint32(at,16,true); at+=4;
  view.setUint16(at,1,true); at+=2; view.setUint16(at,1,true); at+=2; view.setUint32(at,outRate,true); at+=4;
  view.setUint32(at,outRate*2,true); at+=4; view.setUint16(at,2,true); at+=2; view.setUint16(at,16,true); at+=2;
  writeText('data'); view.setUint32(at,dataBytes,true); at+=4;
  var left=sourceChannels[0], right=sourceChannels[Math.min(1,sourceChannels.length-1)], ratio=buffer.sampleRate/outRate;
  for(var n=0;n<count;n++) {
    var pos=start+n*ratio, idx=Math.min(end-1,Math.floor(pos)), frac=pos-idx, idx2=Math.min(end-1,idx+1);
    var a=left[idx]+(left[idx2]-left[idx])*frac, b=right[idx]+(right[idx2]-right[idx])*frac;
    var sample=channelMode==='left'?a:channelMode==='right'?b:sourceChannels.length===1?a:(a+b)/2;
    sample=Math.max(-1,Math.min(1,sample)); view.setInt16(at,sample<0?sample*32768:sample*32767,true); at+=2;
  }
  return new Blob([bytes],{type:'audio/wav'});
}
function activeTrim() {
  if (!referenceBuffer) { throw new Error(LabText.t('cast.choose_or_record_a_voice')); }
  var start=Number($('trimStart').value), end=Number($('trimEnd').value);
  if (!Number.isFinite(start)||!Number.isFinite(end)||start<0||end<=start||end>referenceBuffer.duration+0.02) { throw new Error(LabText.t('cast.choose_a_valid_trim_range')); }
  if (end-start>60) { throw new Error(LabText.t('cast.this_recording_is_longer_than')); }
  return {start:start,end:end};
}
function previewReferenceClip() {
  var revision=referenceLoadRevision,previewRevision=++referencePreviewRevision;
  try {
    var range=activeTrim(),identity=activeIdentity();
    if(!identity||identity.kind!=='reference'){throw new Error(LabText.t('cast.choose_a_voice_that_clones'));}
    if(!referenceSourceBlob){throw new Error(LabText.t('cast.choose_or_record_a_voice'));}
    var selected=selectedReference(identity,$('referenceVersion'));
    var metadata={filename:referenceSourceFile?referenceSourceFile.name:(selected&&selected.source_name)||'source.wav',edits:fillReferenceMetadata()};
    var encoded=encodeReferenceMetadata(metadata);
    $('referenceStatus').textContent=$('noiseReductionEnabled').checked?LabText.t('cast.creating_denoised_preview'):LabText.t('cast.creating_processed_preview');
    fetch('/api/identities/'+identity.id+'/references/preview',{method:'POST',headers:{'Content-Type':referenceSourceBlob.type||'application/octet-stream','X-Reference-Metadata':encoded},body:referenceSourceBlob})
      .then(function(response){if(!response.ok){return response.json().then(function(result){throw new Error(result.error||response.status);});}return response.blob().then(function(blob){return {blob:blob,headers:response.headers};});})
      .then(function(result){if(revision!==referenceLoadRevision||previewRevision!==referencePreviewRevision)return;setReferencePlayer(result.blob);
        drawReferenceWave(referenceBuffer,range.start,range.end);
        var details=LabText.t('cast.preview_s_mono_hz_rms', {seconds: result.headers.get('X-Reference-Duration'), sample_rate: result.headers.get('X-Reference-Sample-Rate'), rms: result.headers.get('X-Reference-RMS')});details+=referenceQualityText(decodeReferenceQuality(result.headers.get('X-Reference-Quality')));
        if($('noiseReductionEnabled').checked){details+=LabText.t('cast.steady_noise_reduction_is_active');}
        $('referenceAnalysis').textContent=details;$('referenceStatus').textContent=LabText.t('cast.preview_ready_listen_before_saving');})
      .catch(function(error){if(revision===referenceLoadRevision&&previewRevision===referencePreviewRevision)$('referenceStatus').textContent=LabText.t('cast.could_not_create_processed_preview', {message: error.message});});
  } catch(error) { $('referenceStatus').textContent=error.message; }
}
function loadReferenceSource(blob, file, revision) {
  var token=revision===undefined?++referenceLoadRevision:revision;
  if(token!==referenceLoadRevision)return Promise.reject(new Error(LabText.t('cast.the_chosen_recording_changed')));
  referenceSourceFile=null;referenceSourceBlob=null;referenceBuffer=null;
  referenceDecodePending=true;referencePreviewRevision++;$('saveReference').disabled=true;$('saveReferenceVersion').disabled=true;$('previewReference').disabled=true;
  if(file)setReferencePlayer(null);
  return decodeBlob(blob).then(function(buffer) {
    if(token!==referenceLoadRevision){throw new Error(LabText.t('cast.the_chosen_recording_changed_choose'));}
    referenceSourceFile=file||null;referenceSourceBlob=blob;
    referenceBuffer=buffer; $('trimStart').value='0'; $('trimEnd').value=buffer.duration.toFixed(2);
    if(file) {
      $('noiseReductionEnabled').checked=false;$('noiseProfileStart').value='0';$('noiseProfileEnd').value=Math.min(0.30,buffer.duration).toFixed(2);syncNoiseReductionFields();
      setReferencePlayer(file);
      var stats=bufferAnalysis(buffer); $('referenceAnalysis').textContent=(stats.clipped ? LabText.t('cast.file_loaded_clipped', {name: file.name, seconds: buffer.duration.toFixed(2), sample_rate: buffer.sampleRate, channels: buffer.numberOfChannels, clipped: stats.clipped}) : LabText.t('cast.file_loaded', {name: file.name, seconds: buffer.duration.toFixed(2), sample_rate: buffer.sampleRate, channels: buffer.numberOfChannels}));
    }
    drawReferenceWave(buffer,0,buffer.duration); return buffer;
  }).finally(function(){if(token===referenceLoadRevision){referenceDecodePending=false;$('saveReference').disabled=false;$('saveReferenceVersion').disabled=false;$('previewReference').disabled=false;}});
}
function fillFixedVoices() {
  if (!$('voice') || !$('fixedVoice')) { return; }
  $('fixedVoice').textContent=''; Array.from($('voice').options).forEach(function(item){option($('fixedVoice'),item.value,item.textContent);});
  var defaultVoice=Array.from($('fixedVoice').options).find(function(item){return item.value==='af_heart';});
  if(defaultVoice){defaultVoice.selected=true;}
  renderHearButtons();
}
function updateIdentityEngineKind() {
  $('fixedVoiceRow').hidden=$('identityEngine').value!=='kokoro';
  $('customVoiceIdentityRow').hidden=$('identityEngine').value!=='qwen3-tts-1.7b-custom-voice';
  $('phononIdentityRow').hidden=$('identityEngine').value!=='phonon-31m-en';
  if($('identityEngine').value==='phonon-31m-en'&&!phononVoices.length)refreshPhononVoices().catch(function(){});
}
function applyCustomVoiceIdentityOptions(info) {
  var speakers=info.supported_speakers||[],languages=info.supported_languages||[];
  $('presetSpeaker').textContent='';$('presetLanguage').textContent='';
  speakers.forEach(function(value){option($('presetSpeaker'),value,value);});
  languages.forEach(function(value){option($('presetLanguage'),value,languageOptionLabel('qwen3-tts-1.7b-custom-voice',value));});
  if(!speakers.length||!languages.length){$('customVoiceIdentityStatus').textContent=LabText.t('cast.the_loaded_checkpoint_reported_no');return;}
  $('customVoiceIdentityStatus').textContent=LabText.t('cast.checkpoint_summary', {checkpoint: info.checkpoint||'CustomVoice', revision: info.checkpoint_revision||LabText.t('cast.revision_unavailable'), speakers: speakers.length, languages: languages.length});
}
function loadCustomVoiceIdentityOptions() {
  $('loadCustomVoiceIdentity').disabled=true;$('customVoiceIdentityStatus').textContent=LabText.t('cast.loading_the_pinned_local_customvoice');
  return fetchJson('/api/load',{engine:'qwen3-tts-1.7b-custom-voice'}).then(applyCustomVoiceIdentityOptions)
    .catch(function(error){$('customVoiceIdentityStatus').textContent=LabText.t('cast.customvoice_metadata_unavailable', {message: error.message});})
    .then(function(){$('loadCustomVoiceIdentity').disabled=false;});
}
// The newest reading of the Cast library counts. An older answer that arrives after it would bring back what has changed since,
// and empty the editor under a recording just chosen, so it waits for the newer one instead.
var castReading = null;
function refreshCast(preferredCharacter, preferredIdentity) {
  var charBefore=preferredCharacter||$('characterSelect').value, idBefore=preferredIdentity||$('identitySelect').value;
  var reading=fetchJson('/api/cast').then(function(result){
    if(reading!==castReading)return castReading;
    castCharacters=result.characters||[];castLoaded=true;
    $('castEmpty').hidden=castCharacters.length>0;$('castBrowsing').hidden=!castCharacters.length;
    $('performEmpty').hidden=castCharacters.length>0;$('performEditor').hidden=!castCharacters.length;
    [$('characterSelect'),$('performCharacter')].forEach(function(select){
      var before=select.id==='performCharacter'?select.value:charBefore; select.textContent='';
      castCharacters.forEach(function(c){option(select,c.id,c.name);});
      if(castCharacters.some(function(c){return c.id===before;})){select.value=before;} else if(castCharacters.length){select.value=castCharacters[0].id;}
    });
    renderActiveCharacter(idBefore); renderPerformanceCharacter();
    if(typeof renderSampleNotes==='function'){renderSampleNotes();}
    if(window.VoiceLabLibrary) return window.VoiceLabLibrary.refresh();
  }).catch(function(error){
    if(reading!==castReading)return castReading;
    $('referenceStatus').textContent=LabText.t('cast.cast_library_unavailable', {message: error.message});
  });
  castReading=reading;
  return reading;
}
function renderActiveCharacter(preferredIdentity) {
  var character=activeCharacter(); $('identitySelect').textContent='';
  if(!character){clearReferenceEditor();option($('identitySelect'),'',LabText.t('cast.create_or_open_a_character'),true);$('characterNotes').value='';updateCharacterRetirement(null);$('referenceEditor').hidden=true;return;}
  $('characterNotes').value=character.description||'';updateCharacterRetirement(character);
  character.identities.forEach(function(identity){option($('identitySelect'),identity.id,VoiceLabLibrary.identityLabel(identity));});
  if(character.identities.some(function(i){return i.id===preferredIdentity;})){$('identitySelect').value=preferredIdentity;}
  else if(character.identities.length){$('identitySelect').value=character.identities[0].id;}
  renderActiveIdentity();
}
function selectedReference(identity, selector) {
  return identity && identity.references.find(function(ref){return ref.id===selector.value;}) || null;
}
function renderActiveIdentity() {
  clearReferenceEditor();
  var identity=activeIdentity(); $('referenceEditor').hidden=!identity||identity.kind!=='reference';
  $('identityState').textContent=identity?identity.engine_id+' / '+LabText.statusName(identity.status)+(identity.approved_reference_id?LabText.t('cast.approved_recording_v', {version: (identity.references.find(function(r){return r.id===identity.approved_reference_id;})||{}).version}):''):'';
  $('approveFixedIdentity').hidden=!identity||['fixed_voice','preset_voice'].indexOf(identity.kind)<0;
  if(identity&&identity.kind==='preset_voice'){
    $('approveFixedIdentity').textContent=LabText.t('cast.approve_this_preset_voice');
    $('identityState').textContent=LabText.t('cast.revision', {checkpoint: identity.engine_options.checkpoint, checkpoint_revision: identity.engine_options.checkpoint_revision, speaker: identity.engine_options.speaker, language: identity.engine_options.language, status: LabText.statusName(identity.status)});
  }else{$('approveFixedIdentity').textContent=LabText.t('cast.approve_this_preset_voice');}
  if(identity&&identity.kind==='fixed_voice') {
    var savedVoices=(identity.engine_options.voice||'').split(',');
    Array.from($('fixedVoice').options).forEach(function(item){item.selected=savedVoices.indexOf(item.value)>=0;});
    renderHearButtons();
  }
  $('referenceVersion').textContent=''; $('approveReference').textContent='';
  if(identity&&identity.kind==='reference') {
    identity.references.forEach(function(ref){option($('referenceVersion'),ref.id,(ref.retired ? LabText.t('cast.retired_version', {version: ref.version, seconds: ref.duration_seconds.toFixed(2), transcript: ref.transcript.slice(0,60)}) : LabText.t('cast.v_s', {version: ref.version, seconds: ref.duration_seconds.toFixed(2), transcript: ref.transcript.slice(0,60)})));if(!ref.retired)option($('approveReference'),ref.id,LabText.t('cast.v', {version: ref.version, transcript: ref.transcript.slice(0,60)}));});
    if(identity.references.length){$('referenceVersion').value=identity.references[0].id;$('approveReference').value=identity.approved_reference_id||(identity.references.find(function(ref){return !ref.retired;})||{}).id||'';loadSavedReference(identity.references[0]);}
    else { $('referenceAnalysis').textContent=LabText.t('cast.no_version_saved_yet'); }
    $('saveReference').hidden=false;$('saveReferenceVersion').hidden=!identity.references.length;
  }
  updateReferenceRetirement();
  updateReferenceLicence();
  renderPerformanceCharacter();
}
function loadSavedReference(reference) {
  if(!reference){return;}
  var revision=++referenceLoadRevision;
  $('referenceTranscript').value=reference.transcript||''; $('referenceOrigin').value=reference.origin||''; $('referenceAllowedUse').value=reference.allowed_use||'';
  var expiry=$('referenceReleaseExpiry');
  expiry.textContent=[referenceExpiryText(reference)].concat(slateStatementLines(reference)).filter(Boolean).join(' · ');
  expiry.hidden=!expiry.textContent;
  $('trimStart').value=reference.edit.start_seconds||0; $('trimEnd').value=reference.edit.end_seconds||reference.duration_seconds;
  $('referenceRate').value=String(reference.edit.target_sample_rate||reference.sample_rate); $('referenceChannel').value=reference.edit.channel||'mono';
  var noise=reference.edit.noise_reduction||{};$('noiseReductionEnabled').checked=noise.enabled===true;
  $('noiseProfileStart').value=noise.profile_start_seconds===undefined?0:noise.profile_start_seconds;
  $('noiseProfileEnd').value=noise.profile_end_seconds===undefined?0.30:noise.profile_end_seconds;
  $('noiseReductionStrength').value=noise.strength===undefined?0.75:noise.strength;syncNoiseReductionFields();
  fetch(reference.audio_url).then(function(r){if(!r.ok)throw new Error(String(r.status));return r.blob();}).then(function(blob){if(revision===referenceLoadRevision){setReferencePlayer(blob);}}).catch(function(error){if(revision===referenceLoadRevision)$('referenceStatus').textContent=LabText.t('cast.could_not_load_audio', {message: error.message});});
  fetch('/api/references/'+reference.id+'/source').then(function(r){if(!r.ok)throw new Error(String(r.status));return r.blob();}).then(function(blob){return loadReferenceSource(blob,null,revision);})
    .then(function(buffer){$('trimStart').value=reference.edit.start_seconds||0;$('trimEnd').value=reference.edit.end_seconds||reference.duration_seconds;$('referenceRate').value=String(reference.edit.target_sample_rate||reference.sample_rate);$('referenceChannel').value=reference.edit.channel||'mono';drawReferenceWave(buffer,Number($('trimStart').value),Number($('trimEnd').value));$('referenceAnalysis').textContent=(LabText.t('cast.v_s_hz_mono_channel', {version: reference.version, seconds: reference.duration_seconds.toFixed(2), sample_rate: reference.sample_rate, channels: reference.channels, checksum: reference.audio_sha256.slice(0,16)}) + (reference.warnings.length?' / '+reference.warnings.join(' '):''));})
    .catch(function(error){if(revision===referenceLoadRevision)$('referenceStatus').textContent=LabText.t('cast.could_not_preview_the_saved', {message: error.message});});
}
function renderPerformanceCharacter() {
  var character=performanceCharacter(), select=$('performIdentity'), before=select.value; select.textContent='';
  if(!character){option(select,'',LabText.t('cast.open_a_character_first'),true);$('performReference').textContent='';return;}
  var visible=character.identities.filter(function(identity){return !identity.retired;});
  visible.forEach(function(identity){option(select,identity.id,VoiceLabLibrary.identityLabel(identity));});
  if(visible.some(function(i){return i.id===before;})){select.value=before;} else if(visible.length){select.value=visible[0].id;}
  renderPerformanceIdentity();
}
function renderPerformanceIdentity() {
  var character=performanceCharacter(), identity=performanceIdentity();$('performReference').textContent='';
  if(!identity){option($('performReference'),'',LabText.t('cast.no_voice'),true);$('performSupport').textContent=LabText.t('cast.add_a_voice_in_cast');$('performDirectionWrap').hidden=true;$('nativeTags').hidden=true;$('performSettingsPanel').hidden=true;return;}
  var options=identity.engine_options||{}, isPreset=identity.kind==='preset_voice';
  $('performReference').parentElement.hidden=identity.kind!=='reference';
  if(identity.kind==='reference'){
    (identity.references||[]).filter(function(ref){return !ref.retired;}).forEach(function(ref){option($('performReference'),ref.id,(ref.id === identity.approved_reference_id ? LabText.t('cast.approved_version', {version: ref.version, seconds: ref.duration_seconds.toFixed(2)}) : LabText.t('cast.candidate_version', {version: ref.version, seconds: ref.duration_seconds.toFixed(2)})));});
    if(identity.approved_reference_id){$('performReference').value=identity.approved_reference_id;} else if(identity.references&&identity.references.length){$('performReference').value=identity.references[0].id;}
  }
  var schema=performanceCapabilitiesByEngine[identity.engine_id]||{controls:[],direction:{status:'unsupported'}};
  var languageOptions=isPreset?(options.supported_languages||[options.language||'English']):(schema.languages||['English']);
  var identityChanged=lastPerformanceIdentityId!==identity.id;
  var previousLanguage=$('performLanguage').value,defaultLanguage=isPreset?options.language:(languageOptions.indexOf('English')>=0?'English':languageOptions[0]);
  $('performLanguage').textContent='';languageOptions.forEach(function(value){option($('performLanguage'),value,languageOptionLabel(identity.engine_id,value));});
  $('performLanguage').value=!identityChanged&&languageOptions.indexOf(previousLanguage)>=0?previousLanguage:defaultLanguage;
  if(identityChanged){$('performDirection').value=options.default_direction||'';lastPerformanceIdentityId=identity.id;}
  var directionStatus=(schema.direction||{}).status||'unsupported';
  var directionSupported=['supported','worker_verified','experimental'].indexOf(directionStatus)>=0;
  var seeded=(schema.controls||[]).some(function(control){return control.id==='seed';});
  $('performSeed').parentElement.hidden=!seeded;$('variantCount').parentElement.hidden=!seeded;
  $('performDirectionWrap').hidden=!directionSupported;$('actingPreset').parentElement.hidden=!directionSupported;
  $('performSupport').textContent=directionStatus==='experimental'?LabText.t('cast.acting_direction_is_experimental_with'):
    isPreset?LabText.t('cast.checkpoint_preset_no_voice_recording', {speaker: options.speaker, language: $('performLanguage').value}):
    identity.engine_id==='turbo'?LabText.t('cast.voice_recordings_must_be_longer'):
    directionSupported?LabText.t('cast.this_model_takes_an_acting'):
    identity.engine_id==='orig'?LabText.t('cast.text_direction_is_unsupported_for'):
    identity.kind==='fixed_voice'?LabText.t('cast.a_preset_voice_it_clones'):LabText.t('cast.a_voice_cloned_from_a');
  renderPerformanceSettings(identity,schema);
  var native=identity.engine_id==='turbo'||identity.engine_id==='breeze-tts-2'||identity.engine_id==='drama-3'; $('nativeTags').hidden=!native;
  $('nativeTags').textContent=LabText.t('cast.insert_model_native_event');
  if(native){(identity.engine_id==='turbo'?['[laugh]','[chuckle]','[cough]']:identity.engine_id==='drama-3'?['[laughs]','[sighs]','[whispers]']:['(laugh)','(sigh)','(cough)']).forEach(function(tag){var b=document.createElement('button');b.type='button';b.textContent=tag;b.addEventListener('click',function(){insertTag(tag);});$('nativeTags').appendChild(b);});}
  loadPronunciations(character.id);
}
function renderPerformanceSettings(identity,schema){
  var container=$('performSettingsControls');container.textContent='';var controls=schema.controls||[];
  $('performSettingsPanel').hidden=!controls.length;
  controls.forEach(function(control){
    if(control.id==='seed')return;
    var label=document.createElement('label'),title=LabText.label('control.'+control.id, control.label)+(control.status==='experimental'?LabText.t('cast.experimental'):'');
    label.className='field compact';label.textContent=title;var input;
    if(control.type==='select'){
      input=document.createElement('select');(control.choices||[]).forEach(function(value){option(input,value,value);});input.value=control.default;
    }else{
      input=document.createElement('input');input.type='number';input.value=control.default;input.min=control.minimum;input.max=control.maximum;input.step=control.step;
    }
    input.dataset.settingKey=control.id;input.setAttribute('aria-label',LabText.t('cast.for', {title: title, engine_id: identity.engine_id}));
    label.appendChild(input);container.appendChild(label);
  });
}
function insertTag(tag){var field=$('performText'),a=field.selectionStart,b=field.selectionEnd;field.value=field.value.slice(0,a)+tag+field.value.slice(b);field.focus();field.selectionStart=field.selectionEnd=a+tag.length;}
function saveIdentityUpdate(changes) {
  var identity=activeIdentity();if(!identity){return Promise.reject(new Error(LabText.t('cast.choose_a_voice_first')));}
  return fetchJson('/api/identities/'+identity.id+'/update',changes);
}
function syncNoiseReductionFields(){$('noiseProfileFields').hidden=!$('noiseReductionEnabled').checked;$('noiseReductionStrengthValue').textContent=Number($('noiseReductionStrength').value).toFixed(2);}
function decodeReferenceQuality(value){if(!value)return null;try{return JSON.parse(atob(value.replace(/-/g,'+').replace(/_/g,'/')));}catch(error){return null;}}
function referenceQualityText(quality){if(!quality)return '';var text=LabText.t('cast.quality_100', {score: quality.score, verdict: quality.verdict});if(quality.warnings&&quality.warnings.length)text+=' '+quality.warnings.join(' ');return text;}
function encodeReferenceMetadata(metadata){return btoa(Array.from(new TextEncoder().encode(JSON.stringify(metadata)),function(byte){return String.fromCharCode(byte);}).join('')).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');}
function fillReferenceMetadata(){
  var target=Number($('referenceRate').value),edits={start_seconds:Number($('trimStart').value),end_seconds:Number($('trimEnd').value),
    target_sample_rate:target||referenceBuffer.sampleRate,channel:$('referenceChannel').value,
    noise_reduction:{enabled:$('noiseReductionEnabled').checked,profile_start_seconds:Number($('noiseProfileStart').value),
      profile_end_seconds:Number($('noiseProfileEnd').value),strength:Number($('noiseReductionStrength').value)}};
  return edits;
}
function saveUploadedReference(){
  var identity=activeIdentity();if(!identity||!referenceSourceFile){$('referenceStatus').textContent=LabText.t('cast.choose_a_source_file_or');return;}
  var range;try{range=activeTrim();}catch(error){$('referenceStatus').textContent=error.message;return;}
  var analysis=bufferAnalysis(referenceBuffer);if(analysis.rms<0.001){$('referenceStatus').textContent=LabText.t('cast.source_is_silent_too_quiet');return;}
  var metadata={filename:referenceSourceFile.name||'microphone-capture.wav',transcript:$('referenceTranscript').value,
    origin:$('referenceOrigin').value,allowed_use:$('referenceAllowedUse').value,edits:fillReferenceMetadata()};
  $('saveReference').disabled=true;$('referenceStatus').textContent=LabText.t('cast.saving_the_original_audio_and');
  var encoded=encodeReferenceMetadata(metadata);
  fetch('/api/identities/'+identity.id+'/references',{method:'POST',headers:{'Content-Type':referenceSourceFile.type||'application/octet-stream','X-Reference-Metadata':encoded},body:referenceSourceFile})
    .then(function(r){return r.json().then(function(j){if(!r.ok)throw new Error(j.error||r.status);return j.reference;});})
    .then(function(ref){$('referenceStatus').textContent=(LabText.t('cast.saved_immutable_v_s_hz', {version: ref.version, seconds: ref.duration_seconds.toFixed(2), sample_rate: ref.sample_rate, rms: ref.rms_dbfs.toFixed(1)}) + (ref.warnings.length?' / '+ref.warnings.join(' '):'') + referenceQualityText(ref.quality));referenceSourceFile=null;return refreshCast(identity.character_id,identity.id);})
    .catch(function(error){$('referenceStatus').textContent=error.message;}).then(function(){$('saveReference').disabled=false;});
}
function saveEditedReferenceVersion(){
  var identity=activeIdentity(),previous=selectedReference(identity,$('referenceVersion'));if(!previous){return;}
  var body={transcript:$('referenceTranscript').value,origin:$('referenceOrigin').value,allowed_use:$('referenceAllowedUse').value};
  try{Object.assign(body,fillReferenceMetadata());}catch(error){$('referenceStatus').textContent=error.message;return;}
  fetchJson('/api/references/'+previous.id+'/versions',body).then(function(result){$('referenceStatus').textContent=LabText.t('cast.saved_immutable_v_the_approved', {version: result.reference.version});return refreshCast(identity.character_id,identity.id);})
    .catch(function(error){$('referenceStatus').textContent=error.message;});
}
function beginMicCapture(){
  if(!navigator.mediaDevices||!navigator.mediaDevices.getUserMedia){$('referenceStatus').textContent=LabText.t('cast.microphone_capture_is_not_available');return;}
  var revision=referenceLoadRevision;$('micStart').disabled=true;
  navigator.mediaDevices.getUserMedia({audio:{channelCount:2,echoCancellation:false,noiseSuppression:false,autoGainControl:false}}).then(function(stream){
    if(revision!==referenceLoadRevision){stream.getTracks().forEach(function(track){track.stop();});return;}
    micStream=stream;micContext=apiAudioContext();var source=micContext.createMediaStreamSource(stream);micProcessor=micContext.createScriptProcessor(4096,Math.min(2,source.channelCount),1);micChunks=[];
    micProcessor.onaudioprocess=function(event){var chunk=[];for(var c=0;c<event.inputBuffer.numberOfChannels;c++){chunk.push(new Float32Array(event.inputBuffer.getChannelData(c)));}micChunks.push(chunk);};
    var silent=micContext.createGain();silent.gain.value=0;source.connect(micProcessor);micProcessor.connect(silent);silent.connect(micContext.destination);
    $('micStart').hidden=true;$('micStop').hidden=false;$('referenceStatus').textContent=LabText.t('cast.recording_locally_select_stop_recording');
    castMicTimer=setTimeout(stopMicCapture,59000);
  }).catch(function(error){if(revision===referenceLoadRevision)$('referenceStatus').textContent=LabText.t('cast.microphone_could_not_start', {message: error.message});})
    .finally(function(){if(revision===referenceLoadRevision)$('micStart').disabled=false;});
}
function pcmCaptureWav(chunks, sampleRate){
  var channels=chunks.length?chunks[0].length:1,total=chunks.reduce(function(sum,item){return sum+item[0].length;},0),dataBytes=total*channels*2;
  var bytes=new ArrayBuffer(44+dataBytes),view=new DataView(bytes),pos=0;function write(s){for(var i=0;i<s.length;i++)view.setUint8(pos++,s.charCodeAt(i));}
  write('RIFF');view.setUint32(pos,36+dataBytes,true);pos+=4;write('WAVE');write('fmt ');view.setUint32(pos,16,true);pos+=4;view.setUint16(pos,1,true);pos+=2;view.setUint16(pos,channels,true);pos+=2;view.setUint32(pos,sampleRate,true);pos+=4;view.setUint32(pos,sampleRate*channels*2,true);pos+=4;view.setUint16(pos,channels*2,true);pos+=2;view.setUint16(pos,16,true);pos+=2;write('data');view.setUint32(pos,dataBytes,true);pos+=4;
  for(var frame=0;frame<total;frame++){var chunkIndex=0,offset=frame;while(offset>=chunks[chunkIndex][0].length){offset-=chunks[chunkIndex][0].length;chunkIndex++;}for(var ch=0;ch<channels;ch++){var sample=Math.max(-1,Math.min(1,chunks[chunkIndex][ch][offset]));view.setInt16(pos,sample<0?sample*32768:sample*32767,true);pos+=2;}}
  return new Blob([bytes],{type:'audio/wav'});
}
function stopMicCapture(){
  if(!micStream)return;
  clearTimeout(castMicTimer);castMicTimer=null;
  if(micProcessor){micProcessor.disconnect();micProcessor.onaudioprocess=null;}if(micStream){micStream.getTracks().forEach(function(track){track.stop();});}
  var wav=pcmCaptureWav(micChunks,micContext.sampleRate),file=new File([wav],'microphone-capture.wav',{type:'audio/wav'});
  micProcessor=null;micStream=null;micChunks=[];$('micStart').hidden=false;$('micStop').hidden=true;
  loadReferenceSource(wav,file).then(function(){previewReferenceClip();$('referenceStatus').textContent=LabText.t('cast.microphone_capture_is_ready_enter');})
    .catch(function(error){$('referenceStatus').textContent=LabText.t('cast.could_not_prepare_captured_audio', {message: error.message});});
}
var takeCheckLabels={silent_audio:LabText.t('cast.silent'),clipping:LabText.t('cast.possible_clipping'),long_pause:LabText.t('cast.long_pause_inside_the_take'),duration_suspiciously_short:LabText.t('cast.shorter_than_its_text')};
function appendTakeChecks(parent,checks){
  var note=document.createElement('p');note.className='meta take-checks';
  if(!checks||checks.status==='not_recorded'){note.textContent=LabText.t('cast.waveform_checks_were_not_recorded');}
  else if(checks.status==='unavailable'){note.className+=' flagged';note.textContent=LabText.t('cast.waveform_checks_could_not_run', {error: checks.error||LabText.t('cast.error_not_known')});}
  else if(!checks.flags.length){note.textContent=LabText.t('cast.automatic_waveform_checks_found_no');}
  else{note.className+=' flagged';note.textContent=LabText.t('cast.automatic_waveform_checks_flagged_listen', {flags: checks.flags.map(function(flag){
    return flag==='long_pause'?takeCheckLabels[flag]+' ('+checks.longest_pause_seconds.toFixed(1)+' s)':(takeCheckLabels[flag]||flag);}).join('; ')});}
  parent.appendChild(note);
}
var loudnessNotes={silent:LabText.t('cast.no_loudness_reading_the_take'),too_short:LabText.t('cast.no_loudness_reading_under_0'),too_quiet:LabText.t('cast.no_loudness_reading_too_quiet')};
function appendTakeLoudness(parent,loudness){
  var note=document.createElement('p');note.className='meta take-checks';
  if(!loudness||loudness.status==='not_measured'){note.textContent=LabText.t('cast.loudness_has_not_been_measured');}
  else if(loudness.status==='unavailable'){note.textContent=LabText.t('cast.loudness_could_not_be_measured', {reason: loudness.reason||LabText.t('cast.error_not_known')});}
  else{
    var parts=[loudness.integrated_lufs===null?(loudnessNotes[loudness.note]||LabText.t('cast.no_loudness_reading')):LabText.t('cast.loudness_lufs', {lufs: loudness.integrated_lufs.toFixed(1)})];
    if(loudness.sample_peak_dbfs!==null)parts.push(LabText.t('cast.sample_peak_dbfs', {peak: loudness.sample_peak_dbfs.toFixed(1)}));
    if(loudness.true_peak_dbtp!==null)parts.push(LabText.t('cast.true_peak_dbtp', {true_peak: loudness.true_peak_dbtp.toFixed(1)}));
    note.textContent=parts.join(' · ')+'.';
    if(loudness.true_peak_dbtp!==null&&loudness.true_peak_dbtp>-1)note.textContent+=LabText.t('cast.the_true_peak_is_above');
  }
  parent.appendChild(note);
}
function retirementLabel(item){
  var state=item.retirement;
  if(!state)return '';
  return state.reason+(state.inherited?LabText.t('cast.it_is_retired_because_is', {source_label: state.source_label}):'');
}
function retireAction(kind,id,label){
  if(!window.confirm(LabText.t('cast.retire_new_performances_scene_rows', {label: label})))return Promise.resolve(null);
  return fetchJson('/api/retirements',{kind:kind,id:id,reason:''}).then(function(result){
    var parts=[];
    if(result.affected.reference)parts.push(LabText.plural('cast.recording_version_count', result.affected.reference));
    if(result.affected.take)parts.push(LabText.plural('system.take_count', result.affected.take));
    return LabText.t('cast.retired_blocked_with_it_listening', {label: label, affected_items: parts.join(', ')||LabText.t('cast.nothing_else')});
  });
}
function restoreAction(kind,id,label){
  return fetchJson('/api/retirements/restore',{kind:kind,id:id}).then(function(){return LabText.t('cast.restored_restoring_never_re_approves', {label: label});});
}
function purgeAction(kind,id,label){
  return fetchJson('/api/purges/preview?kind='+encodeURIComponent(kind)+'&id='+encodeURIComponent(id)).then(function(preview){
    var counts=preview.would_purge,parts=[];
    if(counts.identity)parts.push(LabText.plural('system.voice_count', counts.identity));
    if(counts.reference)parts.push(LabText.plural('system.voice_recording_count', counts.reference));
    if(counts.take)parts.push(LabText.plural('system.take_count', counts.take));
    if(!window.confirm(LabText.t('cast.permanently_delete_this_removes_and', {label: label, affected_items: parts.join(', ')})))return null;
    return fetchJson('/api/purges',{kind:kind,id:id,confirm:true}).then(function(report){
      var text=LabText.t('cast.deleted_for_good', {deleted_items: parts.join(', ')});
      if(report.external_copies.length)text+=(report.external_copies_truncated ? LabText.t('cast.external_copies_truncated', {paths: report.external_copies.join(', ')}) : LabText.t('cast.external_copies', {paths: report.external_copies.join(', ')}));
      return text;
    });
  });
}
function retirementButton(label,action,after,show){
  var button=document.createElement('button');button.type='button';button.textContent=label;
  button.addEventListener('click',function(){
    button.disabled=true;
    Promise.resolve().then(action).then(function(message){
      if(message===null)return;
      show(message);
      return after();
    }).catch(function(error){show(error.message);}).then(function(){button.disabled=false;});
  });
  return button;
}
function appendTakeRetirement(article,take,after,show){
  var row=document.createElement('div');row.className='cast-actions';
  var note=document.createElement('p');note.className='meta take-checks';
  if(take.retired){
    note.className+=' flagged';note.textContent=LabText.t('cast.new_use_is_blocked_listening', {retirement: retirementLabel(take)});
    if(!take.retirement.inherited)row.appendChild(retirementButton(LabText.t('cast.restore_take'),function(){return restoreAction('take',take.id,LabText.t('cast.this_take'));},after,show));
    row.appendChild(retirementButton(LabText.t('cast.delete_this_take_for_good'),function(){return purgeAction('take',take.id,'this take');},after,show));
  }else row.appendChild(retirementButton(LabText.t('cast.retire_take'),function(){return retireAction('take',take.id,'this take');},after,show));
  article.appendChild(note);article.appendChild(row);
}
function selectedReferenceVersion(){
  var identity=activeIdentity();
  return identity&&(identity.references||[]).find(function(ref){return ref.id===$('referenceVersion').value;})||null;
}
function updateCharacterRetirement(character){
  $('retireCharacter').hidden=!character||character.retired;
  $('restoreCharacter').hidden=!character||!character.retired;
  $('characterRetirement').textContent=character&&character.retired?retirementLabel(character):'';
}
function changeCharacterRetirement(action){
  var character=activeCharacter();if(!character)return Promise.resolve();
  $('retireCharacter').disabled=$('restoreCharacter').disabled=true;
  return action('character',character.id,LabText.t('cast.this_character')).then(function(message){
    if(message===null)return;
    return refreshCast(character.id).then(function(){$('characterRetirement').textContent=message;});
  }).catch(function(error){$('characterRetirement').textContent=error.message;})
    .then(function(){$('retireCharacter').disabled=$('restoreCharacter').disabled=false;});
}
function updateReferenceRetirement(){
  var ref=selectedReferenceVersion();
  $('retireReference').hidden=!ref||ref.retired;
  $('restoreReference').hidden=!ref||!ref.retired||!!(ref.retirement&&ref.retirement.inherited);
  $('purgeReference').hidden=!ref||!ref.retired;
  $('referenceRetirement').textContent=ref&&ref.retired?retirementLabel(ref):'';
}
function updateReferenceLicence() {
  var ref = selectedReferenceVersion();
  $('referenceLicence').hidden = !ref || ref.retired;
  $('referenceLicenceRating').value = ref ? ref.licence_rating || '' : '';
  $('referenceLicenceStatus').textContent = '';
}
/** @param {any} parent @param {any} licence @param {boolean} [unrated] a recording nobody has rated: not the same as one rated "not cleared" */
function appendLicenceBadge(parent, licence, unrated) {
  var labels = {
    unrated: ['', LabText.t('cast.licence_unrated')],
    yes: ['✓', LabText.t('cast.licence_yes')],
    conditions: ['!', LabText.t('cast.licence_conditions')],
    unclear: ['?', LabText.t('cast.licence_unclear')],
    no: ['✕', LabText.t('cast.licence_no')],
  };
  var rating = unrated ? 'unrated' : licence.rating, label = labels[rating];
  if (!label) return;
  var badge = document.createElement('span');
  badge.className = 'licence-badge ' + rating;
  badge.textContent = label.filter(Boolean).join(' ');
  badge.title = licence.reason;
  badge.setAttribute('aria-description', licence.reason);
  parent.appendChild(badge);
}
function renderTakes(takes){
  closeUnlistedTakeEditors(takes);
  var container=$('takeList');container.textContent='';if(!takes.length){container.textContent=LabText.t('cast.no_saved_takes_for_this');return;}
  takes.slice().reverse().forEach(function(take){var article=document.createElement('article'),title=document.createElement('strong');title.textContent=LabText.t('cast.s', {character_name: take.character_name, identity_label: take.identity_label, line_id: take.line_id, status: LabText.statusName(take.status), seconds: take.duration_seconds.toFixed(2)});article.appendChild(title);
    if(take.licence)appendLicenceBadge(article,take.licence);
    var player=document.createElement('audio');player.controls=true;player.src=take.audio_url;article.appendChild(player);
    var detail=document.createElement('p');detail.className='meta';detail.textContent=(LabText.t('cast.text_sent_revision', {spoken_text: take.spoken_text, backend: take.model.backend, checkpoint: take.model.checkpoint, checkpoint_revision: take.model.checkpoint_revision, mode: take.model.mode||''}) + (take.edit?'\n'+takeEditNote(take):''));article.appendChild(detail);appendTakeChecks(article,take.waveform_checks);appendTakeLoudness(article,take.loudness);
    var provenance=document.createElement('details'),provenanceTitle=document.createElement('summary'),provenanceBody=document.createElement('pre');
    provenanceTitle.textContent=LabText.t('cast.effective_settings_and_provenance');provenanceBody.className='meta';
    provenanceBody.textContent=JSON.stringify({effective_settings:take.model.effective_settings||{},voice_identity:take.model.voice_identity||null,
      reference_version_id:take.reference_version_id||null,licence:take.licence,provenance:take.provenance||{}},null,2);
    provenance.appendChild(provenanceTitle);provenance.appendChild(provenanceBody);article.appendChild(provenance);
    var actions=document.createElement('div');actions.className='cast-actions';[['selected',LabText.t('cast.select')],['candidate',LabText.t('cast.keep_as_candidate')],['rejected',LabText.t('cast.reject')]].forEach(function(pair){var button=document.createElement('button');button.type='button';button.textContent=pair[1];button.addEventListener('click',function(){fetchJson('/api/takes/'+take.id+'/update',{status:pair[0],rating:pair[0]==='selected'?5:null}).then(loadCurrentTakes).catch(function(error){$('performError').textContent=error.message;});});actions.appendChild(button);});
    var newReference=document.createElement('button');newReference.type='button';newReference.textContent=LabText.t('cast.make_a_voice_recording_from');newReference.addEventListener('click',function(){var identity=performanceIdentity();if(!identity||identity.id!==take.identity_id||identity.kind!=='reference'){ $('performError').textContent=LabText.t('cast.choose_this_take_s_voice');return;}fetchJson('/api/identities/'+identity.id+'/references/from-take',{take_id:take.id}).then(function(result){$('performError').textContent=LabText.t('cast.created_recording_v_with_inherited', {version: result.reference.version});return refreshCast(identity.character_id,identity.id);}).catch(function(error){$('performError').textContent=error.message;});});actions.appendChild(newReference);var voiceMatch=document.createElement('button');voiceMatch.type='button';voiceMatch.textContent=LabText.t('cast.check_voice_match');var matchNote=document.createElement('p');matchNote.className='meta';voiceMatch.addEventListener('click',function(){matchNote.textContent=LabText.t('cast.measuring_the_voice_match');fetchJson('/api/takes/'+take.id+'/voice-match').then(function(result){var m=result.voice_match;matchNote.textContent=m.available?(LabText.t('cast.voice_match_proxy_calibrated_on', {score: m.score.toFixed(2), assessment: {likely_same:LabText.t('cast.similar_to_recording'),uncertain:LabText.t('cast.match_uncertain'),likely_different:LabText.t('cast.different_from_recording')}[m.band]})):m.reason;}).catch(function(error){matchNote.textContent=error.message;});});actions.appendChild(voiceMatch);article.appendChild(actions);article.appendChild(matchNote);appendTakeEditor(article,take,actions,loadCurrentTakes,function(message){$('performStatus').textContent=message;});if(take.retired)Array.from(actions.querySelectorAll('button')).forEach(function(b){if(b.textContent!==LabText.t('cast.check_voice_match'))b.disabled=true;});appendTakeRetirement(article,take,loadCurrentTakes,function(message){$('performStatus').textContent=message;});container.appendChild(article);});
}
var takeLoadRevision=0;
function loadCurrentTakes(){
  var request=++takeLoadRevision,identity=performanceIdentity(),line=$('lineId').value||'';
  $('takeList').textContent=identity?LabText.t('cast.loading_saved_takes'):'';
  if(!identity){renderTakes([]);return Promise.resolve();}
  var query=new URLSearchParams({identity_id:identity.id,line_id:line});
  return fetchJson('/api/takes?'+query.toString()).then(function(result){
    var current=performanceIdentity();
    if(request===takeLoadRevision&&current&&current.id===identity.id&&($('lineId').value||'')===line)renderTakes(result.takes||[]);
  });
}
function performanceSettings(identity, seed){
  var schema=performanceCapabilitiesByEngine[identity.engine_id]||{controls:[]},settings={};
  (schema.controls||[]).forEach(function(control){
    if(control.id==='seed'){settings.seed=Number(seed);return;}
    var input=$('performSettingsControls').querySelector('[data-setting-key="'+control.id+'"]');
    var value=input?input.value:control.default;
    settings[control.id]=control.type==='select'?value:Number(value);
  });
  return settings;
}
function generatePerformanceSet(){
  var identity=performanceIdentity();if(!identity){$('performError').textContent=LabText.t('cast.choose_a_voice');return;}
  var count=Math.max(1,Math.min(8,Math.floor(Number($('variantCount').value))||1)),seed=Number.isFinite(Number($('performSeed').value))?Number($('performSeed').value):42;
  var settings=performanceSettings(identity,seed);
  if(!Object.prototype.hasOwnProperty.call(settings,'seed'))count=1;
  var base={identity_id:identity.id,line_id:$('lineId').value,text:$('performText').value,language:$('performLanguage').value,
    direction:$('performDirection').value,reference_version_id:$('performReference').value||null,use_pronunciations:$('usePronunciations').checked,
    settings:settings};
  var run={count:count,index:1,done:0,started:performance.now(),stopRequested:false};performRun=run;
  $('performGenerate').disabled=true;$('performStop').hidden=count<2;$('performError').textContent='';
  var ticker=setInterval(function(){$('performStatus').textContent=performStatusText(run);},500);
  function next(i){
    if(i>=count||run.stopRequested)return Promise.resolve();
    run.index=i+1;run.started=performance.now();$('performStatus').textContent=performStatusText(run);
    /** @type {Record<string, any>} */
    var candidateSettings=Object.assign({},base.settings);
    if(Object.prototype.hasOwnProperty.call(candidateSettings,'seed'))candidateSettings.seed=(seed+i)%2147483648;
    var body=Object.assign({},base,{settings:candidateSettings});
    return fetch('/api/performance',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
      .then(function(response){if(!response.ok)return response.json().then(function(j){throw new Error(j.error||response.status);});return response.blob();})
      .then(function(){run.done++;return loadCurrentTakes();}).then(function(){return next(i+1);});
  }
  next(0).then(function(){$('performStatus').textContent=run.done<count?LabText.t('cast.stopped_after_of_takes_the', {done: run.done, count: count}):LabText.t('cast.takes_made_each_has_its');})
    .catch(function(error){$('performError').textContent=LabText.t('cast.previously_completed_takes_remain_saved', {message: error.message});$('performStatus').textContent=LabText.t('cast.generation_stopped_before_the_set');})
    .then(function(){clearInterval(ticker);if(performRun===run)performRun=null;$('performStop').hidden=true;$('performGenerate').disabled=false;});
}
var performRun=null;
function performStatusText(run){
  return ((run.count > 1 ? LabText.t('cast.making_take_in_sequence', {index: run.index, count: run.count, seconds: Math.round((performance.now()-run.started)/1000)}) : LabText.t('cast.making_take_of_s', {index: run.index, count: run.count, seconds: Math.round((performance.now()-run.started)/1000)})) + (run.stopRequested?LabText.t('cast.stopping_after_current_take'):''));
}
function stopPerformanceSet(){
  if(performRun&&!performRun.stopRequested){performRun.stopRequested=true;$('performStatus').textContent=performStatusText(performRun);}
}
function loadPronunciations(characterId){fetchJson('/api/pronunciations?character_id='+encodeURIComponent(characterId)).then(function(result){$('pronunciationList').textContent=(result.pronunciations||[]).map(function(item){return item.source+' → '+item.replacement;}).join(' · ')||LabText.t('cast.no_pronunciation_entries_yet');});}

// A Voice Slate clip comes from a file picked here or from the inbox, where Voice Slate's Send to Voice Lab puts it (suite
// contract 6). Both are checked by this Lab only, and one form previews and imports either. Preview makes no Cast entry.
/** @type {{file?: File, inbox?: string, button?: HTMLElement} | null} */
var slateSource = null;
var slateReviewedSidecar = null;
function slateAnswer(response) {
  return response.json().then(function (result) {
    if (!response.ok) throw new Error(LabText.error(result, LabText.t('cast.could_not_read_the_voice')));
    return result;
  });
}
function postSlateBundle(path, file) {
  return fetch('/api/cast/slate-clip/' + path, {
    method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file,
  }).then(slateAnswer);
}
function postInbox(name, action, body) {
  return fetch('/api/inbox/' + encodeURIComponent(name) + '/' + action, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}),
  }).then(slateAnswer);
}
function slateStatus(source) {
  return source && source.inbox ? $('slateInboxStatus') : $('slateImportStatus');
}
// Show a checked clip in the form: what it is, the speaker's name to start from, the models and the draft question.
function referenceExpiryText(record) {
  return record.release_expires
    ? LabText.t(record.release_expired ? 'cast.permission_expired_on' : 'cast.permission_valid_through', {date:record.release_expires})
    : '';
}
// The speaker's optional statements a Voice Slate clip carried (recorder_clip.ADULT_STATEMENTS), one line each.
function slateStatementLines(record) {
  return [record.adult_use_confirmed === true ? LabText.t('cast.statement_adult_use') : '',
    record.speaker_adult_confirmed === true ? LabText.t('cast.statement_speaker_adult') : ''].filter(Boolean);
}
function showSlateClip(clip, engines) {
  var picker = $('slateEngine'), draft = clip.transcript_status === 'asr_draft';
  var speaker = clip.speaker_display_name || clip.speaker || '';
  slateReviewedSidecar = clip.sidecar_sha256;
  $('slateClipDetails').textContent = [
    [speaker, clip.file, Number(clip.seconds).toFixed(2) + ' s'].filter(Boolean).join(' · '),
    clip.transcript,
    LabText.t('cast.origin', {origin: clip.origin}),
    LabText.t('cast.allowed_use', {allowed_use: clip.allowed_use}),
    referenceExpiryText(clip),
  ].concat(slateStatementLines(clip), clip.warnings).filter(Boolean).join('\n');
  $('slateCharacter').value = speaker.slice(0,80);
  picker.textContent = '';
  engines.forEach(function (engine) {
    option(picker, engine, sceneModelName(engine));
  });
  $('slateAcceptDraft').checked = false;
  $('slateDraftLabel').hidden = !draft;
  $('slateAcceptDraft').required = draft;
  $('slateImportGo').disabled = false;
  $('slateImportForm').hidden = false;
}
// Put the form back under the file box and close it. An inbox clip's Preview button says it is closed again.
function closeSlateForm() {
  var source = slateSource;
  slateSource = null;
  slateReviewedSidecar = null;
  $('slateImportForm').hidden = true;
  $('slateImportCancel').hidden = true;
  $('slateFormHome').appendChild($('slateImportForm'));
  if (source && source.button) source.button.setAttribute('aria-expanded', 'false');
}
$('slateBundle').addEventListener('change', function () {
  var file = this.files && this.files[0];
  closeSlateForm();
  slateSource = file ? {file: file} : null;
  var source = slateSource;
  $('slateImportStatus').textContent = file ? LabText.t('cast.checking_the_clip_and_its') : '';
  if (!file) return;
  postSlateBundle('preview', file).then(function (result) {
    if (slateSource !== source) return;
    showSlateClip(result.clip, result.engines);
    $('slateImportStatus').textContent = LabText.t('cast.the_kept_wav_hash_and');
  }).catch(function (error) {
    if (slateSource === source) $('slateImportStatus').textContent = error.message;
  });
});
$('slateImportCancel').addEventListener('click', function () {
  var source = slateSource;
  closeSlateForm();
  if (source && source.button) source.button.focus();
});
$('slateImportForm').addEventListener('submit', function (event) {
  event.preventDefault();
  var source = slateSource;
  if (!source || !slateReviewedSidecar) return;
  var character = $('slateCharacter').value.trim(), engine = $('slateEngine').value, draft = $('slateAcceptDraft').checked;
  var request;
  if (source.file) {
    request = postSlateBundle('import?' + new URLSearchParams({
      character: character, engine_id: engine, create_character: '1',
      sidecar_sha256: slateReviewedSidecar, accept_draft: draft ? '1' : '0',
    }), source.file);
  } else {
    request = postInbox(source.inbox, 'import', {
      character: character, engine_id: engine, create_character: true,
      sidecar_sha256: slateReviewedSidecar, accept_draft: draft,
    });
  }
  $('slateImportGo').disabled = true;
  slateStatus(source).textContent = LabText.t('cast.importing_the_kept_clip');
  request.then(function (result) {
    if (slateSource !== source) return;
    var done = LabText.t('cast.review_the_recording_and_approve', {import_status: result.status === 'already_registered' ? LabText.t('cast.slate_clip_registered') : LabText.t('cast.slate_clip_imported')});
    if (source.inbox && result.cleared === false) done += ' ' + LabText.t('cast.inbox_not_cleared');
    if (source.inbox && result.cleared !== false) removeInboxItem(source.inbox);
    closeSlateForm();
    if (source.file) $('slateBundle').value = '';
    slateStatus(source).textContent = done;
    $('castEditor').open = true;
    return refreshCast(result.character_id, result.identity_id);
  }).catch(function (error) {
    if (slateSource === source) {
      slateStatus(source).textContent = error.message;
      $('slateImportGo').disabled = false;
    }
  });
});

// The inbox. The page looks when it gets focus and every 10 seconds while it is shown, never more often (contract 6).
var INBOX_SECONDS = 10;
var inboxLooked = 0, inboxTimer = null, inboxLooking = false, inboxEngines = [], inboxNames = [], inboxItemCount = 0;
function inboxSignature(file) {
  return [file.state, file.size, file.sent, file.code || '', file.problem || '', file.clip ? file.clip.sidecar_sha256 : ''].join('|');
}
// The speaker of a checked clip; otherwise the name the sender gave, without the time and sender the inbox put before it.
function inboxFileLabel(file) {
  if (file.clip) return file.clip.speaker_display_name || file.clip.speaker || file.clip.file;
  var given = file.sender ? file.name.replace(/^\d{8}T\d{6}Z-/, '') : file.name;
  return file.sender && given.startsWith(file.sender + '-') ? given.slice(file.sender.length + 1) : file.name;
}
function inboxRefusal(file) {
  if (file.code === 'kind') return LabText.t('cast.inbox_refused_kind');
  if (file.code === 'size') return LabText.t('cast.inbox_refused_size', {file_size: formatBytes(file.size)});
  if (file.code === 'unreadable') return LabText.t('cast.inbox_refused_unreadable');
  return LabText.t('cast.inbox_refused_clip', {problem: file.problem});
}
function inboxItem(file) {
  var item = document.createElement('li'), id = 'inboxItem' + (++inboxItemCount);
  item.className = 'inbox-item';
  item.dataset.name = file.name;
  item.dataset.signature = inboxSignature(file);
  var head = document.createElement('p'), who = document.createElement('strong');
  head.id = id;
  who.textContent = inboxFileLabel(file);
  var facts = [];
  if (file.clip) facts.push(Number(file.clip.seconds).toFixed(1) + ' s');
  if (file.sent) facts.push(LabText.t('cast.inbox_sent', {time: LabText.dateTime(new Date(file.sent))}));
  facts.push(formatBytes(file.size));
  head.append(who, ' · ' + facts.join(' · '));
  var words = document.createElement('p');
  words.className = 'meta';
  if (file.state === 'ready') {
    words.textContent = '“' + file.clip.transcript + '”' + (file.clip.transcript_status === 'asr_draft' ? ' ' + LabText.t('cast.inbox_draft') : '');
  } else if (file.state === 'checking') {
    words.textContent = LabText.t('cast.checking_the_clip_and_its');
  } else {
    words.textContent = inboxRefusal(file);
  }
  var actions = document.createElement('div');
  actions.className = 'cast-actions';
  if (file.state === 'ready') {
    var preview = document.createElement('button');
    preview.type = 'button';
    preview.textContent = LabText.t('cast.inbox_preview');
    preview.setAttribute('aria-describedby', id);
    preview.setAttribute('aria-expanded', 'false');
    preview.addEventListener('click', function () { previewInboxClip(file, item, preview); });
    actions.append(preview);
  }
  var dismiss = document.createElement('button');
  dismiss.type = 'button';
  dismiss.textContent = LabText.t('cast.inbox_dismiss');
  dismiss.setAttribute('aria-describedby', id);
  dismiss.addEventListener('click', function () { dismissInboxFile(file, dismiss); });
  actions.append(dismiss);
  item.append(head, words, actions);
  return item;
}
function previewInboxClip(file, item, button) {
  if (slateSource && slateSource.inbox === file.name) {
    closeSlateForm();
    return;
  }
  closeSlateForm();
  slateSource = {inbox: file.name, button: button};
  showSlateClip(file.clip, inboxEngines);
  $('slateImportCancel').hidden = false;
  item.appendChild($('slateImportForm'));
  button.setAttribute('aria-expanded', 'true');
  $('slateInboxStatus').textContent = '';
  $('slateCharacter').focus();
}
function dismissInboxFile(file, button) {
  var focused = button === document.activeElement;  // before the button is disabled, which can take the focus from it
  button.disabled = true;
  postInbox(file.name, 'dismiss').then(function () {
    removeInboxItem(file.name, focused);
    $('slateInboxStatus').textContent = LabText.t('cast.inbox_dismissed', {name: inboxFileLabel(file)});
  }).catch(function (error) {
    button.disabled = false;
    $('slateInboxStatus').textContent = error.message;
  });
}
function inboxItemFor(name) {
  return [...$('slateInboxList').children].find(function (item) {
    return item instanceof HTMLElement && item.dataset.name === name;
  });
}
// Take a file off the list at once after its import or Dismiss; the next look agrees. The focus moves on to the next file,
// or to the list's heading when it was the last.
function removeInboxItem(name, focused) {
  var item = inboxItemFor(name);
  if (!item) return;
  var hadFocus = focused || item.contains(document.activeElement) || Boolean(slateSource && slateSource.inbox === name);
  if (slateSource && slateSource.inbox === name) closeSlateForm();
  var next = item.nextElementSibling || item.previousElementSibling;
  item.remove();
  inboxNames = inboxNames.filter(function (other) { return other !== name; });
  showInboxCount();
  if (!hadFocus) return;
  var target = next && next.querySelector('button');
  if (target instanceof HTMLElement) target.focus();
  else if (inboxNames.length) $('slateInboxTitle').focus();
  else $('castTitle').focus();
}
function showInboxCount() {
  var count = inboxNames.length;
  var slateCount = inboxNames.filter(function (name) { return /^\d{8}T\d{6}Z-voice-slate-.+\.voiceslate$/i.test(name); }).length;
  $('slateInbox').hidden = count === 0;
  $('slateInboxTitle').textContent = LabText.plural(slateCount === count ? 'cast.inbox_from_voice_slate' : 'cast.inbox_waiting', count);
  $('connectedSlateCount').textContent = LabText.plural('system.slate_clips_waiting', slateCount);
  $('inboxNavCount').hidden = count === 0;
  $('inboxNavNumber').textContent = String(count);
  $('inboxNavWords').textContent = ', ' + LabText.plural('cast.inbox_waiting', count);
}
function renderInbox(answer) {
  var list = $('slateInboxList'), files = answer.files || [];
  inboxEngines = answer.engines || [];
  inboxNames = files.map(function (file) { return file.name; });
  [...list.children].forEach(function (item) {
    if (!(item instanceof HTMLElement) || inboxNames.indexOf(item.dataset.name) >= 0) return;
    if (slateSource && slateSource.inbox === item.dataset.name) {
      closeSlateForm();
      $('slateInboxStatus').textContent = LabText.t('cast.inbox_gone');
    }
    item.remove();
  });
  files.forEach(function (file, index) {
    var item = inboxItemFor(file.name);
    // An open preview keeps its place: its form may hold what the person typed.
    var open = Boolean(slateSource && slateSource.inbox === file.name);
    if (!item || (item.dataset.signature !== inboxSignature(file) && !open)) {
      var fresh = inboxItem(file);
      if (item) item.replaceWith(fresh);
      item = fresh;
    }
    if (list.children[index] !== item) list.insertBefore(item, list.children[index] || null);
  });
  showInboxCount();
}
function lookInInbox() {
  clearTimeout(inboxTimer);
  inboxTimer = null;
  if (document.visibilityState === 'hidden' || inboxLooking) return;
  var wait = inboxLooked + INBOX_SECONDS * 1000 - Date.now();
  if (wait > 0) {
    inboxTimer = setTimeout(lookInInbox, wait);
    return;
  }
  inboxLooking = true;
  inboxLooked = Date.now();
  fetchJson('/api/inbox').then(renderInbox).catch(function () {}).then(function () {
    inboxLooking = false;
    inboxTimer = setTimeout(lookInInbox, INBOX_SECONDS * 1000);
  });
}
window.addEventListener('focus', lookInInbox);
document.addEventListener('visibilitychange', lookInInbox);
lookInInbox();
