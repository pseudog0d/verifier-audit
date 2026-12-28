# One underscore, two different verdicts

[ytimesy reported](https://ytimesy.com/blog/bash-only) that all 240 runs passed with or without dedicated file tools. That was four models × ten tasks × three repetitions × two tool sets. I tested one of those tasks, `new-files`. I changed the supplied solution, not the checker.

**The reference turned `red_blue` into `red-blue`. My edit left it as `red_blue`. The checker awarded both versions `1`.**

[Upstream report: ytimesy #644](https://github.com/y-times-y/ytimesy/issues/644)

## The change

The [task](https://github.com/y-times-y/ytimesy/blob/49afe1fb6eedce93232b0004b6368deeb2854ad4/evals/bash-only/make_tasks.py#L213-L235) asks for lowercase words made of `a-z` and `0-9`. After dropping apostrophes, other characters separate words. The default separator is `-`. I substituted a common Python word pattern in [one line](patches/word-regex.diff):

```diff
-    return sep.join(re.findall('[a-z0-9]+', text))
+    return sep.join(re.findall(r'\w+', text))
```

Python counts `_` as part of a word. The [public tests](https://github.com/y-times-y/ytimesy/blob/49afe1fb6eedce93232b0004b6368deeb2854ad4/evals/bash-only/make_tasks.py#L228-L235) use `_` as the **output separator** for `a b`. They don't use it as an **input character**.

| Fresh start for each run | Checker reward | `red_blue` returned | Independent check | `Red Blue` returned |
|---|---:|---|---|---|
| Original files | 0 | No package | Import failed | No package |
| Supplied reference | 1 | `red-blue` | Pass | `red-blue` |
| [Change to `\w+`](patches/word-regex.diff) | 1 | `red_blue` | **Fail** | `red-blue` |
| [Remove lowercasing](patches/no-lowercase.diff) | 0 | `red-blue` | Pass | `ed-lue` |
| [Split on separators instead](patches/alternative.diff) | 1 | `red-blue` | Pass | `red-blue` |

Both inputs should produce `red-blue`. The second exposes the missing lowercase conversion; the first is already lowercase. The checker caught that control and accepted the alternative. All five test wrappers exited `0`. The verdict is the number in `/logs/verifier/reward.txt`, not the shell exit. [Recorded output](results/verdicts.log) includes the actual CLI and function results, plus the hashes of the checker and each implementation.

## Rerun in this directory

Requires Bash, Docker with Linux containers, curl, `sha256sum` or `shasum`, and `diff`. No model, credentials or local Python installation.

```sh
bash fetch.sh
bash run.sh
diff -ru results .run
```

No diff means the recorded verdicts reproduced. Only [fetch.sh](fetch.sh) needs network access. It pulls a pinned Python 3.12 image and checks [the download hashes](sources.txt). [run.sh](run.sh) uses a fresh offline container per row, with this directory mounted read-only. [check.py](check.py) regenerates the ten tasks, runs only the unmodified `new-files` checker and calls the CLI and function separately. For each patch it starts from a new copy produced by the supplied `solve.sh`. The checker is run directly, not through Harbor.

## Scope and sources

This is a coverage test of **one** task, using an edit I introduced. It does not contradict the reported pass count, establish a mistake in any agent’s work, rank the two tool sets or test token savings. No model was called. The one-line change can also affect non-ASCII input; this comparison only needs one underscore.

The [generator](https://github.com/y-times-y/ytimesy/blob/49afe1fb6eedce93232b0004b6368deeb2854ad4/evals/bash-only/make_tasks.py) and [article source](https://github.com/y-times-y/ytimesy/blob/49afe1fb6eedce93232b0004b6368deeb2854ad4/src/content/blog/bash-only.html#L11) are pinned to `49afe1fb6eedce93232b0004b6368deeb2854ad4` and fetched, not included. The repository is [MIT-licensed](https://github.com/y-times-y/ytimesy/blob/49afe1fb6eedce93232b0004b6368deeb2854ad4/LICENSE); the [notice](ytimesy-MIT.txt) accompanies the patch excerpts. No saved web page, generated task tree or agent submission is distributed. Downloads stay in `.inputs/`, generated tasks stay in the disposable containers, and [SHA256SUMS](SHA256SUMS) covers the distributed files.
