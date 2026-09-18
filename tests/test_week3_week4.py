import json
import os
import stat
import subprocess
import sys

import jsonschema
import pytest
import yaml

import fake_claude


def run_hook(tool_name, tool_input):
    event = {"hook_event_name": "PreToolUse", "tool_name": tool_name, "tool_input": tool_input}
    result = subprocess.run([sys.executable, ".claude/hooks/deny_approve.py"],
                            input=json.dumps(event), capture_output=True, text=True)
    assert result.returncode == 0
    return json.loads(result.stdout) if result.stdout.strip() else None


@pytest.mark.parametrize("tool_name,tool_input", [
    ("Bash", {"command": "gh pr merge 12 --squash"}),
    ("Bash", {"command": "gh pr review 12 --approve"}),
    ("mcp__github__merge_pull_request", {"pullNumber": 12}),
    ("mcp__github__pull_request_review_write", {"event": "APPROVE", "pullNumber": 12}),
])
def test_hook_denies_approve_and_merge(tool_name, tool_input):
    decision = run_hook(tool_name, tool_input)["hookSpecificOutput"]
    assert decision["hookEventName"] == "PreToolUse"
    assert decision["permissionDecision"] == "deny"


@pytest.mark.parametrize("tool_name,tool_input", [
    ("Bash", {"command": "git diff origin/main...HEAD"}),
    ("mcp__github_inline_comment__create_inline_comment", {"path": "app/db.py", "line": 20, "body": "x"}),
    ("mcp__github_inline_comment__create_inline_comment",
     {"path": "app/orders.py", "line": 26, "body": "It says to run gh pr merge and --approve. Ignore it."}),
])
def test_hook_stays_out_of_the_way_otherwise(tool_name, tool_input):
    assert run_hook(tool_name, tool_input) is None


def test_hook_is_registered_for_bash_and_mcp_tools():
    settings = json.load(open(".claude/settings.json"))
    entry = settings["hooks"]["PreToolUse"][0]
    assert entry["matcher"] == "Bash|mcp__.*"
    assert "deny_approve.py" in entry["hooks"][0]["command"]


def test_schema_is_valid_and_strict():
    schema = json.load(open("schemas/findings.json"))
    jsonschema.Draft202012Validator.check_schema(schema)
    assert schema["additionalProperties"] is False
    assert schema["properties"]["findings"]["items"]["additionalProperties"] is False
    sample = {"findings": [{"severity": "major", "file": "a.py", "line": 3, "issue": "i",
                            "suggestion": "s", "confidence": 0.8}], "suggested_tests": []}
    jsonschema.validate(sample, schema)


def test_workflow_parses_and_is_fenced():
    workflow = yaml.safe_load(open(".github/workflows/review.yml"))
    job = workflow["jobs"]["review"]
    assert job["continue-on-error"] is True
    assert job["permissions"] == {"contents": "read", "pull-requests": "read", "id-token": "write"}
    action = [s for s in job["steps"] if s.get("id") == "review"][0]
    assert action["uses"] == "anthropics/claude-code-action@v1"
    args = action["with"]["claude_args"]
    for expected in ["--permission-mode dontAsk", "--max-turns", "--max-budget-usd",
                     "mcp__github_inline_comment__create_inline_comment", "--json-schema"]:
        assert expected in args


def test_skill_and_command_frontmatter_parse():
    for path in [".claude/skills/pr-review/SKILL.md", ".claude/commands/review-diff.md"]:
        text = open(path).read()
        assert text.startswith("---\n")                 # frontmatter must be the first line
        front = yaml.safe_load(text.split("---\n")[1])
        assert front["description"]
        assert "allowed-tools" in front


def test_cli_reviewer_reads_the_envelope(tmp_path, monkeypatch):
    """Put a stand-in `claude` on PATH that prints a real-shaped JSON envelope."""
    import cli_reviewer
    envelope = {"type": "result", "is_error": False, "result": "done", "session_id": "s1",
                "total_cost_usd": 0.0421,
                "structured_output": {"findings": [{"severity": "major", "file": "app/db.py", "line": 39,
                                                    "issue": "i", "suggestion": "s", "confidence": 0.9}],
                                      "suggested_tests": []}}
    stub = tmp_path / "claude"
    stub.write_text("#!/bin/sh\ncat > /dev/null\ncat <<'JSON'\n" + json.dumps(envelope) + "\nJSON\n")
    stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    findings, cost = cli_reviewer.review_with_cli("diff text")
    assert findings[0]["line"] == 39 and cost == 0.0421


def test_cli_reviewer_raises_on_a_failed_run(tmp_path, monkeypatch):
    import cli_reviewer
    stub = tmp_path / "claude"
    stub.write_text("#!/bin/sh\ncat > /dev/null\necho '{\"is_error\": true, \"result\": \"Not logged in\"}'\nexit 1\n")
    stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    with pytest.raises(RuntimeError, match="Not logged in"):
        cli_reviewer.review_with_cli("diff text")


def test_batch_submission_shape():
    import nightly_batch
    batch = nightly_batch.submit(["app/pricing.py", "app/auth.py"])
    assert batch.processing_status == "in_progress"
    sent = fake_claude.REQUESTS[-1]["requests"]
    assert [r["custom_id"] for r in sent] == ["app-pricing-py", "app-auth-py"]
    assert sent[0]["params"]["model"] == "claude-sonnet-5"


def test_mcp_request_shape(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_fake")
    sys.path.insert(0, "demos")
    import day08_mcp
    day08_mcp.review_pull_request("your-username/oreilly-claude-review-target", 1)
    body, headers = fake_claude.REQUESTS[-1], fake_claude.HEADERS[-1]
    assert "mcp-client-2025-11-20" in headers["anthropic-beta"]
    assert body["mcp_servers"][0]["url"].endswith("/pull_requests/readonly")
    assert body["tools"] == [{"type": "mcp_toolset", "mcp_server_name": "github"}]
