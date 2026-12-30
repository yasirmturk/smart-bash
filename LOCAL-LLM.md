# Model setup

A local model is optional. For long-output summaries, use a local model if needed, or a low-cost model from a provider with an OpenAI-compatible chat completions API. Short output and raw mode do not require a model; without one, long output falls back to a truncated excerpt.

## Local: llama.cpp and Qwen2.5 Coder

On macOS, install the latest stable llama.cpp available through Homebrew:

```sh
brew update
brew install llama.cpp
# If already installed:
brew upgrade llama.cpp
```

Run the server:

```sh
llama-server -hf Qwen/Qwen2.5-Coder-7B-Instruct-GGUF:Q4_K_M \
  --alias qwen-local --host 127.0.0.1 --port 9931 -c 8192
```

The first run downloads the model. Leave the server running and verify it:

```sh
curl -fsS http://127.0.0.1:9931/v1/models
```

Smart Bash defaults to `http://127.0.0.1:9931/v1/chat/completions` and model `qwen-local`, matching this example. For other platforms or newer releases, see the [llama.cpp installation instructions](https://github.com/ggml-org/llama.cpp#quick-start).

## Other providers

For an OpenAI-compatible provider, configure these environment variables for the Smart Bash MCP server in your client:

- `LOCAL_LLM_URL`: the provider's full chat completions URL, including `/v1/chat/completions` or its equivalent.
- `LOCAL_LLM_MODEL`: a model ID accepted by that endpoint.
- `LOCAL_API_KEY`: the API key, if required. Keep it in your environment or client configuration, never in the repository.

The endpoint must accept the request format Smart Bash uses and return `choices[0].message.content`. Provider compatibility, model quality, latency, and pricing vary. Reconnect the MCP server after changing settings.

**Privacy:** Smart Bash sends the command and up to 8,000 characters of its output to the configured endpoint. Do not send sensitive data to an external provider without approval.
