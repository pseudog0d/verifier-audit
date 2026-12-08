from verifier_audit.loader import LoadError, discover, strip_comments


def test_python_comments_keep_strings():
    lines = ['x = "a # not a comment"  # comment', "# whole line"]
    assert strip_comments(lines, "python") == ['x = "a # not a comment"  ', ""]


def test_shell_comments():
    lines = [
        'echo "a # b" # comment',
        "echo $# ${#items[@]}",
        "x=1 #c",
    ]
    assert strip_comments(lines, "shell") == ['echo "a # b" ', "echo $# ${#items[@]}", "x=1 "]


def test_shell_heredoc_apostrophe_does_not_swallow_the_file():
    lines = [
        "cat <<EOF",
        "It's a note",
        "EOF",
        "date # comment",
    ]
    assert strip_comments(lines, "shell")[3] == "date "


def test_javascript_comments():
    lines = ['const u = "http://x"; // note', "/* block", "still */ let a = 1;"]
    assert strip_comments(lines, "javascript") == ['const u = "http://x"; ', "", " let a = 1;"]


def test_discover_rejects_non_task(tmp_path):
    try:
        discover(tmp_path)
    except LoadError as error:
        assert "no task.toml" in str(error)
    else:
        raise AssertionError("expected LoadError")
