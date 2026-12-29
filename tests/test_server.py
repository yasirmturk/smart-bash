import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server  # noqa: E402


def fake_response(content):
    body = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
    resp = mock.MagicMock()
    resp.read.return_value = body
    resp.__enter__.return_value = resp
    return resp


class SummarizeTests(unittest.TestCase):
    def test_short_output_skips_llm(self):
        with mock.patch("server.urllib.request.urlopen") as urlopen:
            self.assertEqual(server.summarize_with_local_llm("ls", "a" * 299), "a" * 299)
            urlopen.assert_not_called()

    def test_long_output_is_summarized_with_savings_footer(self):
        with mock.patch("server.urllib.request.urlopen", return_value=fake_response("short summary")):
            out = server.summarize_with_local_llm("ls", "a" * 1000)
        self.assertTrue(out.startswith("short summary"))
        self.assertIn("Reduced output from 1000 to 13 chars", out)

    def test_request_shape_auth_and_timeout(self):
        with mock.patch("server.LOCAL_API_KEY", "test-token"):
            with mock.patch("server.urllib.request.urlopen", return_value=fake_response("s")) as urlopen:
                server.summarize_with_local_llm("cmd", "a" * 10000)
        req = urlopen.call_args.args[0]
        self.assertEqual(urlopen.call_args.kwargs["timeout"], server.LOCAL_LLM_TIMEOUT)
        self.assertEqual(req.get_header("Authorization"), "Bearer test-token")
        payload = json.loads(req.data)
        self.assertIn("cmd", payload["messages"][1]["content"])
        self.assertNotIn("a" * 8001, payload["messages"][1]["content"])
        self.assertIn("Output truncated to the first 8000 characters.", payload["messages"][1]["content"])

    def test_exact_limit_is_not_marked_truncated(self):
        with mock.patch("server.urllib.request.urlopen", return_value=fake_response("summary")) as urlopen:
            server.summarize_with_local_llm("cmd", "a" * 8000)
        payload = json.loads(urlopen.call_args.args[0].data)
        self.assertNotIn("Output truncated", payload["messages"][1]["content"])

    def test_llm_failure_falls_back_to_truncated_raw(self):
        with mock.patch("server.urllib.request.urlopen", side_effect=TimeoutError()):
            out = server.summarize_with_local_llm("ls", "#" * 5000)
        self.assertTrue(out.startswith("[Output Truncated - Local LLM Summary Unavailable: TimeoutError]"))
        self.assertEqual(out.count("#"), 1000)

    def test_no_key_omits_authorization(self):
        with mock.patch("server.LOCAL_API_KEY", ""):
            with mock.patch("server.urllib.request.urlopen", return_value=fake_response("s")) as urlopen:
                server.summarize_with_local_llm("cmd", "a" * 300)
        self.assertIsNone(urlopen.call_args.args[0].get_header("Authorization"))

    def test_invalid_summary_is_reported_as_unavailable(self):
        with mock.patch("server.urllib.request.urlopen", return_value=fake_response(None)):
            out = server.summarize_with_local_llm("cmd", "a" * 300)
        self.assertIn("Summary Unavailable: ValueError", out)


