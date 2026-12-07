#!/usr/bin/env python3

import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import tomllib
from urllib.parse import quote, unquote, urlsplit, urlunsplit


TOR_PROXY = "socks5h://127.0.0.1:9050"
PROJECT_CONFIG = Path(__file__).resolve().parents[1] / "config.toml"
MISSING = re.compile(
    r"repository .*not found|repository does not exist|returned error: 404"
    r"|push to create is not enabled",
    re.IGNORECASE,
)
AUTH_REQUIRED = re.compile(
    r"could not read (?:username|password)|returned error: 401", re.IGNORECASE,
)


def git(*args, timeout=None, anonymous=False):
    env = dict(os.environ, LC_ALL="C", GIT_TERMINAL_PROMPT="0")
    if anonymous:
        env["GIT_ASKPASS"] = "/bin/false"
    return subprocess.run(
        ["git", *args], env=env, capture_output=True, text=True,
        errors="replace", timeout=timeout,
    )


def redact(message):
    return re.sub(r"(https?://)[^/\s'\"]+@", r"\1", message)


def git_error(result):
    lines = result.stderr.strip().splitlines()
    for prefix in ("remote:", "fatal:", "error:"):
        for line in lines:
            if line.startswith(prefix):
                return redact(line)[:240]
    return redact(lines[-1])[:240] if lines else f"Git exited with status {result.returncode}"


def read_config(path):
    try:
        with path.open("rb") as file:
            return tomllib.load(file)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        raise RuntimeError(f"Cannot read {path}") from None


def api_token(url):
    host = url.netloc.rsplit("@", 1)[-1].lower()
    app_name = read_config(PROJECT_CONFIG).get("app_name")
    if isinstance(app_name, str) and app_name:
        config_path = Path.home() / ".config" / app_name / "config.toml"
        tokens = read_config(config_path).get("git_tokens", {})
        if not isinstance(tokens, dict):
            raise RuntimeError(f"Expected a [git_tokens] table in {config_path}")
        token = tokens.get(host)
        if isinstance(token, str) and token:
            return token

    credentials_path = Path.home() / ".git-credentials"
    try:
        entries = credentials_path.read_text().splitlines()
    except FileNotFoundError:
        return None

    path = unquote(url.path).strip("/").removesuffix(".git")
    matches = []
    for entry in entries:
        try:
            stored = urlsplit(entry)
        except ValueError:
            continue
        if stored.scheme != url.scheme or stored.netloc.rsplit("@", 1)[-1].lower() != host:
            continue
        if not stored.password or (url.username and url.username != stored.username):
            continue
        scope = unquote(stored.path).strip("/").removesuffix(".git")
        if not scope or path == scope or path.startswith(scope + "/"):
            matches.append((len(scope), unquote(stored.password)))
    return max(matches, key=lambda match: match[0])[1] if matches else None


