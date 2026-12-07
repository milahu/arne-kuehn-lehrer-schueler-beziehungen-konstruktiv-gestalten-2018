# Load upstream URL from config

> in the python script scripts/git-merge-upstream.py:
> move the currently hard-coded UPSTREAM_URL to config.toml (and rename the item name to "upstream_repo_url"), and use the function "load_config" from src/epub_fxl_scanner/shared.py to load the config

<details><summary>2 previous messages</summary>

> I’ll check how the script and shared config loader work, then move the upstream URL into `config.toml` and verify the script reads it.
>
> <details><summary>Edited 2 files, explored 2 searches, ran 3 commands</summary>
>
> - Ran `git status --short; rg --files --hidden -g 'AGENTS.md' -g '*config.toml' -g 'git-merge-upstream.py' -g 'shared.py' -g 'pyproject.toml'; rg -n 'UPSTREAM_URL|def load_config|load_config\(' scripts src`
>
> - Ran `ls -a; ls -a scripts; cat scripts/git-merge-upstream.py scripts/git-remote-add.py; sed -n '1,205p' src/epub_fxl_scanner/shared.py; head -100 config.toml; for f in /AGENTS.md /media/AGENTS.md /media/ZYDFB0M9_24TB/AGENTS.md /media/ZYDFB0M9_24TB/root/{AGENTS.md,home/AGENTS.md,home/user/AGENTS.md,home/user/src/AGENTS.md,home/user/src/milahu/AGENTS.md} AGENTS.md scripts/AGENTS.md; do if test -f "$f"; then cat "$f"; fi; done`
>
> <details><summary>Explored 2 searches</summary>
>
> - Searched for `github_repo|git_repo|^\[` in `config.toml`
> - Searched for `git-merge-upstream|git-remote-add` in `readme.md`
>
> </details>
>
> - Wrote `./config.toml` (+1 -0)
> - Wrote `./scripts/git-merge-upstream.py` (+17 -5)
>
> - Ran `git diff --check
> python3 scripts/git-merge-upstream.py --help
> python3 - <<'PY'
> import os
> from pathlib import Path
> import runpy
> import sys
> import tempfile
> from types import SimpleNamespace
> from unittest.mock import patch
>
> root = Path.cwd()
> script = runpy.run_path(str(root / "scripts/git-merge-upstream.py"))
> main = script["main"]
> original = "https://github.com/milahu/epub-fxl-scanner"
> custom = "https://example.test/other/upstream"
> with tempfile.TemporaryDirectory() as workdir, patch.object(sys, "argv", ["git-merge-upstream.py"]):
>     os.chdir(workdir)
>     for expected in [original, custom]:
>         if expected == custom:
>             config = (root / "config.toml").read_text()
>             Path("config.toml").write_text(config.replace(original, custom))
>         calls = []
>         def git(*args, **kwargs):
>             calls.append(args)
>             return SimpleNamespace(returncode=0, stdout="")
>         with patch.dict(main.__globals__, run_git=git):
>             main()
>         assert calls[1:] == [
>             ("fetch", expected, "main:remotes/upstream/main"),
>             ("merge", "remotes/upstream/main", "-m", f"merge the main branch of {expected}"),
>         ], calls
>     os.chdir(root)
> print("Verified default and overridden upstream URLs in fetch and merge.")
> PY`
>
> </details>
</details>

Moved the hard-coded URL into [config.toml](./config.toml:116) as `upstream_repo_url`. [git-merge-upstream.py](./scripts/git-merge-upstream.py) now reads it with the shared `load_config` function. It uses `config.toml` from the current directory when present and falls back to the script’s repository config.

Verified with mocked Git calls that both the default and an overridden URL are used in the fetch command and merge commit message.
