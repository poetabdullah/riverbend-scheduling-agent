import { Playback } from "/playback.js";
import { SETUP_FAILED, closeMessage, describeServerError, microphoneMessage } from "/failures.js";

// The browser side of a call (A-34): microphone out, speech in, a log, and push to talk.
const $ = (id) => document.getElementById(id);
const callButton = $("call");
const talkButton = $("talk");
const statusLine = $("status");
const log = $("log");
const turns = $("turns").querySelector("tbody");

let socket = null;
let context = null;
let stream = null;
let ttsRate = 24000;
let playback = null;    // plays the reply and reports how much of each sentence was heard
let reporter = null;    // sends playback progress while there is speech to report
let turnCount = 0;
let mode = "auto";
let hungUp = false;      // the patient pressed the button
let serverEnded = false; // the server said the call was over
let ready = false;       // the server greeted the page: there was a call to lose

function say(text) { statusLine.textContent = text; }
function add(kind, text) {
  const item = document.createElement("li");
  item.className = kind;
  item.textContent = text;
  log.appendChild(item);
  item.scrollIntoView({ block: "end" });
}
function send(message) {
  if (socket && socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message));
}

async function startCall() {
  callButton.disabled = true;
  hungUp = serverEnded = ready = false;
  say("Opening the microphone...");
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true,
               channelCount: 1 },
    });
  } catch (error) {
    stream = null;
    say(microphoneMessage(error));  // no socket was opened, so there is nothing half-open
    callButton.disabled = false;
    return;
  }
  try {
    context = new AudioContext();
    await context.audioWorklet.addModule("/capture-worklet.js");
    const source = context.createMediaStreamSource(stream);
    const capture = new AudioWorkletNode(context, "capture");
    source.connect(capture);
    const connection = new WebSocket(`ws://${location.host}/ws`);
    connection.binaryType = "arraybuffer";
    capture.port.onmessage = (event) => {
      if (connection.readyState === WebSocket.OPEN) connection.send(event.data);
    };
    connection.onmessage = onServerMessage;
    connection.onclose = connection.onerror = () => { if (connection === socket) endCall(); };
    socket = connection;
  } catch {
    release();
    say(SETUP_FAILED);
    callButton.disabled = false;
    return;
  }
  callButton.textContent = "Hang up";
  callButton.disabled = false;
  say("Connecting...");
}

// Stop what the call was using: the sound, the microphone, the audio context and the socket.
function release() {
  if (reporter) clearInterval(reporter);
  if (playback) playback.stop();
  reporter = playback = null;
  if (stream) stream.getTracks().forEach((track) => track.stop());
  if (context) context.close().catch(() => {});
  const connection = socket;
  socket = context = stream = null;
  if (connection) connection.close();
}

// The call is over, whether the patient hung up, the server ended it or the connection dropped.
function endCall() {
  release();
  callButton.textContent = "Start call";
  callButton.disabled = false;
  talkButton.disabled = true;
  talkButton.classList.remove("active");
  say(closeMessage({ hungUp, serverEnded, ready }));
}

function onServerMessage(event) {
  if (event.data instanceof ArrayBuffer) { if (playback) playback.add(event.data); return; }
  const message = JSON.parse(event.data);
  switch (message.type) {
    case "ready": ready = true; startPlayback(message.sample_rate); break;
    case "state": showState(message.state); break;
    case "transcript": add("you", message.text); break;
    case "reply": add("agent", message.text); break;
    case "segment": if (playback) playback.begin(message.id); break;
    case "reply_done": if (playback) playback.markDone(); break;
    case "duck": if (playback) { playback.duck(); reportProgress(); } break;
    case "unduck": if (playback) playback.unduck(); break;
    case "stop": stopPlayback(); break;
    case "metrics": showTurn(message); break;
    case "ignored": say("Listening..."); break;
    case "mode": mode = message.mode; talkButton.disabled = mode !== "ptt"; break;
    case "error": showError(message); break;
  }
}

// The reply text stays in the log when its audio fails; this notice follows it. The call goes on
// unless the server says it is over (A-51).
function showError(message) {
  const { text, callOver } = describeServerError(message);
  if (callOver) serverEnded = true;
  add("error", text);
}

function startPlayback(rate) {
  ttsRate = rate;
  playback = new Playback(context, ttsRate, () => send({ type: "playback_done" }));
  reporter = setInterval(() => playback.playing && reportProgress(), 200);
}

// Tell the server how much of each sentence has played, so it knows what the patient heard.
function reportProgress() {
  if (playback) send({ type: "progress", segments: playback.positions() });
}

function stopPlayback() {
  if (!playback) return;
  send({ type: "progress", segments: playback.stop() });
  say("Listening...");
}

function showState(state) {
  if (state === "listening") {
    say(mode === "ptt" ? "Hold the button to talk." : "Listening...");
    talkButton.disabled = mode !== "ptt";
  } else if (state === "thinking") say("Thinking...");
  else if (state === "speaking") { say("Speaking..."); if (playback) playback.replyDone = false; }
}

function showTurn(m) {
  turnCount += 1;
  const row = turns.insertRow();
  row.insertCell().textContent = turnCount;
  for (const value of [m.endpoint_ms, m.stt_ms, m.agent_ms, m.tts_first_ms, m.first_answer_audio_ms]) {
    row.insertCell().textContent = `${value} ms`;
  }
}

callButton.addEventListener("click", () => {
  if (socket) { hungUp = true; send({ type: "hangup" }); socket.close(); } else startCall();
});
document.querySelectorAll('input[name="mode"]').forEach((input) =>
  input.addEventListener("change", () => send({ type: "mode", mode: input.value })));

function key(state) { if (mode === "ptt") { send({ type: "ptt", state }); talkButton.classList.toggle("active", state === "down"); } }
talkButton.addEventListener("pointerdown", () => key("down"));
talkButton.addEventListener("pointerup", () => key("up"));
talkButton.addEventListener("pointerleave", () => talkButton.classList.contains("active") && key("up"));
let spaceHeld = false;
document.addEventListener("keydown", (event) => {
  if (event.code === "Space" && !spaceHeld && mode === "ptt" && socket) { spaceHeld = true; event.preventDefault(); key("down"); }
});
document.addEventListener("keyup", (event) => {
  if (event.code === "Space" && spaceHeld) { spaceHeld = false; event.preventDefault(); key("up"); }
});
// A key-up that never arrives (the window lost focus) must not leave the microphone open.
function releaseAll() {
  if (spaceHeld) spaceHeld = false;
  if (talkButton.classList.contains("active")) key("up");
}
window.addEventListener("blur", releaseAll);
document.addEventListener("visibilitychange", () => document.hidden && releaseAll());
