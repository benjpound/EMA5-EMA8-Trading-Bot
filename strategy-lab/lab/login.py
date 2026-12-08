"""Sign Claude Code in to your Claude subscription, so the desk can debate. Run: python -m lab.login
start-lab.bat runs this for you when the sign-in has expired."""
import os
import subprocess
import sys

from . import llm


def main():
    exe = llm.find_claude()
    if not exe:
        print("Could not find the Claude Code program (claude.exe). Install Claude Code, then try again.")
        return 2
    if os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
        print("Note: CLAUDE_CODE_OAUTH_TOKEN is set on this PC, and it is used before a normal sign-in.\n"
              "If it is old, remove it in PowerShell with:\n"
              "  [Environment]::SetEnvironmentVariable('CLAUDE_CODE_OAUTH_TOKEN', $null, 'User')\n"
              "then close this window and start again.\n")
    print(f"Claude Code: {exe}\n")
    print("Signing in with your Claude subscription. A browser window opens:")
    print("sign in with your Claude account, approve, then come back to this window.\n")
    r = subprocess.run([exe, "auth", "login", "--claudeai"])
    if r.returncode != 0:
        print(f"\nSign-in did not finish (exit {r.returncode}). Close this window and double-click start-lab.bat to try again.")
        return 1
    print("\nChecking the sign-in with one short test message...")
    try:
        llm.make_cli_chat("haiku")("Answer with JSON only.", 'Return exactly {"ok": true}')
    except llm.LimitReached as e:
        print(f"Signed in, but the usage limit is reached right now ({str(e)[:120]}). Debates resume when it resets.")
        return 0
    except Exception as e:
        print(f"The test message still failed:\n  {str(e)[:300]}")
        return 1
    print("Signed in. The desk can debate again.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
