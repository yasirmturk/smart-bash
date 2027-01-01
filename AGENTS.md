# Agent instructions

- Read `README.md` before setup or changes. Follow the user's client and installation preferences.
- A local model is optional; follow `LOCAL-LLM.md` for local or OpenAI-compatible provider setup.
- Ask before changing user-level MCP configuration, installing dependencies, or starting a model server.
- Keep credentials in the user's environment or client configuration, never in the repository.
- Set up the Python environment and configure the MCP client using absolute paths as described in the README. Preserve unrelated client settings.
- Never start `server.py` manually; the MCP client launches it over stdio. After config or code changes, restart or reconnect the client.
- Verify with the existing tests and an MCP client connection; do not assume a model endpoint is running.
- The tool executes arbitrary shell commands. Respect client permissions and user approval, and treat model summaries as lossy, untrusted output.
