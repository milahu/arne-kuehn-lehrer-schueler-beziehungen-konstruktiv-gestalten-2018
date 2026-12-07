# Update git-push CLI options

> modify the python script scripts/git-push.py
>
> by default, it should not call "git push" with the "--force" flag
>
> scripts/git-push.py should accept some CLI arguments, similar to the CLI interface of the "git push" command:
>
> - the remote name as the first positional argument
> - the flag "-f" or "--force" (which is then passed to "git push"
>
> the script should use the "argparse" python module to parse the CLI arguments

<details><summary>2 previous messages</summary>

> I’ll check how the script builds Git commands, then add the `argparse` interface and verify the resulting push commands.
>
> <details><summary>Edited a file, explored a file, a search, ran 3 commands</summary>
>
> - Ran `git status --short; rg --files --hidden -g AGENTS.md -g git-push.py -g '!\.git'`
>
> <details><summary>Explored a file, a search</summary>
>
> - Read `./scripts/git-push.py`
> - Searched for `scripts/git-push.py|git-push.py`
>
> </details>
>
> - Wrote `./scripts/git-push.py` (+28 -12)
>
> - Ran `git diff --check; python3 scripts/git-push.py --help; git remote get-url --push --all -- nonexistent`
>
> - Ran `python3 -B - <<'PY'
> import contextlib
> import io
> import runpy
> import subprocess
> import sys
> from unittest.mock import patch
>
> main = runpy.run_path("scripts/git-push.py")["main"]
> for argv, names, flags in [
>     ([], ["origin", "mirror"], ()),
>     (["mirror"], ["mirror"], ()),
>     (["mirror", "-f"], ["mirror"], ("--force",)),
>     (["--force", "upstream"], ["upstream"], ("--force",)),
>     (["--force"], ["origin", "mirror"], ("--force",)),
> ]:
>     calls = []
>     def git(*args, **kwargs):
>         calls.append(args)
>         stdout = "origin\nupstream\nmirror\n" if args == ("remote",) else "/tmp/repo\n"
>         return subprocess.CompletedProcess(args, 0, stdout, "")
>     with patch.object(sys, "argv", ["git-push.py", *argv]), patch.dict(main.__globals__, git=git), contextlib.redirect_stdout(io.StringIO()):
>         assert main() == 0
>     assert [call for call in calls if call[0] == "push"] == [
>         ("push", *flags, "--", name) for name in names
>     ], calls
> print("Five CLI cases passed")
> PY`
>
> </details>
</details>

Updated [scripts/git-push.py](./scripts/git-push.py) to parse `[remote] [-f | --force]` with `argparse`. Pushes are non-forced by default. Either force flag passes `--force` to Git, including on retries.

Omitting the remote preserves the existing behavior of pushing to all remotes except `upstream`. An explicit remote selects only that remote, including `upstream` if named.

Verified five CLI cases with mocked Git calls. No live pushes were made.
