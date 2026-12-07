# Rewrite git remote script in Python

> rewrite scripts/git-remote-add.sh as the python script scripts/git-remote-add.py
>
> instead of parsing the rpeo owner from \~/.git-credentials, the script should use the config value "config.github_repo_owner" from the config object returned by epub_fxl_scanner.shared.load_config
>
> instead of getting the repo name with `repo=$(basename `**`"$PWD"`**`)` the script should use config.github_repo_name
>
> ```python
> import os
> import sys
>
> # also import files from parent dir
> sys.path.insert(0, f"{os.path.dirname(os.path.dirname(__file__))}/src")
>
> # prefer to import files from workdir
> sys.path.insert(0, f"{os.getcwd()}/src")
>
> from epub_fxl_scanner.shared import (
>     load_config,
> )
>
> config = load_config()
> # config.github_repo_owner
> # config.github_repo_name
> ```
>
> the remote URLs of the git repos should no longer be stored in scripts/git-remote-add.sh, but now the git remote URLs are stored in the config like
> ```python
> git_repo_mirror_urls = [
>     f"https://github.com/{github_repo_owner}/{github_repo_name}",
>     f"https://codeberg.org/{github_repo_owner}/{github_repo_name}",
>     f"https://git.disroot.org/{github_repo_owner}/{github_repo_name}",
>     # https://github.com/milahu/darknet-git-hosting-services
>     f"http://gg6zxtreajiijztyy5g6bt5o6l3qu32nrg7eulyemlhxwwl6enk6ghad.onion/{github_repo_owner}/{github_repo_name}",
>     f"http://git.dkforestseeaaq2dqz2uflmlsybvnq2irzn4ygyvu53oazyorednviid.onion/{github_repo_owner}/{github_repo_name}",
>     f"http://it7otdanqu7ktntxzm427cba6i53w6wlanlh23v5i3siqmos47pzhvyd.onion/{github_repo_owner}/{github_repo_name}",
>     f"http://gdatura24gtdy23lxd7ht3xzx6mi7mdlkabpvuefhrjn4t5jduviw5ad.onion/{github_repo_owner}/{github_repo_name}",
> ]
> ```
>
> so one thing we have to add is the mapping from human-readable hostnames like "darktea.onion" to onion hostnames like "it7otdanqu7ktntxzm427cba6i53w6wlanlh23v5i3siqmos47pzhvyd.onion". to get a clean separation of code and data, this mapping should be stored in the config file (config.py)

<details><summary>2 previous messages</summary>

