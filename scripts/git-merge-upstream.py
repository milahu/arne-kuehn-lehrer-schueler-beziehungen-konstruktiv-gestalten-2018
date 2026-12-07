#!/usr/bin/env python3

import argparse
import subprocess
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root / "src"))

from epub_fxl_scanner.shared import load_config


def run_git(*args, check=True, capture_output=False):
    """Run a git command."""
    return subprocess.run(
        ["git", *args],
        check=check,
        capture_output=capture_output,
        text=True,
    )


def get_origin_url():
    """Get the configured origin URL, or an empty string if unavailable."""
    for remote in ("origin", "github.com"):
        result = run_git(
            "remote",
            "get-url",
            remote,
            check=False,
            capture_output=True,
        )
        if result.returncode == 0:
            return result.stdout.strip()

    return ""


def main():
    parser = argparse.ArgumentParser(
        description="Merge the upstream main branch into the current repository."
    )
    parser.add_argument(
        "-f",
        "--force",
        action="store_true",
        help="Allow running even if origin points to the upstream repository.",
    )
    args = parser.parse_args()

    config_path = Path("config.toml")
    if not config_path.is_file():
        config_path = repo_root / config_path
    config = load_config(config_path)
    upstream_repo_url = getattr(config, "upstream_repo_url", None)
    if not upstream_repo_url:
        raise SystemExit(f"Set upstream_repo_url in {config_path}.")

    origin_url = get_origin_url()

    r'''
    if origin_url == upstream_repo_url and not args.force:
        print(
            f"error: this is not a fork of {upstream_repo_url}",
            file=sys.stderr,
        )
        sys.exit(1)
    '''

    # Fetch upstream main.
    run_git("fetch", upstream_repo_url, "main:remotes/upstream/main")

    # Merge remotes/upstream/main.
    run_git(
        "merge",
        "remotes/upstream/main",
        "-m",
        f"merge the main branch of {upstream_repo_url}",
    )


if __name__ == "__main__":
    main()
