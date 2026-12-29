const {englishPageText} = require('./page_source.cjs');
const labText = englishPageText();
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const {pageSource}=require('./page_source.cjs');
const source=fs.readFileSync(path.join(__dirname,'..','web', 'voice_library.js'),'utf8');
const page=pageSource();
function harness(){
  const fields={},calls=[],ready=[];
  function create(tag){
    const item={tag,children:[],value:'',checked:false,hidden:false,handlers:{},attributes:{},classList:{items:[],add(name){this.items.push(name);}},
      appendChild(child){this.children.push(child);},append(...items){this.children.push(...items);},
      addEventListener(type,fn){this.handlers[type]=fn;},setAttribute(key,value){this.attributes[key]=value;},
      querySelectorAll(tag){return this.children.flatMap(child=>[...(child.tag===tag?[child]:[]),...(child.querySelectorAll?child.querySelectorAll(tag):[])]);},
      dispatchEvent(event){return this.handlers[event.type]?.call(this,event);},pause(){this.paused=true;},scrollIntoView(){this.scrolled=true;}};
    let text='';Object.defineProperty(item,'textContent',{get(){return text+this.children.map(c=>c.textContent||'').join('');},set(value){text=value;this.children=[];}});
    Object.defineProperty(item,'options',{get(){return this.children.filter(c=>c.tag==='option');}});
    return item;
  }
  function el(id){return fields[id]||(fields[id]=create(id));}
  const models=['drama-3','qwen3-tts-1.7b-base','voxcpm2','kokoro','orig'];
  const names=['Mara · Lantern keeper','Orin · Old cartographer','Veda · Sky courier','Tomas · Stone warden','Sable · Moon scholar',
    'Nell · Spark mechanic','Cedric · River archivist','Iris · Weather reader','Pippa · Clockwork guide','Bran · Harbor watch'];
  const voices=names.map((name,i)=>({id:'id'+i,identity_id:'id'+i,character_id:'char'+i,character_name:name,identity_label:'Audition candidate',
    identity_status:'candidate',identity_kind:i===8?'fixed_voice':'reference',
    engine_id:i<5?'drama-3':i<7?'qwen3-tts-1.7b-base':i===7?'voxcpm2':i===8?'kokoro':'orig',
    generation_engine_id:i<5?'drama-3':i<7?'qwen3-tts-1.7b-voice-design':i===7?'voxcpm2':i===8?'kokoro':'orig',
    preferred_reference_id:i===8?null:'ref'+i,preferred_reference_available:i!==8,reference_count:i===8?0:1,
    engine_options:i===8?{voice:'bf_alice,bf_emma'}:{},audition:{audio_url:'/take'+i,language:i===8?'British English':'English',settings:i===8?{speed:1.05}:{}}}));
  const data={voices};
  const ctx=vm.createContext({LabText: labText, document:{getElementById:el,createElement:create,addEventListener(type,fn){ready.push(fn);}},location:{hash:''},
    Event:class{constructor(type){this.type=type;}},option(select,value,text){const option=create('option');option.value=value;option.textContent=text;select.appendChild(option);},
    async fetchJson(url){calls.push(url);return data;},async loadReferences(){calls.push('references');},
    castVoicesChanged(){},async refreshCast(character,identity){calls.push(['cast',character,identity]);},renderPerformanceCharacter(){calls.push('performCharacter');},
    renderPerformanceIdentity(){calls.push('performIdentity');},async loadCurrentTakes(){calls.push('takes');},refresh(){calls.push('refresh');},updateValues(){calls.push('values');},
    referenceRows:voices.filter(v=>v.identity_kind==='reference').map(v=>({path:'/ref/'+v.id,reference_version_id:v.preferred_reference_id}))});
  ctx.window=ctx;vm.runInContext(source,ctx);
  vm.runInContext(page.slice(page.indexOf('function retirementLabel('),page.indexOf('function renderTakes(')),ctx);ready.forEach(fn=>fn());
  models.forEach(id=>ctx.option(el('engine'),id,id));['bf_alice','bf_emma','af_heart'].forEach(id=>ctx.option(el('voice'),id,id));
  ['British English','American English'].forEach(id=>ctx.option(el('kokoroLanguage'),id,id));
  ['English','British English'].forEach(id=>ctx.option(el('performLanguage'),id,id));
  ['English','Chinese'].forEach(id=>ctx.option(el('qwenLanguage'),id,id));
  voices.filter(v=>v.preferred_reference_id).forEach(v=>ctx.option(el('performReference'),v.preferred_reference_id,v.preferred_reference_id));
  return {ctx,el,calls,voices,data};
}
test('a retired saved voice shows its reason, restore and purge, and cannot start new use',async()=>{
  const h=harness();h.data.voices[0]={...h.data.voices[0],retired:true,retirement:{reason:'Owner withdrew permission.',inherited:false,source_label:'its voice'}};
  h.el('showRetiredVoices').checked=true;await h.ctx.VoiceLabLibrary.refresh();
  assert.deepEqual(h.calls.filter(call=>typeof call==='string'&&call.startsWith('/api/voice-library')),['/api/voice-library?include_retired=1']);
  const card=h.el('voiceGallery').children[0];
  const button=text=>card.querySelectorAll('button').find(item=>item.textContent===text);
  assert.equal(button('Use in Model studio').disabled,true);
  assert.equal(button('Perform lines').disabled,true);
  assert.equal(button('Edit voice').disabled,false);
  assert.ok(button('Restore voice'));assert.ok(button('Delete this voice for good…'));assert.equal(button('Retire voice'),undefined);
  assert.match(card.textContent,/Owner withdrew permission\. New use is blocked/);
  assert.ok(card.classList.items.includes('retired'));
});