def create_repo(url, proxy):
    parts = url.path.strip("/").split("/")
    owner, name = (unquote(part) for part in parts[-2:])
    name = name.removesuffix(".git")
    if any(not part or part in {".", ".."} or "/" in part for part in (owner, name)):
        raise RuntimeError("Invalid repository owner or name")
    token = api_token(url)
    if not token:
        raise RuntimeError("No API token in the user config or ~/.git-credentials")

    try:
        import requests
    except ImportError:
        raise RuntimeError("Repository creation requires requests[socks]") from None

    if url.hostname == "github.com":
        api = "https://api.github.com"
        auth = f"Bearer {token}"
    else:
        prefix = "/".join(parts[:-2])
        host = url.netloc.rsplit("@", 1)[-1]
        api = f"{url.scheme}://{host}{'/' + prefix if prefix else ''}/api/v1"
        auth = f"token {token}"

    with requests.Session() as session:
        # Keep netrc and environment proxy overrides out of token-bearing requests.
        session.trust_env = False
        session.headers.update(Authorization=auth, Accept="application/json")
        if proxy:
            session.proxies.update(http=proxy, https=proxy)
        try:
            identity = session.get(f"{api}/user", timeout=30, allow_redirects=False)
            if identity.status_code != 200:
                raise RuntimeError(f"API account lookup returned HTTP {identity.status_code}")
            login = identity.json()["login"]
            endpoint = "/user/repos" if login.casefold() == owner.casefold() else (
                f"/orgs/{quote(owner, safe='')}/repos"
            )
            response = session.post(
                api + endpoint, json={"name": name, "private": True, "auto_init": False},
                timeout=30, allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise RuntimeError(f"Forge API request failed ({type(exc).__name__})") from None
        except (AttributeError, KeyError, TypeError, ValueError):
            raise RuntimeError("Invalid API account response") from None

    if response.status_code != 201:
        raise RuntimeError(f"API repository creation returned HTTP {response.status_code}")


def is_onion(url):
    return bool(url.hostname and url.hostname.endswith(".onion"))


def probe(url, proxy):
    clean_url = urlunsplit((url.scheme, url.netloc.rsplit("@", 1)[-1], url.path, "", ""))
    options = [
        "-c", "credential.helper=", "-c", "http.extraHeader=",
        "-c", f"http.{clean_url}.extraHeader=", "-c", "http.followRedirects=false",
    ]
    if proxy:
        options += ["-c", f"http.{clean_url}.proxy={proxy}"]
    try:
        result = git(*options, "ls-remote", "--", clean_url, timeout=30, anonymous=True)
    except subprocess.TimeoutExpired:
        return False
    return result.returncode != 0 and bool(
        MISSING.search(result.stderr) or AUTH_REQUIRED.search(result.stderr)
    )


def push(remote, proxy, force):
    push_args = ["push"]
    if force:
        push_args.append("--force")
    push_args.extend(("--", remote))
    print(f"> git {' '.join(push_args)}", flush=True)
    options = ["-c", f"remote.{remote}.proxy={proxy}"] if proxy else []
    result = git(*options, *push_args)
    if result.stdout:
        print(redact(result.stdout), end="", flush=True)
    if result.stderr:
        print(redact(result.stderr), end="", file=sys.stderr, flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description="Push to Git remotes.")
    parser.add_argument(
        "remote", nargs="?", help="remote to push to (default: all except upstream)",
    )
    parser.add_argument("-f", "--force", action="store_true", help="force the push")
    args = parser.parse_args()

    errors = []
    remotes = []
    pushed = created = skipped = failed = 0
    if args.remote is None:
        result = git("remote")
        if result.returncode:
            errors.append(git_error(result))
            failed += 1
        remote_names = result.stdout.splitlines()
    else:
        remote_names = [args.remote]

    for remote in remote_names:
        if args.remote is None and remote == "upstream":
            skipped += 1
            continue
        result = git("remote", "get-url", "--push", "--all", "--", remote)
        if result.returncode:
            errors.append(f"{remote}: {git_error(result)}")
            failed += 1
            continue
        try:
            urls = [urlsplit(line) for line in result.stdout.splitlines()]
        except ValueError:
            errors.append(f"{remote}: Invalid push URL")
            failed += 1
            continue
        remotes.append((remote, urls))

    for remote, urls in sorted(remotes, key=lambda item: any(map(is_onion, item[1]))):
        proxy = None
        if any(map(is_onion, urls)):
            configured = git("config", "--get", f"remote.{remote}.proxy").stdout.strip()
            proxy = configured if configured.startswith("socks5h://") else TOR_PROXY

        candidates = [
            url for url in dict.fromkeys(urls)
            if url.scheme in {"http", "https"} and url.hostname
            and len(url.path.strip("/").split("/")) >= 2
            and probe(url, proxy)
        ]
        result = push(remote, proxy, args.force)
        creation_errors = []
        if result.returncode and candidates and (
            MISSING.search(result.stderr) or AUTH_REQUIRED.search(result.stderr)
        ):
            for url in candidates:
                try:
                    create_repo(url, proxy)
                except (RuntimeError, OSError, ValueError) as exc:
                    message = str(exc) if isinstance(exc, RuntimeError) else "Cannot read credentials"
                    creation_errors.append(f"{remote} ({url.hostname}): {message}")
                else:
                    created += 1
                    print(f"Created repository on {url.hostname}", flush=True)
            # Another process may have created the repository in the meantime.
            if len(creation_errors) < len(candidates) or any(
                error.endswith(("HTTP 409", "HTTP 422")) for error in creation_errors
            ):
                result = push(remote, proxy, args.force)

        if result.returncode:
            failed += 1
            errors.extend(creation_errors)
            errors.append(f"{remote}: {git_error(result)}")
        else:
            pushed += 1

    print(f"\nSummary — {pushed} pushed, {created} created, {skipped} skipped, {failed} failed")
    if errors:
        print("Errors")
        for error in errors:
            print(f"  - {error}")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
