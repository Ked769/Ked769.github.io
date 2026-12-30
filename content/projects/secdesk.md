---
title: secdesk
summary: A desktop app and command line tool for my daily security practice. Dashboard, search, local CVE labs and PoC boilerplate.
repo: https://github.com/Ked769/secdesk
tags: C++, Qt Quick, Omarchy
order: 1
---

# secdesk

A desktop app and command line tool for the daily practice repo, written in C++ with Qt Quick for Omarchy.

![secdesk showing a streak, today's three pieces and a 26-week heatmap](secdesk-screenshot.png)

The screenshot uses made-up entries.

## What it does

- **Today:** the streak, the state of today's CyLab, PortSwigger and PoC entries, a 26-week heatmap, totals and topics.
- **Search:** full-text search over the writeups and project pages.
- **Labs:** starts a throwaway Docker container for a public, already patched CVE. Ports are only ever published on `127.0.0.1`, the container gets memory, CPU and process limits, and a lab file has no way to ask for host networking, mounts or `--privileged`.
- **New PoC:** writes the README with the CVE and advisory link filled in, an `exploit.py` that refuses any non-local host and has a check-only mode, and a lab file. The facts about the bug stay as blanks, so the post step waits for them. A folder that already has work in it is never overwritten.

Everything in the window is also a command with `--json`, for example `secdesk stats`, `secdesk search ssrf` and `secdesk poc new CVE-2026-1234 --kind http`.

## How it's put together

The logic lives in a few small classes that the window and the commands share: `Repo` (entries, stats, search), `Lab` (lab files and the docker arguments) and `Poc` (boilerplate). The window is QML on top of one `Backend` object. It follows the Omarchy theme accent and Hyprland's corner rounding live.

## Testing

Unit tests cover the streak rules, search, lab validation and the PoC scaffolder, and the QML was driven offscreen to check the tabs and shortcuts. Starting a real container is still untested: docker refused the connection on the machine it was built on.
