# Dynamic Island (26C5035r)

On-demand Dynamic Island for Xiaomi Pad 7 (`uke`) macOS 27.3 (`26C5035r`).
The setup tool patches the **installed** `/System/Library/CoreServices/MenuBarAgent.app`
copy in volatile storage (no proprietary Apple binary is shipped), ad-hoc signs it,
and uses `uke-bind-mount` to bind-mount the staged patched app over the original.

## Build & install (on device, as root)

```sh
mkdir -p /private/var/ngpu/npu/bin /Library/LaunchDaemons
clang -O2 -Wall -Wextra /path/to/uke_island_setup.c -o /private/var/ngpu/npu/bin/uke-island-setup
codesign --force --sign - --timestamp=none --pagesize 16384 /private/var/ngpu/npu/bin/uke-island-setup

clang -O2 -Wall -Wextra -arch arm64 /path/to/uke_bind_mount.c -o /private/var/ngpu/npu/bin/uke-bind-mount
codesign --force --sign - --timestamp=none \
  --entitlements /path/to/uke-bind-mount.entitlements /private/var/ngpu/npu/bin/uke-bind-mount

install -m 644 -o root -g wheel /path/to/org.unixnu.dynamic-island.plist \
  /Library/LaunchDaemons/org.unixnu.dynamic-island.plist
launchctl bootout system/org.unixnu.dynamic-island 2>/dev/null || true
launchctl bootstrap system /Library/LaunchDaemons/org.unixnu.dynamic-island.plist
```

## Requirements

- Kernel with bindfs enabled and the `bindfs` path support patch applied.
- Exact 26C5035r `MenuBarAgent` binary (size 15,876,048 bytes). Other builds
  are rejected by the setup tool (`unsupported MenuBarAgent build`).
- `uke-island-setup` must run as root (the LaunchDaemon does this at boot).
- Disable: `touch /private/var/db/uke-dynamic-island-disabled` then
  `killall -9 MenuBarAgent`.
- Verify: `stat -f '%N %T' /System/Library/CoreServices/MenuBarAgent.app` shows
  `bindfs`.
