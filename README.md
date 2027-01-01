# Smart Bash MCP

<p align="center">
  <img src="assets/smart-bash-logo.svg" alt="Smart Bash — cut tokens, lower costs" width="640">
</p>

[![Tests](https://github.com/yasirmturk/smart-bash/actions/workflows/tests.yml/badge.svg)](https://github.com/yasirmturk/smart-bash/actions/workflows/tests.yml)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20me%20a-coffee-FFDD00?logo=buymeacoffee&logoColor=000000)](https://www.buymeacoffee.com/yturk)

Smart Bash is a small MCP server that runs shell commands and summarizes long output, so less text is sent back to your AI assistant. It works with Claude Code, GitHub Copilot CLI and desktop app, and other stdio-compatible MCP clients.

## Prerequisites

- Python 3.10 or later and pip
- Claude Code, GitHub Copilot CLI or desktop app, or another MCP client
- Optionally, a local or OpenAI-compatible model endpoint for summaries

Short output and `return_raw=True` work without a language model.

## Install

From the project directory:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

For optional local llama.cpp setup or a hosted model, see [LOCAL-LLM.md](LOCAL-LLM.md).

## Connect your MCP client

**You don't start the server yourself.** It talks over stdio: your MCP client launches `server.py` when a session starts and stops it afterwards. Running it by hand only waits for input. (A local model server, if you use one, is separate and must be started by you.)

All clients take the same entry. Only the config file differs:

| Client | Config file | `SMART_BASH_CLIENT` |
|---|---|---|
| Claude Code | `~/.claude.json` | `claude` |
| GitHub Copilot CLI and desktop app | `~/.copilot/mcp-config.json` | `copilot` |
| OMP | `~/.omp/agent/mcp.json` | `omp` |

Merge this into the file's `mcpServers` object, keeping other entries. Use absolute paths, and set `SMART_BASH_CLIENT` from the table (it labels [monitoring](MONITORING.md) data):

```json
{
  "mcpServers": {
    "smart-bash": {
      "type": "stdio",
      "command": "/absolute/path/to/smart-bash/.venv/bin/python",
      "args": ["/absolute/path/to/smart-bash/server.py"],
      "env": {
        "LOCAL_LLM_URL": "http://127.0.0.1:9931/v1/chat/completions",
        "LOCAL_LLM_MODEL": "qwen-local",
        "SMART_BASH_CLIENT": "claude"
      }
    }
  }
}
```

Claude Code and Copilot can also add it from the command line. Run from the project directory:

```sh
# Claude Code
claude mcp add smart-bash --scope user \
  -e LOCAL_LLM_URL=http://127.0.0.1:9931/v1/chat/completions \
  -e LOCAL_LLM_MODEL=qwen-local \
  -e SMART_BASH_CLIENT=claude \
  -- "$(pwd)/.venv/bin/python" "$(pwd)/server.py"

# GitHub Copilot CLI
copilot mcp add smart-bash \
  --env LOCAL_LLM_URL=http://127.0.0.1:9931/v1/chat/completions \
  --env LOCAL_LLM_MODEL=qwen-local \
  --env SMART_BASH_CLIENT=copilot \
  -- "$(pwd)/.venv/bin/python" "$(pwd)/server.py"
```

Then restart the client or reconnect the server, and check that `execute_local_bash` is listed (`/mcp` in the CLI clients). The model settings are the local defaults; see [LOCAL-LLM.md](LOCAL-LLM.md) for other providers, or omit them if you only need short output or raw mode.

## Use it

Ask your assistant to run a shell command with `execute_local_bash`. By default, output shorter than 300 characters is returned as-is; longer output is summarized. If the model is unavailable, Smart Bash returns a labeled fallback with up to 1,000 characters of the original output.

Leave `return_raw` unset for routine commands, including builds, tests, diagnostics, JSON, and tables. Short output is already returned directly. Filter or aggregate large results inside the command when you only need a few fields.

Use `return_raw=True` only for a narrowly scoped read whose text must be parsed exactly or used verbatim, or when original output is explicitly requested. Do not bundle that read with verbose builds or diagnostics. Raw mode skips the model, but still combines stdout and stderr, trims surrounding whitespace, and adds a marker, so it is not byte-for-byte output.

The tool also accepts `cwd` to choose a working directory and `timeout` in milliseconds (default 120,000; maximum 600,000).

## Safety and privacy

Smart Bash runs commands with your user permissions; it is **not a sandbox**. Review commands and use your MCP client's approval controls. For long-output summaries, the command and up to 8,000 characters of output are sent to the configured model endpoint. Use a local model if you don't want that data sent to a remote service.

## Monitoring

Run `docker compose up -d` or `podman compose up -d` from this directory to start Grafana and Loki together. Smart Bash stays on the host. The optional dashboard shows rough token savings estimates, not actual model token counts or agent context usage. See **[MONITORING.md](MONITORING.md)** to enable telemetry.

## Contributing

More stats and improvements are planned. Share your findings or suggestions in [GitHub issues](https://github.com/yasirmturk/smart-bash/issues) or pull requests.

## License

[MIT](LICENSE)
