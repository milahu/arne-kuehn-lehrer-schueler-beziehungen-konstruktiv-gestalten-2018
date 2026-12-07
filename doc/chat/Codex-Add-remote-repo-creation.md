# Add remote repo creation

> modify the python script scripts/git-push.py
>
> if the repo does not-yet exist on the remote, then the script should create the repo.
> most git forges (github.com, most gitea instances) do not enable "push to create", so we have to send API requests to create the repo. the script should read API auth tokens from the git config file "$HOME/.git-credentials" (or from our own config file "$HOME/.config/epub-fxl-scanner/config.toml" where the app name "epub-fxl-scanner" is stored in config.toml (not hard-coded in git-push.py)
>
> the script has to support 2 types of git forges: github.com and gitea instances. probably the script should use existing API client libraries from pypi
>
> for gitea instances, the script should also support tor-hidden gitea instances, assuming a tor socks5 proxy is running on localhost
>
> the script should try to avoid API requests (especially API requests with API auth tokens) as much as possible, so it should not used authenticated API requests only to check whether the repo exists on the remote, instead it should just run "git ls-remote [https://example.com/owner/repo](https://example.com/owner/repo)"
>
> at the end of the script run, the script should print a summary, and it should also print a list of short error messages (so the errors dont get lost in the terminal history)

<details><summary>4 previous messages</summary>

> I’ll inspect the push script and project configuration, then add repository creation and verify the GitHub, Gitea, and Tor paths.
>
> <details><summary>Explored 2 files, 2 searches, a list, ran 4 commands, searched the web</summary>
>
> - Ran `git status --short; rg --files --hidden -g '!.git' -g 'AGENTS.md' -g '*git-push*' -g '*.toml' -g '*requirements*'; cat scripts/git-push.py; ls -a`
>
> - Ran `ls -a scripts; git config --show-origin --get-regexp '^remote\..*\.(url|pushurl|proxy)$' | sed -E 's#(https?://)[^ /]+@#\1[redacted]@#g'; rg -n 'app.name|app_name|git-push|git-credentials|socks5|tomllib|python.*packages' config.toml shell.nix src scripts readme.md; ls -l AGENTS.md ../AGENTS.md .agents 2>/dev/null; head -75 config.toml`
>
> <details><summary>Explored 2 files, 2 searches, a list</summary>
>
> - Read `./scripts/git-remote-add.py`
> - Read `./src/epub_fxl_scanner/shared.py`
> - Searched for `python|requests|socks` in `shell.nix`
> - Searched for `config.toml|git-push` in `readme.md`
> - Listed files in `*AGENTS.md`
>
> </details>
>
> - Ran `rg -n 'git_repo|github_repo' config.toml src/epub_fxl_scanner/shared.py; sed -n '39,62p' shell.nix; python3 -c 'import requests; print(requests.__version__); import socks'`
>
> Searched the web for `site:docs.github.com REST repositories create repository authenticated user organization authenticated user GET /user ...`
>
> Searched the web for `site:github.com/go-gitea/gitea "repository does not exist or you do not have access" git push`
>
> - Ran `python3 - <<'PY'
> import subprocess,tempfile
> with tempfile.NamedTemporaryFile(mode='w') as f:
>  f.write('https://user:dummy@github.com\n'); f.flush()
>  r=subprocess.run(['git','credential-store','--file',f.name,'get'],input='protocol=https\nhost=github.com\npath=owner/repo\n\n',text=True,capture_output=True)
>  print(bool(r.stdout),r.returncode)
> PY
> rg -n 'curl|pysocks' shell.nix`
>
> </details>
>
> The existing script force-pushes each remote, skips `upstream`, and puts onion remotes last. I’ll preserve that behavior and use an anonymous Git probe followed by a normal push before attempting creation. That gives private repositories a chance to push with zero API calls.
>
> <details><summary>Edited 2 files, ran 3 commands, searched the web</summary>
>
> - Ran `cat > scripts/git-push.py <<'PY'
> #!/usr/bin/env python3
>
> import os
> from pathlib import Path
> import re
> import subprocess
> import sys
> import tomllib
> from urllib.parse import quote, unquote, urlsplit, urlunsplit
>
>
> TOR_PROXY = "socks5h://127.0.0.1:9050"
> PROJECT_CONFIG = Path(__file__).resolve().parents[1] / "config.toml"
> MISSING = re.compile(
>     r"repository .*not found|repository does not exist|returned error: 404",
>     re.IGNORECASE,
> )
> AUTH_REQUIRED = re.compile(r"could not read (?:username|password)|returned error: 401",
>                            re.IGNORECASE)
>
>
> def git(*args, timeout=None, anonymous=False):
>     env = dict(os.environ, LC_ALL="C", GIT_TERMINAL_PROMPT="0")
>     if anonymous:
>         env["GIT_ASKPASS"] = "/bin/false"
>     return subprocess.run(
>         ["git", *args], env=env, capture_output=True, text=True,
>         errors="replace", timeout=timeout,
>     )
>
>
> def redact(message):
>     return re.sub(r"(https?://)[^/\s'\"]+@", r"\1", message)
>
>
> def git_error(result):
>     lines = result.stderr.strip().splitlines()
>     for prefix in ("remote:", "fatal:", "error:"):
>         for line in lines:
>             if line.startswith(prefix):
>                 return redact(line)[:240]
>     return redact(lines[-1])[:240] if lines else f"Git exited with status {result.returncode}"
>
>
> def read_config(path):
>     try:
>         with path.open("rb") as file:
>             return tomllib.load(file)
>     except FileNotFoundError:
>         return {}
>     except (OSError, ValueError):
>         raise RuntimeError(f"Cannot read {path}") from None
>
>
> def api_token(url):
>     host = url.netloc.rsplit("@", 1)[-1].lower()
>     app_name = read_config(PROJECT_CONFIG).get("app_name")
>     if app_name:
>         config_path = Path.home() / ".config" / app_name / "config.toml"
>         token = [REDACTED_SECRET]"git_tokens", {}).get(host)
>         if isinstance(token, str) and token:
>             return token
>
>     credentials_path = Path.home() / ".git-credentials"
>     try:
>         entries = credentials_path.read_text().splitlines()
>     except FileNotFoundError:
>         return None
>
>     matches = []
>     for entry in entries:
>         stored = urlsplit(entry)
>         if stored.scheme != url.scheme or stored.netloc.rsplit("@", 1)[-1].lower() != host:
>             continue
>         if not stored.password or (url.username and url.username != stored.username):
>             continue
>         scope = unquote(stored.path).strip("/").removesuffix(".git")
>         path = unquote(url.path).strip("/").removesuffix(".git")
>         if not scope or path == scope or path.startswith(scope + "/"):
>             matches.append((len(scope), unquote(stored.password)))
>     return max(matches, key=lambda match: match[0])[1] if matches else None
>
>
> def create_repo(url, proxy):
>     parts = url.path.strip("/").split("/")
>     owner, name = (unquote(part) for part in parts[-2:])
>     name = name.removesuffix(".git")
>     if any(not part or part in {".", ".."} or "/" in part for part in (owner, name)):
>         raise RuntimeError("Invalid repository owner or name")
>     token = [REDACTED_SECRET]
>     if not token:
>         raise RuntimeError("No API token in the user config or ~/.git-credentials")
>
>     try:
>         import requests
>     except ImportError:
>         raise RuntimeError("Repository creation requires requests[socks]") from None
>
>     if url.hostname == "github.com":
>         api = "https://api.github.com"
>         auth = f"Bearer {token}"
>     else:
>         prefix = "/".join(parts[:-2])
>         host = url.netloc.rsplit("@", 1)[-1]
>         api = f"{url.scheme}://{host}{'/' + prefix if prefix else ''}/api/v1"
>         auth = f"token {token}"
>
>     with requests.Session() as session:
>         # Keep netrc and environment proxy overrides out of token-bearing requests.
>         session.trust_env = False
>         session.headers.update(Authorization=auth, Accept="application/json")
>         if proxy:
>             session.proxies.update(http=proxy, https=proxy)
>         try:
>             identity = session.get(f"{api}/user", timeout=30, allow_redirects=False)
>             if identity.status_code != 200:
>                 raise RuntimeError(f"API account lookup returned HTTP {identity.status_code}")
>             login = identity.json()["login"]
>             endpoint = "/user/repos" if login.casefold() == owner.casefold() else (
>                 f"/orgs/{quote(owner, safe='')}/repos"
>             )
>             response = session.post(
>                 api + endpoint, json={"name": name, "private": True, "auto_init": False},
>                 timeout=30, allow_redirects=False,
>             )
>         except requests.RequestException as exc:
>             raise RuntimeError(f"Forge API request failed ({type(exc).__name__})") from None
>         except (AttributeError, KeyError, TypeError, ValueError):
>             raise RuntimeError("Invalid API account response") from None
>
>     if response.status_code != 201:
>         raise RuntimeError(f"API repository creation returned HTTP {response.status_code}")
>
>
> def is_onion(url):
>     return bool(url.hostname and url.hostname.endswith(".onion"))
>
>
> def probe(url, proxy):
>     clean_url = urlunsplit((url.scheme, url.netloc.rsplit("@", 1)[-1], url.path, "", ""))
>     options = [
>         "-c", "credential.helper=", "-c", "http.extraHeader=",
>         "-c", f"http.{clean_url}.extraHeader=", "-c", "http.followRedirects=false",
>     ]
>     if proxy:
>         options += ["-c", f"http.{clean_url}.proxy={proxy}"]
>     try:
>         result = git(*options, "ls-remote", "--", clean_url, timeout=30, anonymous=True)
>     except subprocess.TimeoutExpired:
>         return False
>     return result.returncode != 0 and bool(
>         MISSING.search(result.stderr) or AUTH_REQUIRED.search(result.stderr)
>     )
>
>
> def push(remote, proxy):
>     print(f"> git push {remote} --force", flush=True)
>     options = ["-c", f"remote.{remote}.proxy={proxy}"] if proxy else []
>     result = git(*options, "push", "--force", "--", remote)
>     if result.stdout:
>         print(redact(result.stdout), end="", flush=True)
>     if result.stderr:
>         print(redact(result.stderr), end="", file=sys.stderr, flush=True)
>     return result
>
>
> def main():
>     errors = []
>     remotes = []
>     pushed = created = skipped = 0
>     result = git("remote")
>     if result.returncode:
>         errors.append(git_error(result))
>
>     for remote in result.stdout.splitlines():
>         if remote == "upstream":
>             skipped += 1
>             continue
>         result = git("remote", "get-url", "--push", "--all", remote)
>         if result.returncode:
>             errors.append(f"{remote}: {git_error(result)}")
>             continue
>         try:
>             urls = [urlsplit(line) for line in result.stdout.splitlines()]
>         except ValueError:
>             errors.append(f"{remote}: Invalid push URL")
>             continue
>         remotes.append((remote, urls))
>
>     for remote, urls in sorted(remotes, key=lambda item: any(map(is_onion, item[1]))):
>         proxy = None
>         if any(map(is_onion, urls)):
>             configured = git("config", "--get", f"remote.{remote}.proxy").stdout.strip()
>             proxy = configured if configured.startswith("socks5h://") else TOR_PROXY
>
>         candidates = [
>             url for url in dict.fromkeys(urls)
>             if url.scheme in {"http", "https"} and url.hostname
>             and len(url.path.strip("/").split("/")) >= 2
>             and probe(url, proxy)
>         ]
>         result = push(remote, proxy)
>         creation_errors = []
>         if result.returncode and candidates and (
>             MISSING.search(result.stderr) or AUTH_REQUIRED.search(result.stderr)
>         ):
>             for url in candidates:
>                 try:
>                     create_repo(url, proxy)
>                 except (RuntimeError, OSError, ValueError) as exc:
>                     message = str(exc) if isinstance(exc, RuntimeError) else "Cannot read credentials"
>                     creation_errors.append(f"{remote} ({url.hostname}): {message}")
>                 else:
>                     created += 1
>                     print(f"Created repository on {url.hostname}", flush=True)
>             # Another process may have created the repository in the meantime.
>             if len(creation_errors) < len(candidates) or any(
>                 error.endswith(("HTTP 409", "HTTP 422")) for error in creation_errors
>             ):
>                 result = push(remote, proxy)
>
>         if result.returncode:
>             errors.extend(creation_errors)
>             errors.append(f"{remote}: {git_error(result)}")
>         else:
>             pushed += 1
>
>     failed = len({error.split(":", 1)[0].split(" (", 1)[0] for error in errors})
>     print(f"\nSummary — {pushed} pushed, {created} created, {skipped} skipped, {failed} failed")
>     if errors:
>         print("Errors")
>         for error in errors:
>             print(f"  - {error}")
>     return int(bool(errors))
>
>
> if __name__ == "__main__":
>     raise SystemExit(main())
> PY
> sed -i '1i app_name = "epub-fxl-scanner"\n' config.toml
> sed -i '/^      requests$/a\      pysocks' shell.nix
> git diff --check`
>
> - Ran `head -55 readme.md; git diff --stat; rg -n 'app_name|git_repo_mirror_urls' scripts/import-config.py; command -v nix; ls /usr/lib/python3/dist-packages/requests 2>/dev/null`
>
> - Wrote `./config.toml` (+7 -0)
> - Wrote `./scripts/git-push.py` (+18 -8)
>
> Searched the web for `site:github.com/go-gitea/gitea "push to create is not enabled" HTTP git repository`
>
> - Wrote `./scripts/git-push.py` (+2 -1)
>
> - Ran `python3 - <<'PY'
> import contextlib
> import io
> import os
> from pathlib import Path
> import runpy
> import subprocess
> import sys
> import tempfile
> from types import SimpleNamespace
> from unittest.mock import patch
> from urllib.parse import urlsplit
>
> path = Path('scripts/git-push.py').resolve()
> script = runpy.run_path(str(path))
> main = script['main']
> g = main.__globals__
> def result(stdout='', stderr='', code=0):
>     return subprocess.CompletedProcess([], code, stdout, stderr)
>
> api_calls = []
> class Session:
>     def __init__(self):
>         self.headers = {}
>         self.proxies = {}
>     def __enter__(self):
>         return self
>     def __exit__(self, *args):
>         pass
>     def get(self, url, **kwargs):
>         api_calls.append((url, self.proxies.copy(), self.headers['Authorization'], kwargs))
>         return SimpleNamespace(status_code=200, json=lambda: {'login': 'alice'})
>     def post(self, url, **kwargs):
>         api_calls.append((url, self.proxies.copy(), self.headers['Authorization'], kwargs))
>         return SimpleNamespace(status_code=201)
>
> fake_requests = SimpleNamespace(Session=Session, RequestException=OSError)
> with tempfile.TemporaryDirectory() as temp:
>     temp = Path(temp)
>     with patch.dict(os.environ, {'HOME': str(temp)}), patch.dict(sys.modules, requests=fake_requests):
>         (temp / '.git-credentials').write_text('https://alice:dummy%21@github.com\n')
>         pref = temp / '.config' / 'epub-fxl-scanner'
>         pref.mkdir(parents=True)
>         (pref / 'config.toml').write_text('[git_tokens]\n"forge.onion" = "tor-example"\n')
>         g['create_repo'](urlsplit('https://github.com/alice/project.git'), None)
>         g['create_repo'](urlsplit('http://forge.onion/git/team/project'), g['TOR_PROXY'])
>         assert api_calls[1][0:3] == ('https://api.github.com/user/repos', {}, 'Bearer dummy!')
>         assert api_calls[3][0:3] == (
>             'http://forge.onion/git/api/v1/orgs/team/repos',
>             dict(http=g['TOR_PROXY'], https=g['TOR_PROXY']), 'token tor-example')
>         assert all(not call[3]['allow_redirects'] for call in api_calls)
>         assert api_calls[3][3]['json'] == dict(name='project', private=True, auto_init=False)
>
>     attempts = []
>     creations = []
>     def simulated_git(*args, **kwargs):
>         if args == ('remote',):
>             return result('a-onion\nb-private\nc-broken\nupstream\n')
>         if args[:2] == ('remote', 'get-url'):
>             urls = {'a-onion': 'http://forge.onion/team/new', 'b-private': 'https://github.com/alice/private',
>                     'c-broken': 'https://github.com/alice/broken'}
>             return result(urls[args[-1]] + '\n')
>         if args[0] == 'config':
>             return result(code=1)
>         if 'ls-remote' in args:
>             assert kwargs['anonymous']
>             if 'forge.onion' in args[-1]:
>                 assert any(g['TOR_PROXY'] in arg for arg in args)
>             return result(stderr='fatal: could not read Username', code=128)
>         remote = args[-1]
>         attempts.append(remote)
>         if remote == 'a-onion' and not creations:
>             return result(stderr='remote: Push to create is not enabled for users.', code=128)
>         if remote == 'c-broken':
>             return result(stderr='fatal: Could not resolve host', code=128)
>         return result()
>
>     out = io.StringIO()
>     with patch.dict(g, git=simulated_git, create_repo=lambda u, p: creations.append((u.hostname, p))):
>         with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
>             assert main() == 1
>     assert attempts == ['b-private', 'c-broken', 'a-onion', 'a-onion'], attempts
>     assert creations == [('forge.onion', g['TOR_PROXY'])]
>     assert '2 pushed, 1 created, 1 skipped, 1 failed' in out.getvalue()
>     assert 'c-broken: fatal: Could not resolve host' in out.getvalue()
>
>     work = temp / 'work'
>     bare = temp / 'bare'
>     subprocess.run(['git', 'init', '-q', '--bare', str(bare)], check=True)
>     subprocess.run(['git', 'init', '-q', '-b', 'main', str(work)], check=True)
>     def local_git(*args):
>         return subprocess.check_output(['git', '-C', str(work), *args], text=True)
>     local_git('-c', 'user.name=Test', '-c', 'user.email=test@example.test',
>               'commit', '-q', '--allow-empty', '-m', 'test')
>     local_git('remote', 'add', 'mirror', str(bare))
>     local_git('remote', 'add', 'upstream', str(temp / 'unused'))
>     local_git('config', 'push.default', 'current')
>     output = subprocess.run([sys.executable, str(path)], cwd=work, text=True, capture_output=True)
>     assert output.returncode == 0, output
>     assert '1 pushed, 0 created, 1 skipped, 0 failed' in output.stdout
>     assert local_git('ls-remote', 'mirror', 'refs/heads/main').startswith(local_git('rev-parse', 'HEAD').strip())
> print('Passed API, credentials, Tor routing, summary and real local Git push checks')
> PY
> git diff --check
> nix-instantiate --parse shell.nix >/dev/null`
>
> </details>
</details>

Updated [scripts/git-push.py](./scripts/git-push.py) to create missing GitHub and Gitea repositories over HTTP(S), then retry the push. It uses `git ls-remote` and a normal Git push before calling the forge API. Gitea onion remotes use the local Tor SOCKS5 proxy, defaulting to `127.0.0.1:9050`.

API tokens come from the `[git_tokens]` table in `~/.config/<app_name>/config.toml`, with `~/.git-credentials` as a fallback. The app name and setup example are in [config.toml](./config.toml). New repositories are private, and pushes use your usual Git credentials.

The script prints counts for pushed, created, skipped, and failed remotes, followed by short errors. It exits nonzero if any remote fails.

Verified with a real local Git push and simulated GitHub, Gitea, and Tor API calls. Live forge creation and Tor connectivity remain unverified.
