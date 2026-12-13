#!/bin/bash
set -e
dir="$(cd "$(dirname "$0")" && pwd)"
cd "$dir"
rm -rf .git .github .gitignore build client dev.py server/run.py server/.env.example
chmod +x "$dir/devops/deploy.sh"
"$dir/devops/deploy.sh"
chmod +x "$dir/devops/mem.sh"
"$dir/devops/mem.sh"