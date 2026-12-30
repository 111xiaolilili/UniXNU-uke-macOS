#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate signed `userland_updates` entries and update ota-changelog.json.

Reads the built artifacts in --dist, uploads are expected to be published at
GitHub release URLs, writes each file's SHA-256 + Ed25519 signature into
ota-changelog.json, then signs the changelog itself.

Usage (in CI, after building dist/):
  python3 scripts/publish-userland-ota.py --dist dist --tag userland-v1 \
      --repo owner/repo --key-env OTA_SIGNING_KEY
"""
import argparse
import importlib.util
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SIGN_OTA = Path(__file__).resolve().parent / "sign-ota.py"


def load_sign_ota():
    spec = importlib.util.spec_from_file_location("sign_ota", SIGN_OTA)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# asset filename, id, display name, install path, mode, restart_service, trustcache, category
PACKAGES = [
    ("com.uke.rotationsync.plist", "rotation-plist", "旋转守护配置 (com.uke.rotationsync)",
     "/Library/LaunchDaemons/com.uke.rotationsync.plist", "0644", "", False, "rotation"),
    ("uke-rotationsync", "rotation-bin", "四向自动旋转 (uke-rotationsync)",
     "/usr/local/bin/uke-rotationsync", "0755", "system/com.uke.rotationsync", False, "rotation"),
    ("com.uke.sep-sync.plist", "sep-sync-plist", "SEP 同步守护配置 (com.uke.sep-sync)",
     "/Library/LaunchDaemons/com.uke.sep-sync.plist", "0644", "", False, "sep"),
    ("uke-sep-tool", "sep-sync-bin", "MinimalAppleSEP 密码同步 (uke-sep-tool)",
     "/usr/local/bin/uke-sep-tool", "0755", "system/com.uke.sep-sync", False, "sep"),
    ("uke-linux", "gunyah-linux", "Gunyah Linux 启动脚本 (uke-linux)",
     "/usr/local/bin/uke-linux", "0755", "", False, "gunyah"),
    ("uke-vmm", "gunyah-vmm", "Gunyah EL2 VMM (uke-vmm)",
     "/usr/local/bin/uke-vmm", "0755", "", False, "gunyah"),
    ("uke-island-setup", "dynamic-island-setup", "灵动岛自补丁工具 (uke-island-setup)",
     "/private/var/ngpu/npu/bin/uke-island-setup", "0755", "", False, "npu"),
    ("uke-bind-mount", "dynamic-island-bind-mount", "灵动岛 bindfs 挂载器 (uke-bind-mount)",
     "/private/var/ngpu/npu/bin/uke-bind-mount", "0755", "", True, "npu"),
    ("org.unixnu.dynamic-island.plist", "dynamic-island-plist", "灵动岛守护配置 (org.unixnu.dynamic-island)",
     "/Library/LaunchDaemons/org.unixnu.dynamic-island.plist", "0644", "", False, "npu"),
]

EXTRA_NOTES = {
    "dynamic-island-bind-mount":
        "该二进制带 com.apple.private.bindfs-allow；Updater v0.4.6+ 会把它登记进 trustcache 并自动重包 vendor_boot（需重启生效）。",
    "rotation-bin": "首次通过 OTA 安装时 LaunchDaemon 需重启后加载；后续更新会直接 kickstart。",
    "sep-sync-bin": "首次通过 OTA 安装时 LaunchDaemon 需重启后加载；后续更新会直接 kickstart。",
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dist", default="dist")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "TongHuaQWQ/UniXNU-uke-macOS"))
    ap.add_argument("--changelog", default=str(ROOT / "ota-changelog.json"))
    ap.add_argument("--key-env", default="OTA_SIGNING_KEY")
    ap.add_argument("--key")
    args = ap.parse_args()

    sign_ota = load_sign_ota()
    if args.key:
        priv = sign_ota.load_private_key(args.key, None)
    else:
        priv = sign_ota.load_private_key(None, args.key_env)
    dist = Path(args.dist)
    changelog_path = Path(args.changelog)
    data = json.loads(changelog_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit("ota-changelog.json is not a JSON object")

    items = []
    asset_files = []
    for fname, item_id, name, install_path, mode, svc, trustcache, category in PACKAGES:
        path = dist / fname
        if not path.is_file():
            raise SystemExit(f"missing built asset: {path}")
        sha = sign_ota.sha256_file_hex(path)
        sig = sign_ota.format_sig(priv.sign(sign_ota.file_message(path)))
        url = f"https://github.com/{args.repo}/releases/download/{args.tag}/{fname}"
        item = {
            "id": item_id,
            "name": name,
            "version": args.tag,
            "kind": "file",
            "category": category,
            "url": url,
            "sha256": sha,
            "size_bytes": path.stat().st_size,
            "install_path": install_path,
            "mode": mode,
            "ed25519_sig": sig,
            "notes": (
                (EXTRA_NOTES.get(item_id, "") + " " if EXTRA_NOTES.get(item_id) else "")
                + "用户态组件 OTA（由发布流水线生成，SHA-256 + Ed25519 已签名）。"
            ).strip(),
        }
        if svc:
            item["restart_service"] = svc
        if trustcache:
            item["trustcache"] = True
            item["trustcache_component"] = "dynamic-island"
        items.append(item)
        asset_files.append(fname)

    data["userland_updates"] = items
    raw = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    changelog_path.write_bytes(raw)
    sig_path = changelog_path.with_name(changelog_path.name + ".sig")
    sig_str = sign_ota.format_sig(priv.sign(sign_ota.MANIFEST_DOMAIN + raw))
    sig_path.write_text(sig_str + "\n", encoding="utf-8")
    print(f"[ota] wrote {len(items)} userland_updates -> {changelog_path}")
    print(f"[ota] signed -> {sig_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
