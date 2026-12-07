#!/usr/bin/env python3

import subprocess


def main():
    remotes = subprocess.run(
        ["git", "remote", "show"], stdout=subprocess.PIPE, text=True
    ).stdout.splitlines()

    # Push to clearnet remotes first, preserving Git's order within each group.
    onion_status = 0
    for remote in sorted(remotes, key=lambda name: name.endswith(".onion")):
        if remote == "upstream": continue
        print(f"> git push {remote}", flush=True)
        result = subprocess.run(["git", "push", remote, "--force"])
        # The Bash script returned the status of its final (.onion) loop.
        if remote.endswith(".onion"):
            onion_status = result.returncode
    return onion_status


if __name__ == "__main__":
    raise SystemExit(main())
