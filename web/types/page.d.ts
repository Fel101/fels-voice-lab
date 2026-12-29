// What TypeScript's check of the page's scripts (jsconfig.json, `npm run check`) cannot see for itself. The page loads its
// scripts as classic scripts sharing one global scope, as the check does; these are the names they share through `window`.

interface Window {
  /** voice_lab_queue.js: the line for the model worker, and the Model worker panel. */
  VoiceLabQueue: any;
  /** voice_lab_zonos.js: the part of the page that belongs to one model, by its engine id. */
  EnginePages?: Record<string, any>;
  /** voice_workflows.js: the cloning page's reference list and helpers. */
  VoiceLabWorkflows: any;
  /** voice_library.js: the saved-voices library. */
  VoiceLabLibrary: any;
  /** voice_lab_home.js: the recordings of the ready-made voices (GET /api/voice-samples). */
  voiceSamples: any;
  /** The rows voice_workflows.js shows first, when the page sets them before it loads. */
  referenceRows?: any[];
  /** Safari's older name for AudioContext. */
  webkitAudioContext?: typeof AudioContext;
}

declare var VoiceLabWorkflows: any;
declare var VoiceLabLibrary: any;