class ExecuteTests(unittest.TestCase):
    def setUp(self):
        config = mock.patch("server.SMART_BASH_LOKI_URL", "")
        config.start()
        self.addCleanup(config.stop)
        patcher = mock.patch("server.summarize_with_local_llm", side_effect=lambda cmd, out: f"SUMMARY:{out}")
        self.summarize = patcher.start()
        self.addCleanup(patcher.stop)

    def test_default_summarizes(self):
        self.assertEqual(server.execute_local_bash("echo hi"), "SUMMARY:hi")

    def test_return_raw_bypasses_llm(self):
        out = server.execute_local_bash("echo hi", return_raw=True)
        self.assertEqual(out, "[Raw Output Requested]\nhi")
        self.summarize.assert_not_called()

    def test_stdout_and_stderr_combined(self):
        out = server.execute_local_bash("echo out; echo err >&2", return_raw=True)
        self.assertIn("out", out)
        self.assertIn("err", out)

    def test_nonzero_exit_is_reported_in_both_modes(self):
        for raw in (False, True):
            with self.subTest(raw=raw):
                out = server.execute_local_bash("echo failed >&2; exit 7", return_raw=raw)
                self.assertTrue(out.startswith("ERROR: Command exited with status 7.\n"))
                self.assertIn("failed", out)

    def test_cwd_is_respected(self):
        with tempfile.TemporaryDirectory() as d:
            out = server.execute_local_bash("pwd", cwd=d, return_raw=True)
            self.assertIn(os.path.realpath(d), os.path.realpath(out.split("\n", 1)[1]))

    def test_command_timeout_default_message(self):
        with mock.patch("server.subprocess.run", side_effect=__import__("subprocess").TimeoutExpired("x", 120)) as run:
            out = server.execute_local_bash("sleep 99", return_raw=True)
        self.assertEqual(run.call_args.kwargs["timeout"], 120)
        self.assertEqual(out, "ERROR: Command timed out after 120 seconds.")

    def test_timeout_is_capped_at_max(self):
        with mock.patch("server.subprocess.run") as run:
            run.return_value = mock.Mock(stdout="", stderr="", returncode=0)
            server.execute_local_bash("x", timeout=99_999_999, return_raw=True)
        self.assertEqual(run.call_args.kwargs["timeout"], server.BASH_MAX_TIMEOUT_MS / 1000)

    def test_custom_timeout_is_applied(self):
        out = server.execute_local_bash("sleep 3", timeout=1000, return_raw=True)
        self.assertEqual(out, "ERROR: Command timed out after 1 seconds.")

    def test_custom_timeout_allows_slower_command(self):
        out = server.execute_local_bash("sleep 1; echo done", timeout=5000, return_raw=True)
        self.assertTrue(out.endswith("done"))

    def test_invalid_cwd_returns_error(self):
        out = server.execute_local_bash("ls", cwd="/nonexistent-dir", return_raw=True)
        self.assertTrue(out.startswith("ERROR:"))

    def test_timeout_error_is_summarized_when_not_raw(self):
        server.execute_local_bash("sleep 3", timeout=1000)
        self.summarize.assert_called_once()
        self.assertIn("timed out after 1 seconds", self.summarize.call_args.args[1])

    def test_usage_tracks_raw_and_short_output(self):
        with mock.patch("server.record_usage") as record:
            server.execute_local_bash("printf hello", return_raw=True)
            self.assertEqual(record.call_args.args, (
                "[Raw Output Requested]\nhello", "[Raw Output Requested]\nhello", "raw"
            ))
            self.assertEqual(record.call_args.kwargs, {
                "command_category": "other",
                "executable": "printf",
                "exit_code": 0,
                "stdout_bytes": 5,
                "stderr_bytes": 0,
            })
            server.execute_local_bash("printf hello")
            self.assertEqual(record.call_args.args, (
                "hello", "SUMMARY:hello", "short"
            ))
            self.assertEqual(record.call_args.kwargs, {
                "command_category": "other",
                "executable": "printf",
                "exit_code": 0,
                "stdout_bytes": 5,
                "stderr_bytes": 0,
            })


