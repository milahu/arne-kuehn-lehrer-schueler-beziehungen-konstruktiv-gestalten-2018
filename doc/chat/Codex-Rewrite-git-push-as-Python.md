# Rewrite git-push as Python

> rewrite the bash script scripts/git-push.sh as the python script scripts/git-push.py

<details><summary>2 previous messages</summary>

> I’ll read the Bash script and repository instructions, then port it to Python and verify its behavior.
>
> <details><summary>Created a file, deleted a file, explored a search, ran 5 commands</summary>
>
> - Ran `cat scripts/git-push.sh; for f in /AGENTS.md /media/AGENTS.md /media/ZYDFB0M9_24TB/AGENTS.md /media/ZYDFB0M9_24TB/root/AGENTS.md /media/ZYDFB0M9_24TB/root/home/AGENTS.md /media/ZYDFB0M9_24TB/root/home/user/AGENTS.md ../AGENTS.md ../../AGENTS.md AGENTS.md scripts/AGENTS.md; do if test -f "$f"; then cat "$f"; fi; done`
>
> - Ran `git status --short; ls -l scripts; rg --files --hidden -g AGENTS.md -g '!.git'`
>
> <details><summary>Explored a search</summary>
>
> - Searched for `git-push\.(sh|py)`
>
> </details>
>
> - Ran `cat scripts/git-remote-add.py scripts/git-merge-upstream.py; git ls-files scripts/git-push.sh`
>
> - Wrote `./scripts/git-push.py` (+23 -0)
> - Deleted `./scripts/git-push.sh` (+0 -12)
>
> - Ran `chmod +x scripts/git-push.py`
>
> - Ran `python3 - <<'PY'
> import os
> from pathlib import Path
> import subprocess
> from tempfile import TemporaryDirectory
>
> script = Path("scripts/git-push.py").resolve()
> original = subprocess.check_output(["git", "show", "HEAD:scripts/git-push.sh"])
> with TemporaryDirectory() as directory:
>     stub = Path(directory) / "git"
>     stub.write_text("""#!/bin/sh
> case "$*" in
>     'remote show') printf '%s' "$REMOTES" ;;
>     'push '*)
>         printf 'called: %s\n' "$*"
>         case "$2" in fail*) exit 7 ;; esac ;;
>     *) exit 99 ;;
> esac
> """)
>     stub.chmod(0o755)
>     cases = (
>         ("a.onion\nfail-clear\nb.onion\nz-clear\n", 0),
>         ("fail-last.onion\nclear\n", 7),
>         ("fail-clear\n", 0),
>         ("", 0),
>     )
>     for remotes, status in cases:
>         env = dict(os.environ, PATH=f"{directory}:{os.environ['PATH']}", REMOTES=remotes)
>         expected = subprocess.run(["bash"], input=original, capture_output=True, env=env)
>         actual = subprocess.run([script], capture_output=True, env=env)
>         assert (actual.returncode, actual.stdout, actual.stderr) == (
>             status, expected.stdout, expected.stderr
>         ), (remotes, expected, actual)
> print("Bash/Python parity verified for four stubbed Git scenarios")
> PY
> git diff --check
> git status --short -- scripts`
>
> </details>
</details>

Replaced `scripts/git-push.sh` with executable [scripts/git-push.py](./scripts/git-push.py). It preserves the Bash script’s behavior: force-push to clearnet remotes first, then `.onion` remotes, and keep going after a failed push. The exit status still comes from the last `.onion` push, or is zero when there are none.

Verified parity in four scenarios using a stubbed `git`. No real pushes were made.
