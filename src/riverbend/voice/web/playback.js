// Plays the assistant's speech and reports how much of each segment the patient has heard
// (A-43, R-200). Segments are sentences; the server names each with a "segment" message and then
// sends its audio. The controller can lower the volume ("duck") when the patient starts to speak,
// restore it if that was only a backchannel, and stop everything for a real interruption.
const DUCKED_GAIN = 0.15;
const START_DELAY = 0.02; // seconds: a little lead so the first piece is not clipped

// A timing the server did not measure (an interrupted turn has no first answer audio) is a dash,
// never the word "undefined".
export function formatMs(value) {
  return Number.isFinite(value) ? `${value} ms` : "\u2014";
}

export class Playback {
  constructor(context, sampleRate, onDrained) {
    this.context = context;
    this.sampleRate = sampleRate;
    this.onDrained = onDrained;
    this.gain = context.createGain();
    this.gain.connect(context.destination);
    this.reset();
  }

  reset() {
    this.sources = [];
    this.segments = [];     // { id, start, end } in audio-context seconds, oldest first
    this.current = null;    // the segment the next audio belongs to
    this.head = 0;          // when the next piece should start
    this.replyDone = false; // the server has sent the whole reply
    this.active = false;    // a segment has begun since the last stop
    this.gain.gain.value = 1;
  }

  begin(id) {
    this.active = true;
    this.current = { id, start: null, end: null };
    this.segments.push(this.current);
  }

  add(buffer) {
    if (!this.current) return;
    const samples = new Int16Array(buffer);
    const audio = this.context.createBuffer(1, samples.length, this.sampleRate);
    const channel = audio.getChannelData(0);
    for (let i = 0; i < samples.length; i++) channel[i] = samples[i] / 32768;
    const piece = this.context.createBufferSource();
    piece.buffer = audio;
    piece.connect(this.gain);
    this.head = Math.max(this.head, this.context.currentTime + START_DELAY);
    piece.start(this.head);
    if (this.current.start === null) this.current.start = this.head;
    this.head += audio.duration;
    this.current.end = this.head;
    piece.onended = () => this.check();
    this.sources.push(piece);
  }

  markDone() {
    if (!this.active) return; // the end of a reply that was stopped
    this.replyDone = true;
    this.check();
  }

  duck() { this.gain.gain.value = DUCKED_GAIN; }
  unduck() { this.gain.gain.value = 1; }

  // How many milliseconds of each segment have played by now.
  positions() {
    const now = this.context.currentTime;
    return this.segments
      .filter((s) => s.start !== null)
      .map((s) => ({
        id: s.id,
        played_ms: Math.round(Math.max(0, Math.min(now, s.end) - s.start) * 1000),
      }));
  }

  // A real interruption: silence now, and forget what was queued. Returns what had played.
  stop() {
    const played = this.positions();
    for (const piece of this.sources) {
      piece.onended = null;
      try { piece.stop(); } catch { /* already finished */ }
    }
    this.reset();
    return played;
  }

  get playing() {
    return this.sources.length > 0 && this.context.currentTime < this.head;
  }

  check() {
    if (this.replyDone && this.context.currentTime >= this.head - 0.01) {
      this.replyDone = false;
      this.sources = [];
      this.onDrained();
    }
  }
}