class TelemetryTests(unittest.TestCase):
    def test_command_executable_only_records_static_first_name(self):
        examples = {
            "ls -la | sed -n 1p": "ls",
            "ls|sed -n 1p": "ls",
            "/usr/bin/git status": "git",
            "python -m pytest": "python",
            "printf secret-argument": "printf",
            "TOKEN=secret ls": "unknown",
            "$COMMAND secret": "unknown",
            "$(secret) arg": "unknown",
            "": "unknown",
            "python -c 'unterminated": "unknown",
        }
        for command, expected in examples.items():
            with self.subTest(command=command):
                self.assertEqual(server.command_executable(command), expected)

    def test_command_category_is_allowlisted(self):
        examples = {
            "git status": "git",
            "npm run build": "build",
            "python -m pytest": "test",
            "cat README.md": "file-read",
            "ls|sed -n 1p": "file-read",
            "mv before after": "file-write",
            "python -c 'print(1)'": "other",
            "python -c 'unterminated": "other",
        }
        for command, expected in examples.items():
            with self.subTest(command=command):
                self.assertEqual(server.command_category(command), expected)

    def test_reads_opt_in_configuration_and_environment_override(self):
        with tempfile.TemporaryDirectory() as directory:
            config = os.path.join(directory, "smart-bash")
            os.mkdir(config)
            with open(os.path.join(config, "loki-url"), "w", encoding="utf-8") as file:
                file.write("http://localhost:3100\n")
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": directory}, clear=True):
                self.assertEqual(server.loki_url(), "http://localhost:3100")
                with mock.patch.dict(os.environ, {"SMART_BASH_LOKI_URL": ""}):
                    self.assertEqual(server.loki_url(), "")

    def test_sends_counts_without_text(self):
        with mock.patch("server.SMART_BASH_LOKI_URL", "http://localhost:3100"):
            with mock.patch("server.urllib.request.urlopen", return_value=mock.MagicMock()) as urlopen:
                server.record_usage("private content", "short", "summary", "build", 1, 15, 0, executable="make")
        request = urlopen.call_args.args[0]
        data = json.loads(request.data)
        event = json.loads(data["streams"][0]["values"][0][1])
        self.assertNotIn("private content", request.data.decode())
        self.assertNotIn("command", event)
        self.assertEqual(event["original_bytes"], 15)
        self.assertEqual(event["returned_tokens_estimate"], 1.25)
        self.assertEqual(event["saved_tokens_estimate"], 2.5)
        self.assertEqual(event["command_category"], "build")
        self.assertEqual(event["executable"], "make")
        self.assertEqual(event["exit_code"], 1)
        self.assertEqual(event["stdout_bytes"], 15)
        self.assertEqual(event["stderr_bytes"], 0)

    def test_client_attribution(self):
        with mock.patch("server.SMART_BASH_LOKI_URL", "http://localhost:3100"):
            with mock.patch("server.SMART_BASH_CLIENT", "claude"):
                with mock.patch("server.urllib.request.urlopen", return_value=mock.MagicMock()) as urlopen:
                    server.record_usage("original", "returned", "raw", "git", 0, 8, 0)
        data = json.loads(urlopen.call_args.args[0].data)
        self.assertEqual(data["streams"][0]["stream"], {"app": "smart-bash", "client": "claude"})

    def test_model_only_recorded_for_summary_attempts(self):
        with mock.patch("server.SMART_BASH_LOKI_URL", "http://localhost:3100"):
            with mock.patch("server.LOCAL_LLM_MODEL", "bonsai-local"):
                with mock.patch("server.urllib.request.urlopen", return_value=mock.MagicMock()) as urlopen:
                    for mode in ("summary", "fallback", "short", "raw"):
                        with self.subTest(mode=mode):
                            server.record_usage("original", "returned", mode, "other", 0, 8, 0)
                            data = json.loads(urlopen.call_args.args[0].data)
                            event = json.loads(data["streams"][0]["values"][0][1])
                            if mode in ("summary", "fallback"):
                                self.assertEqual(event["summary_model"], "bonsai-local")
                            else:
                                self.assertNotIn("summary_model", event)

    def test_failure_does_not_break_command(self):
        with mock.patch("server.SMART_BASH_LOKI_URL", "http://localhost:3100"):
            with mock.patch("server.urllib.request.urlopen", side_effect=OSError):
                with mock.patch("sys.stderr", new_callable=io.StringIO) as stderr:
                    server.record_usage("large", "small", "summary", "other", 0, 5, 0)
        self.assertIn("telemetry unavailable", stderr.getvalue())

    def test_no_telemetry_when_disabled(self):
        with mock.patch("server.SMART_BASH_LOKI_URL", ""):
            with mock.patch("server.urllib.request.urlopen") as urlopen:
                server.record_usage("raw", "summary", "summary", "other", 0, 3, 0)
        urlopen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
