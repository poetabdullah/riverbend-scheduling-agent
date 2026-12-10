// What the page says when something goes wrong (A-51, R-230, R-231, R-233). Plain functions with
// no DOM, so a test can run them under Node. No message here contains an exception's own text.

const NO_TYPED_OPTION = "This page works by voice only.";

// The microphone could not be opened. `error` is what getUserMedia rejected with (or undefined
// when the browser has no microphone API at all, as on a page that is not on localhost or https).
export function microphoneMessage(error) {
  const name = error && error.name;
  if (name === "NotAllowedError" || name === "SecurityError" || name === "PermissionDeniedError") {
    return "The microphone is blocked. Allow it for this page (the icon beside the address, or " +
      "the browser's site settings), then press Start call again. " + NO_TYPED_OPTION;
  }
  if (name === "NotFoundError" || name === "OverconstrainedError" || name === "DevicesNotFoundError") {
    return "No microphone was found. Connect one, then press Start call again. " + NO_TYPED_OPTION;
  }
  if (name === "NotReadableError" || name === "AbortError") {
    return "The microphone could not be used; another program may be using it. Close that " +
      "program, then press Start call again.";
  }
  return "The microphone could not be opened. Check it and your browser's settings, then press " +
    "Start call again. " + NO_TYPED_OPTION;
}

export const SETUP_FAILED =
  "The call could not be set up in this browser. Press Start call to try again.";

// The error codes after which the server closes the call on purpose.
const CALL_OVER_CODES = new Set(["ended", "call_setup_failed", "busy"]);

// Any other error (a reply that could not be spoken, a word not caught) leaves the call open.
export function describeServerError(message) {
  const text = typeof message.message === "string" && message.message
    ? message.message
    : "Something went wrong.";
  return { text, callOver: CALL_OVER_CODES.has(message.code) };
}

// Why the socket closed, for the status line. `hungUp`: the patient pressed the button.
// `serverEnded`: the server said the call was over (its message is already in the log).
// `ready`: the server had greeted the page, so there was a call to lose.
export function closeMessage({ hungUp, serverEnded, ready }) {
  if (hungUp || serverEnded) return "Call ended. Press Start call to call again.";
  if (!ready) {
    return "The assistant could not be reached. Check that the voice server is running, then " +
      "press Start call to try again.";
  }
  return "The connection to the assistant was lost, so the call has ended. Press Start call to " +
    "begin again.";
}
