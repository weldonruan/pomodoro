#!/bin/zsh
cd "$(dirname "$0")"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:$PATH"
exec python3 pomodoro.py