test('the report of a delete, retire or restore on a voice card stays above the count after the cards are redrawn',async()=>{
  const h=harness();h.data.voices[0]={...h.data.voices[0],retired:true,retirement:{reason:'Owner withdrew permission.',inherited:false,source_label:'its voice'}};
  h.el('showRetiredVoices').checked=true;await h.ctx.VoiceLabLibrary.refresh();
  const report='Deleted for good: 1 voice, 1 voice recording, 2 takes. Copies outside Cast still hold this audio: out/exports/a.wav. Cast does not delete them; remove them yourself.';
  h.ctx.purgeAction=async()=>{h.data.voices=h.data.voices.slice(1);return report;};
  const card=h.el('voiceGallery').children[0];
  await card.querySelectorAll('button').find(item=>item.textContent==='Delete this voice for good…').handlers.click();
  for(let i=0;i<20&&!h.el('voiceLibraryStatus').textContent.startsWith(report+'\n');i++)await new Promise(resolve=>setImmediate(resolve));
  assert.equal(h.el('voiceGallery').children.length,9);
  assert.equal(h.el('voiceLibraryStatus').textContent,report+'\n9 voices\nListen below, then choose where to use a voice.');
  h.ctx.restoreAction=async()=>{throw new Error('Restore failed.');};
  h.data.voices[0]={...h.data.voices[0],retired:true,retirement:{reason:'Paused.',inherited:false,source_label:'its voice'}};await h.ctx.VoiceLabLibrary.refresh();
  await h.el('voiceGallery').children[0].querySelectorAll('button').find(item=>item.textContent==='Restore voice').handlers.click();
  for(let i=0;i<20&&h.el('voiceLibraryStatus').textContent!=='Restore failed.';i++)await new Promise(resolve=>setImmediate(resolve));
  assert.equal(h.el('voiceLibraryStatus').textContent,'Restore failed.');
});

