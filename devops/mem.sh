#!/bin/bash
set -e
docker system prune -a -f
apt-get autoremove -y 2>/dev/null || true
apt-get clean 2>/dev/null || true
rm -rf /var/cache/apt/archives/* /var/cache/apt/*.bin /var/lib/apt/lists/*
journalctl --vacuum-time=1s 2>/dev/null || true
rm -rf "$HOME/.bash_history" "$HOME/.cache" "$HOME/.docker"
sudo sync && echo 3 | sudo tee /proc/sys/vm/drop_caches >/dev/null 2>&1 || true
df -h
free -h