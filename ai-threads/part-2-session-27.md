# Part 2, session 27: Read current Claude API docs for upgrades

- Log: a subagent of the main session (web-fetch), converted from its own log
- First entry 2026-12-10 14:12 UTC; last entry 2026-12-10 14:14 UTC


## User — 2026-12-10 14:12 UTC

> Read the CURRENT official Claude API documentation (platform.claude.com / docs.claude.com; start from https://platform.claude.com/docs and its llms.txt or sitemap if available) and report only facts the pages state, with the exact URL read for each, quoting key sentences and numbers verbatim. Say plainly when a page did not load or does not say something. Topics:
> 1. Streaming Messages: how to stream a reply, event types, and "fine-grained tool streaming" (what it is, how it is enabled, caveats).
> 2. Structured outputs and strict tool use: how to force a response to match a JSON schema / enum (parameter names, which models support it, any limits), suitable for a classifier that must return exactly one of four labels with temperature 0.
> 3. System messages in the middle of a conversation / changing the system prompt or tools between turns: what is allowed, and EXACTLY which changes invalidate the prompt cache (tools, system, messages ordering), minimum cacheable length, cache TTL options and prices of cache writes and reads.
> 4. Prompt caching: how to place cache_control breakpoints for a conversation with a stable system prompt + tools prefix and a changing tail.
> 5. OpenTelemetry: anything the Anthropic Python SDK or the API docs say about tracing/OTel instrumentation (official instrumentation packages, span/attribute naming, a way to avoid recording prompt content).
> 6. Models and pricing: the current published per-million-token prices (input, output, cache write 5m, cache write 1h if any, cache read) and the model ids for Sonnet 5.5 (claude-sonnet-5-5) and Haiku 5.5 (claude-haiku-5-5), and any stated latency/'fast mode' options and rate limits relevant to a voice agent.
> Report in under 600 words as a numbered list matching the topics, each with the URL actually read. No recommendations.


## Assistant — 2026-12-10 14:13 UTC

- `WebFetch` `https://platform.claude.com/docs/llms.txt`
↳ Fetched https://platform.claude.com/docs/llms.txt (HTTP 200 OK, text/plain, 126908 characters, truncated to the first 39949, then a model-extracted summary of the rest).
  <fetched-web-content>
  # Anthropic Developer Documentation
  … (409 more lines)
- `WebFetch` `https://platform.claude.com/docs/en/build-with-claude/streaming`
↳ Fetched https://platform.claude.com/docs/en/build-with-claude/streaming (HTTP 200 OK, text/markdown, 53339 characters, truncated to the first 39924, then a model-extracted summary of the rest).
  <fetched-web-content>
  ---
  … (1273 more lines)
- `WebFetch` `https://platform.claude.com/docs/en/build-with-claude/structured-outputs`
↳ Fetched https://platform.claude.com/docs/en/build-with-claude/structured-outputs (HTTP 200 OK, text/markdown, 114308 characters, truncated to the first 39915, then a model-extracted summary of the re…
  <fetched-web-content>
  ---
  … (1123 more lines)
- `WebFetch` `https://platform.claude.com/docs/en/build-with-claude/prompt-caching`
↳ Fetched https://platform.claude.com/docs/en/build-with-claude/prompt-caching (HTTP 200 OK, text/markdown, 156800 characters, truncated to the first 39919, then a model-extracted summary of the rest; …
  <fetched-web-content>
  ---
  … (734 more lines)
- `WebFetch` `https://platform.claude.com/docs/en/about-claude/pricing`
↳ Fetched https://platform.claude.com/docs/en/about-claude/pricing (HTTP 200 OK, text/markdown, 41726 characters).
  <fetched-web-content>
  ---
  … (583 more lines)
- `WebFetch` `https://platform.claude.com/docs/en/api/rate-limits`
↳ Fetched https://platform.claude.com/docs/en/api/rate-limits (HTTP 200 OK, text/markdown, 27866 characters).
  <fetched-web-content>
  ---
  … (331 more lines)
- `WebFetch` `https://platform.claude.com/docs/en/build-with-claude/observability`
↳ The server returned HTTP 404 Not Found.
  
  The response body was not retrieved. If this URL requires authentication, use an authenticated tool (e.g. `gh` for GitHub, or an MCP-provided fetch tool) instead of WebFetch.
- `WebFetch` `https://platform.claude.com/docs/en/agents-and-tools/tool-use/fine-grained-tool-streaming`
↳ Fetched https://platform.claude.com/docs/en/agents-and-tools/tool-use/fine-grained-tool-streaming (HTTP 200 OK, text/markdown, 37374 characters).
  <fetched-web-content>
  ---
  … (993 more lines)
- `WebFetch` `https://platform.claude.com/docs/en/build-with-claude/mid-conversation-system-messages`
↳ Fetched https://platform.claude.com/docs/en/build-with-claude/mid-conversation-system-messages (HTTP 200 OK, text/markdown, 114934 characters, truncated to the first 39901, then a model-extracted sum…
  <fetched-web-content>
  ---
  … (1108 more lines)
- `WebFetch` `https://platform.claude.com/docs/en/manage-claude/opentelemetry`
↳ Fetched https://platform.claude.com/docs/en/manage-claude/opentelemetry (HTTP 200 OK, text/markdown, 28327 characters).
  <fetched-web-content>
  ---
  … (292 more lines)
- `WebFetch` `https://platform.claude.com/docs/en/manage-claude/opentelemetry/sdk`
↳ Fetched https://platform.claude.com/docs/en/manage-claude/opentelemetry/sdk (HTTP 200 OK, text/markdown, 34122 characters).
  <fetched-web-content>
  ---
  … (851 more lines)
- `WebFetch` `https://platform.claude.com/docs/en/build-with-claude/fast-mode`
↳ Fetched https://platform.claude.com/docs/en/build-with-claude/fast-mode (HTTP 200 OK, text/markdown, 29923 characters).
  <fetched-web-content>
  ---
  … (788 more lines)
- `WebFetch` `https://platform.claude.com/docs/en/models/overview`
↳ Fetched https://platform.claude.com/docs/en/models/overview (HTTP 200 OK, text/markdown, 20297 characters).
  <fetched-web-content>
  ---
  … (158 more lines)
- `WebFetch` `https://platform.claude.com/docs/en/agents-and-tools/tool-use/strict-tool-use`
↳ Fetched https://platform.claude.com/docs/en/agents-and-tools/tool-use/strict-tool-use (HTTP 200 OK, text/markdown, 42672 characters).
  <fetched-web-content>
  ---
  … (1202 more lines)
1. **Streaming Messages** (https://platform.claude.com/docs/en/build-with-claude/streaming)
- Enable with `"stream": true`, which returns server-sent events. Python: `client.messages.stream(...)` with `stream.text_stream`.
- Event order: `message_start`, then per content block `content_block_start`, `content_block_delta` (`text_delta`, `input_json_delta`, `thinking_delta`, `signature_delta`), `content_block_stop`, then `message_delta`, then `message_stop`. `ping` can appear anywhere.
- Quote: "The token counts shown in the `usage` field of the `message_delta` event are *cumulative*."
- Errors can arrive in-stream, e.g. `overloaded_error`. SDKs end the stream and raise instead.

2. **Fine-grained tool streaming** (https://platform.claude.com/docs/en/agents-and-tools/tool-use/fine-grained-tool-streaming)
- Enable per tool: set `"eager_input_streaming": true` on the tool definition, and enable streaming on the request.
- Older header `fine-grained-tool-streaming-2025-05-14` turns it on for tools that leave the field unset. An explicit `false` overrides it. The header cannot be combined with computer-use or browser-use toolsets.
- Caveats: "you might receive partial or invalid JSON". A `max_tokens` stop can cut a parameter off. The page gives a pattern for reporting invalid JSON as an `is_error` tool result.

3. **Structured outputs and strict tool use**
- Structured outputs (https://platform.claude.com/docs/en/build-with-claude/structured-outputs): send `output_config.format` with `"type": "json_schema"` and a `schema`. Output is in the text content block. Supported models include `claude-sonnet-5-5` and `claude-haiku-5-5`. "Structured outputs are available on every model."
- Enum: supported for strings, numbers, booleans, nulls. "Structured outputs don't guarantee the capitalization of string `enum` and `const` values."
- Limits: 20 strict tools per request; 24 optional parameters; 16 union-type parameters. `additionalProperties` must be `false`. Recursive schemas, `oneOf`, `not` are unsupported.
- The page does not mention `temperature`.
- Strict tool use (https://platform.claude.com/docs/en/agents-and-tools/tool-use/strict-tool-use): set `"strict": true` on the tool. Available on all models.

4. **Mid-conversation system messages and tool changes** (https://platform.claude.com/docs/en/build-with-claude/mid-conversation-system-messages)
- Append `{"role": "system", ...}` to `messages`. Not available on Sonnet 5; available on Opus 5.5, Haiku 5.5 and Sonnet 5.5 (the page lists these).
- Placement: a content-carrying system message "must immediately follow a `user` turn". It cannot be the first entry.
- Editing the top-level `system` field: "Any change to it, even appending a sentence, produces a different hash".
- Tool changes: `tools` can't change without invalidating. Beta `tool_addition`/`tool_removal` blocks (header `inline-tools-2026-09-15`) let you change availability without editing `tools`.

5. **Prompt caching** (https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
- Prefix order: "`tools`, `system`, and `messages` (in that order)".
- Invalidation table, quoted: tool definitions invalidate tools, system and messages. Web search toggle, citations toggle and speed setting invalidate system and messages. Tool choice and images invalidate messages only. Thinking parameters and effort invalidate messages.
- Minimum cacheable length: 512 tokens for Opus 5.5, Sonnet 5.5, Haiku 5.5 (on the Claude API and listed platforms).
- Breakpoints: up to 4 explicit `cache_control` blocks. Automatic caching is one top-level `cache_control`. Lookback window is 20 blocks.
- TTL: default 5 minutes. 1 hour via `"cache_control": {"type": "ephemeral", "ttl": "1h"}`.
- The page's final ~17k characters were not read.

6. **OpenTelemetry** (https://platform.claude.com/docs/en/manage-claude/opentelemetry and https://platform.claude.com/docs/en/manage-claude/opentelemetry/sdk)
- Beta. The URL I guessed, `/build-with-claude/observability`, returned HTTP 404 and I did not retry it.
- No separate instrumentation package is named. The SDK emits spans itself. Setup: `pip install --upgrade anthropic` plus `opentelemetry-sdk`. Register a `TracerProvider`.
- Span name: `anthropic.messages.create` (SDK CLIENT span, API SERVER span).
- Avoiding content: `metadata_only` is the default. Full content uses `traces.content_mode` = `content`, or env `ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE=content`. Turn off with `open_telemetry=False` or `ANTHROPIC_OPEN_TELEMETRY=false`.
- Attributes named: `gen_ai.system_instructions`, `gen_ai.input.messages`, `gen_ai.output.messages`, `gen_ai.conversation.id`.

7. **Models and pricing** (https://platform.claude.com/docs/en/models/overview; https://platform.claude.com/docs/en/about-claude/pricing)
- IDs: `claude-sonnet-5-5` and `claude-haiku-5-5` are confirmed.
- Context 1M, max output 128K. Latency labels: Sonnet 5.5 "Fast"; Haiku 5.5 "Fastest".
- Per million tokens (input / output / 5m write / 1h write / cache read):
  - Sonnet 5.5: $2 / $10 / $2.50 / $4 / $0.10
  - Haiku 5.5 (≤100k prompt): $0.10 / $0.50 / $0.125 / $0.20 / $0.01
  - Haiku 5.5 (>100k prompt): $0.50 / $2.50 / $0.625 / $1 / $0.05
- Fast mode (https://platform.claude.com/docs/en/build-with-claude/fast-mode): `speed: "fast"`, "up to 2.5x higher output tokens per second". Supported only on Fable 5.2, Mythos 5.2, Opus 5.5, Opus 5. Not on Sonnet 5.5 or Haiku 5.5.

8. **Rate limits** (https://platform.claude.com/docs/en/api/rate-limits)
- Scale tier: Sonnet 5.5 and Haiku 5.5 each 13,000 RPM, 10,000,000 ITPM, 2,000,000 OTPM.
- Start tier: Sonnet 5.5 4,000 RPM, 2,000,000 ITPM, 400,000 OTPM. Haiku 5.5 4,000 RPM, same token limits.
- "The API's default ITPM rate limits count only uncached input tokens."
- Ramp limits can return 429 after sharp increases, even under the ITPM and OTPM limits. `error.details.error_code` is `ramp_limit_exceeded`.

Pages read: /docs/llms.txt, streaming, structured-outputs, strict-tool-use, fine-grained-tool-streaming, prompt-caching, mid-conversation-system-messages, pricing, rate-limits, fast-mode, models/overview, manage-claude/opentelemetry, manage-claude/opentelemetry/sdk.

- `SubagentHandback` `1. Streaming Messages (https://platform.claude.com/docs/en/build-with-claude/streaming) - Enable with "stream": true, which returns server-sent events. Python:…`
↳ {"success":true,"message":"Report delivered to your caller."}