test('the library shows all ten named cards and previews, including the fixed blend',async()=>{
  const h=harness();await h.ctx.VoiceLabLibrary.refresh();
  assert.equal(h.el('voiceGallery').children.length,10);
  assert.equal(h.el('voiceGallery').querySelectorAll('audio').length,10);
  assert.deepEqual(h.el('voiceGallery').querySelectorAll('h3').map(n=>n.textContent),['Mara','Orin','Veda','Tomas','Sable','Nell','Cedric','Iris','Pippa','Bran']);
  const text=h.el('voiceGallery').textContent;assert.match(text,/Created with Qwen VoiceDesign 1.7B/);assert.match(text,/Generate dialogue with Qwen Base 1.7B/);
  assert.match(text,/Saved Kokoro blend: bf_alice,bf_emma/);assert.match(h.el('voiceLibraryStatus').textContent,/^10 voices\nListen below/);
});
test('a new preset voice names its own model and is not called a blend',async()=>{
  // Before any take, the service gives no model for a voice's audition; a preset voice's model is its own.
  const h=harness();h.data.voices=[{...h.data.voices[8],generation_engine_id:null,generation_engine_name:null,engine_name:'Kokoro 82M',
    engine_options:{voice:'af_heart'},audition:null}];
  await h.ctx.VoiceLabLibrary.refresh();
  const text=h.el('voiceGallery').textContent;
  assert.match(text,/candidate · preset voice/);assert.match(text,/Created with Kokoro 82M/);assert.match(text,/Kokoro preset voice: af_heart\./);
  assert.doesNotMatch(text,/Source model not recorded|Generate dialogue with|blend/);
});
test('search matches model and role, and a refresh keeps every voice',async()=>{
  const h=harness();await h.ctx.VoiceLabLibrary.refresh();h.el('voiceSearch').value='Fish';h.ctx.VoiceLabLibrary.render();
  assert.equal(h.el('voiceGallery').children.length,5);h.el('voiceSearch').value='clockwork';h.ctx.VoiceLabLibrary.render();assert.equal(h.el('voiceGallery').children.length,1);
  h.el('voiceSearch').value='';h.ctx.VoiceLabLibrary.render();assert.equal(h.el('voiceGallery').children.length,10);
  await h.ctx.VoiceLabLibrary.refresh();assert.equal(h.el('voiceGallery').children.length,10);
});
test('Pippa uses her saved blend and British language without inventing a reference or generating',async()=>{
  const h=harness();await h.ctx.VoiceLabLibrary.openVoice(h.voices[8],'studio');
  assert.equal(h.el('engine').value,'kokoro');assert.deepEqual(h.el('voice').options.filter(o=>o.selected).map(o=>o.value),['bf_alice','bf_emma']);
  assert.equal(h.el('kokoroLanguage').value,'British English');assert.equal(h.el('speed').value,1.05);assert.equal(h.ctx.location.hash,'studio');
  assert.ok(!h.calls.includes('references'));assert.ok(!h.calls.some(c=>typeof c==='string'&&c.includes('generate')));
  h.el('engine').dispatchEvent(new h.ctx.Event('change'));assert.equal(h.el('studioVoiceSelection').textContent,'');
});
test('each reference voice selects its saved reuse model and real reference; missing reference leaves engine unchanged',async()=>{
  const h=harness();for(const voice of h.voices.filter(v=>v.identity_kind==='reference')){
    h.el('qwenLanguage').value='Chinese';await h.ctx.VoiceLabLibrary.openVoice(voice,'studio');assert.equal(h.el('engine').value,voice.engine_id);
    if(voice.engine_id.startsWith('qwen'))assert.equal(h.el('qwenLanguage').value,'English');
    const selector=voice.engine_id==='drama-3'?'dramaReference':voice.engine_id.startsWith('qwen')?'qwenReference':voice.engine_id==='voxcpm2'?'voxReference':'chatterboxReference';
    assert.equal(h.el(selector).value,'/ref/'+voice.id);
  }
  assert.equal(h.el('clone').checked,true);h.ctx.referenceRows=[];h.el('engine').value='kokoro';
  await assert.rejects(h.ctx.VoiceLabLibrary.openVoice(h.voices[0],'studio'),/unavailable/);assert.equal(h.el('engine').value,'kokoro');
});
test('Perform lines selects actual character, identity and reference; edit opens correct existing voice',async()=>{
  const h=harness();await h.ctx.VoiceLabLibrary.openVoice(h.voices[2],'perform');
  assert.equal(h.el('performCharacter').value,'char2');assert.equal(h.el('performIdentity').value,'id2');assert.equal(h.el('performReference').value,'ref2');assert.equal(h.ctx.location.hash,'perform');
  assert.ok(h.calls.includes('takes'),'old visible take cards are replaced for this identity');
  await h.ctx.VoiceLabLibrary.openVoice(h.voices[8],'perform');assert.equal(h.el('performLanguage').value,'British English');
  await h.ctx.VoiceLabLibrary.openVoice(h.voices[7],'edit');assert.equal(h.el('castEditor').open,true);assert.equal(h.el('castEditor').scrolled,true);
  assert.ok(h.calls.some(c=>Array.isArray(c)&&c[0]==='cast'&&c[1]==='char7'&&c[2]==='id7'));
});

