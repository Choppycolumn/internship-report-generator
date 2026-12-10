#!/bin/sh
cd "$(dirname "$0")" || exit 1

if [ ! -x .venv/bin/python ]; then
  echo "ERROR: Python virtual environment was not found."
  echo "Run the installation commands in README.md first."
  exit 1
fi

exec .venv/bin/python launch_daily_review.py