> I’ll check how the shell script names remotes and how `load_config()` reads `config.py`, then move the remote URLs and hostname aliases into the config.
>
> <details><summary>Created a file, edited a file, deleted a file, explored a file, a search, a list, ran 6 commands</summary>
>
> - Ran `git status --short; rg --files --hidden -g '!.git' | rg 'AGENTS.md|config.py|git-remote|shared.py'; rg -n 'git-remote-add|git_repo_mirror_urls|def load_config'`
>
> - Ran `for f in /AGENTS.md /media/AGENTS.md /media/ZYDFB0M9_24TB/AGENTS.md /media/ZYDFB0M9_24TB/root/AGENTS.md /media/ZYDFB0M9_24TB/root/home/AGENTS.md ../../AGENTS.md ../AGENTS.md AGENTS.md scripts/AGENTS.md src/AGENTS.md src/epub_fxl_scanner/AGENTS.md; do if test -f "$f"; then cat "$f"; fi; done
> ls -l bin/git-remote-add.py scripts/git-remote-add.sh
> git ls-files -s '*git-remote-add*'
> cat scripts/git-remote-add.sh
> sed -n '1,150p' src/epub_fxl_scanner/shared.py
> sed -n '310,350p' config.py`
>
> - Ran `cat bin/git-remote-add.py; ls -ld bin scripts; rg -n 'github_repo_(owner|name)' bin scripts | head -40; head -35 config.py`
>
> - Wrote `./config.py` (+12 -5)
> - Wrote `./scripts/git-remote-add.py` (+44 -0)
> - Deleted `./scripts/git-remote-add.sh` (+0 -36)
>
> - Ran `chmod +x scripts/git-remote-add.py && git diff --check`
>
> - Ran `python3 - <<'PY'
> from pathlib import Path
> import subprocess
> from tempfile import TemporaryDirectory
>
> script = Path("scripts/git-remote-add.py").resolve()
> config = Path("config.py").read_text().replace('github_repo_owner = ""', 'github_repo_owner = "test-owner"').replace('github_repo_name = ""', 'github_repo_name = "test-book"')
> with TemporaryDirectory() as directory:
>     Path(directory, "config.py").write_text(config)
>     def run(*args):
>         return subprocess.check_output(args, cwd=directory, text=True).strip()
>     run("git", "init", "-q")
>     run("git", "remote", "add", "darktea.onion", "https://example.test/old")
>     for proxy in ("old-proxy", "duplicate-proxy"):
>         run("git", "config", "--add", "remote.darktea.onion.proxy", proxy)
>     run(str(script))
>     run(str(script))
>     assert set(run("git", "remote").splitlines()) == {"github.com", "codeberg.org", "git.disroot.org", "darktea.onion", "darkforest.onion", "righttoprivacy.onion", "gdatura.onion"}
>     assert run("git", "remote", "get-url", "github.com") == "https://github.com/test-owner/test-book"
>     for name in ("darktea.onion", "darkforest.onion", "righttoprivacy.onion", "gdatura.onion"):
>         assert run("git", "remote", "get-url", name).endswith(".onion/test-owner/test-book")
>         assert run("git", "config", "--get-all", f"remote.{name}.proxy") == "socks5h://127.0.0.1:9050"
>     print("Verified all seven remotes, existing URL replacement, and repeat runs.")
> PY
> git status --short -- config.py scripts/git-remote-add.sh scripts/git-remote-add.py`
>
> <details><summary>Explored a file, a search, a list</summary>
>
> - Searched for `cv2|^import|^from` in `config.py`
> - Listed files in `.venv`
> - Read `./src/epub_fxl_scanner/shared.py`
>
> </details>
>
> - Ran `python3 - <<'PY'
> from pathlib import Path
> import os
> import subprocess
> from tempfile import TemporaryDirectory
>
> script = Path("scripts/git-remote-add.py").resolve()
> config = Path("config.py").read_text().replace('github_repo_owner = ""', 'github_repo_owner = "test-owner"').replace('github_repo_name = ""', 'github_repo_name = "test-book"')
> with TemporaryDirectory() as directory:
>     Path(directory, "config.py").write_text(config)
>     Path(directory, "cv2.py").write_text("IMWRITE_TIFF_COMPRESSION = 259\nIMWRITE_TIFF_COMPRESSION_ADOBE_DEFLATE = 8\n")
>     def run(*args):
>         return subprocess.check_output(args, cwd=directory, text=True, env={**os.environ, "PYTHONPATH": directory}).strip()
>     run("git", "init", "-q")
>     run("git", "remote", "add", "darktea.onion", "https://example.test/old")
>     for proxy in ("old-proxy", "duplicate-proxy"):
>         run("git", "config", "--add", "remote.darktea.onion.proxy", proxy)
>     run(str(script))
>     run(str(script))
>     assert set(run("git", "remote").splitlines()) == {"github.com", "codeberg.org", "git.disroot.org", "darktea.onion", "darkforest.onion", "righttoprivacy.onion", "gdatura.onion"}
>     assert run("git", "remote", "get-url", "github.com") == "https://github.com/test-owner/test-book"
>     for name in ("darktea.onion", "darkforest.onion", "righttoprivacy.onion", "gdatura.onion"):
>         assert run("git", "remote", "get-url", name).endswith(".onion/test-owner/test-book")
>         assert run("git", "config", "--get-all", f"remote.{name}.proxy") == "socks5h://127.0.0.1:9050"
>     print("Verified all seven remotes, existing URL replacement, and repeat runs.")
> PY
> git diff --check`
>
> </details>
</details>

Replaced `scripts/git-remote-add.sh` with executable [scripts/git-remote-add.py](./scripts/git-remote-add.py). It loads the repository owner, name, mirror URLs, and onion hostname aliases from [config.py](./config.py) via `load_config()`.

The script adds or updates all seven configured remotes and sets the Tor proxy for onion remotes. Set `github_repo_owner` and `github_repo_name` in `config.py` before running it.

Verified in a temporary Git repository that rerunning the script updates existing URLs and leaves one proxy setting per onion remote. The test stubbed the two OpenCV constants used by `config.py` because OpenCV was unavailable in the test environment.