test('a pending card selection disables all navigation actions until it completes',async()=>{
  const h=harness();await h.ctx.VoiceLabLibrary.refresh();let release;
  h.ctx.loadReferences=()=>new Promise(resolve=>{release=resolve;});
  const buttons=h.el('voiceGallery').querySelectorAll('button');
  const first=buttons[0].dispatchEvent(new h.ctx.Event('click'));
  assert.ok(buttons.every(button=>button.disabled));
  await buttons[8*3].dispatchEvent(new h.ctx.Event('click'));
  release();await first;assert.equal(h.el('engine').value,'drama-3');
  assert.ok(h.el('voiceGallery').querySelectorAll('button').every(button=>!button.disabled));
});

test('a slower take response cannot replace a different voice or the latest request',async()=>{
  const html=pageSource();
  const code=html.slice(html.indexOf('var takeLoadRevision=0;'),html.indexOf('function performanceSettings('));
  let current={id:'mara'},line='line-01';const pending=[],rendered=[],list={};
  const ctx=vm.createContext({LabText: labText, performanceIdentity:()=>current,$:id=>id==='lineId'?{value:line}:list,URLSearchParams,
    fetchJson:()=>new Promise(resolve=>pending.push(resolve)),renderTakes:rows=>rendered.push(rows)});
  vm.runInContext(code,ctx);const first=ctx.loadCurrentTakes();current={id:'orin'};const second=ctx.loadCurrentTakes();
  pending[1]({takes:['Orin']});await second;pending[0]({takes:['Mara']});await first;
  assert.equal(rendered.length,1);assert.equal(rendered[0][0],'Orin');
  const third=ctx.loadCurrentTakes();line='new-line';pending[2]({takes:['old line']});await third;assert.equal(rendered.length,1);
});
test('the filters combine, list the models in use, and tell an unrated recording from one rated not cleared',async()=>{
  const h=harness();
  h.data.voices.forEach((voice,i)=>{voice.licence={rating:i===8?'yes':'unclear',reason:'why'};voice.licence_rating=i===0?'unclear':null;});
  h.data.voices[1].identity_status='approved';
  await h.ctx.VoiceLabLibrary.refresh();
  const shown=()=>h.ctx.VoiceLabLibrary.visibleVoices().map(voice=>voice.character_name.split(' ')[0]);
  assert.deepEqual(h.el('voiceModelFilter').options.map(item=>item.value),['','orig','drama-3','kokoro','qwen3-tts-1.7b-base','voxcpm2']);
  h.el('voiceStatusFilter').value='approved';assert.deepEqual(shown(),['Orin']);
  h.el('voiceStatusFilter').value='';h.el('voiceLicenceFilter').value='unclear';assert.deepEqual(shown(),['Mara']);
  h.el('voiceLicenceFilter').value='unrated';h.el('voiceModelFilter').value='drama-3';assert.deepEqual(shown(),['Orin','Veda','Tomas','Sable']);
  h.el('voiceSearch').value='courier';assert.deepEqual(shown(),['Veda']);
  h.data.voices.splice(0,5);await h.ctx.VoiceLabLibrary.refresh();
  assert.equal(h.el('voiceModelFilter').value,'','a model that no voice uses any more is not kept as the filter');
});
test('a voice says it waits for approval until it is approved',async()=>{
  const h=harness();h.data.voices[1].identity_status='approved';h.data.voices[2].identity_status='rejected';
  await h.ctx.VoiceLabLibrary.refresh();
  const text=i=>h.el('voiceGallery').children[i].textContent;
  assert.match(text(0),/Waiting for your approval/);assert.doesNotMatch(text(0),/Ready to use/);
  assert.match(text(1),/Ready to use/);assert.doesNotMatch(text(1),/Waiting/);assert.doesNotMatch(text(2),/Waiting|Ready to use/);
  assert.match(text(8),/Waiting for your approval/,'a preset voice too');
});
test('approving and rating ticked voices asks first, reaches only the ones shown, and names what failed',async()=>{
  const h=harness(),asked=[],sent=[];let answer=false;
  const read=h.ctx.fetchJson;
  h.ctx.confirm=text=>{asked.push(text);return answer;};
  h.ctx.fetchJson=async(url,body)=>{if(!body)return read(url);sent.push([url,JSON.parse(JSON.stringify(body))]);
    if(url.includes('id2'))throw new Error('Add the exact words.');return {};};
  await h.ctx.VoiceLabLibrary.refresh();
  assert.equal(h.el('voiceApproveTicked').disabled,true);
  h.el('voiceTickAll').checked=true;h.el('voiceTickAll').handlers.change();
  assert.match(h.el('voiceApproveTicked').textContent,/\(10\)/);
  h.el('voiceSearch').value='courier';h.ctx.VoiceLabLibrary.render();
  assert.match(h.el('voiceApproveTicked').textContent,/\(1\)/);
  await h.el('voiceApproveTicked').handlers.click();
  assert.equal(asked.length,1);assert.deepEqual(sent,[],'nothing is sent before a yes');
  answer=true;h.el('voiceSearch').value='c';h.ctx.VoiceLabLibrary.render();
  const names=h.ctx.VoiceLabLibrary.visibleVoices().map(voice=>voice.identity_id);
  await h.el('voiceApproveTicked').handlers.click();
  assert.deepEqual(sent.map(call=>call[0]),names.map(id=>`/api/identities/${id}/update`));
  assert.deepEqual(sent.find(call=>call[0].includes('id2'))[1],{status:'approved',reference_version_id:'ref2'});
  assert.deepEqual(sent.find(call=>call[0].includes('id8'))[1],{status:'approved'});
  assert.match(h.el('voiceLibraryStatus').textContent,/Not saved: Veda · Sky courier: Add the exact words\./);
  sent.length=0;h.el('voiceSearch').value='clockwork';h.ctx.VoiceLabLibrary.render();
  h.el('voiceTickAll').checked=true;h.el('voiceTickAll').handlers.change();
  assert.equal(h.el('voiceRateTicked').disabled,true,'no rating is chosen yet');
  h.el('voiceTickedRating').value='conditions';h.el('voiceTickedRating').handlers.change();
  await h.el('voiceRateTicked').handlers.click();
  assert.deepEqual(sent,[],'a preset voice takes its rating from its model');
  assert.match(h.el('voiceLibraryStatus').textContent,/rating from its model/);
});
