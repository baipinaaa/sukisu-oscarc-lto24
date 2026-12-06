#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
改造 build-sukisu-lto24.yml:
  1) job 级 permissions: contents: write (发 release 需要)
  2) 内核配置新增 CONFIG_NETFILTER_NETLINK_GLUE_CT=y (AD_Killer_By_NFQUEUE 需要)
  3) 验证 grep 增加 GLUE_CT
  4) 末尾「上传产物」(upload-artifact) 整块替换为 7z 最大压缩 + 发正式版 Release
本文件是 CRLF, 全程用 bytes 操作保持 CRLF。
"""
import io
import os
import sys

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                 ".github", "workflows", "build-sukisu-lto24.yml")
P = os.path.normpath(P)

raw = open(P, "rb").read()
orig_len = len(raw)

# --- 前置断言: CRLF 文件 ---
crlf = raw.count(b"\r\n")
lf = raw.count(b"\n")
assert crlf == lf, f"not CRLF: crlf={crlf} lf={lf}"


def sub1(old: bytes, new: bytes, why: str) -> None:
    global raw
    n = raw.count(old)
    assert n == 1, f"[{why}] needle count={n} (expected 1): {old[:120]!r}"
    raw = raw.replace(old, new, 1)
    print(f"  OK  {why}")


# ============ 1. job 级 permissions ============
sub1(
    b"    runs-on: ubuntu-22.04\r\n",
    b"    runs-on: ubuntu-22.04\r\n"
    b"    # \xe5\x8f\x91\xe6\xad\xa3\xe5\xbc\x8f\xe7\x89\x88 Release \xe9\x9c\x80\xe8\xa6\x81\xe5\x86\x99\xe6\x9d\x83\xe9\x99\x90\r\n"
    b"    permissions:\r\n"
    b"      contents: write\r\n",
    "job permissions: contents: write",
)

# ============ 2. 配置内核: 新增 GLUE_CT ============
sub1(
    b"          ./scripts/config -e REKERNEL\r\n",
    b"          ./scripts/config -e REKERNEL\r\n"
    b"          # NFQUEUE/NLOG \xe6\x90\xba\xe5\xb8\xa6 conntrack \xe5\x85\x83\xe6\x95\xb0\xe6\x8d\xae (CONFIG_NETFILTER_NETLINK_GLUE_CT):\r\n"
    b"          #   AD_Killer_By_NFQUEUE \xe7\xad\x89\xe7\x94\xa8\xe6\x88\xb7\xe6\x80\x81\xe5\x8e\xbb\xe5\xb9\xbf\xe5\x91\x8a\xe6\xa8\xa1\xe5\x9d\x97\xe9\x9c\x80\xe8\xa6\x81\r\n"
    b"          #   \xe5\xae\x83\xe6\x8b\xbf\xe5\x88\xb0 NFQA_CT \xe5\xb1\x9e\xe6\x80\xa7\xe6\x89\x8d\xe8\x83\xbd\xe5\x81\x9a TCP DNS \xe9\x98\xbb\xe6\x96\xad / TLS-HTTP \xe5\x88\x86\xe7\xb1\xbb;\r\n"
    b"          #   \xe4\xb8\x8d\xe5\xbc\x80\xe5\x88\x99\xe5\xae\x83\xe9\x99\x8d\xe7\xba\xa7\xe4\xb8\xba\xe7\x8b\xac\xe7\xab\x8b CTNETLINK socket \xe6\x89\x93 mark (\xe5\x8a\x9f\xe8\x83\xbd\xe5\x8f\xaf\xe7\x94\xa8, \xe6\xaf\x8f\xe5\x8c\x85\xe5\xa4\x9a\xe4\xb8\x80\xe6\xac\xa1 syscall)\xe3\x80\x82\r\n"
    b"          #   \xe4\xbe\x9d\xe8\xb5\x96: NETFILTER_NETLINK_QUEUE=y && NF_CT_NETLINK=y (\xe4\xb8\xa4\xe9\xa1\xb9\xe5\x9d\x87\xe5\xb7\xb2\xe5\xbc\x80)\r\n"
    b"          ./scripts/config -e NETFILTER_NETLINK_GLUE_CT\r\n",
    "config: -e NETFILTER_NETLINK_GLUE_CT",
)

# ============ 3. 验证 grep 增加 GLUE_CT ============
sub1(
    b'          grep -E "CONFIG_KSU|CONFIG_KALLSYMS|CONFIG_KSU_SUSFS|CONFIG_REKERNEL|CONFIG_LOCALVERSION|CONFIG_DEBUG_FS|CONFIG_PAGE_OWNER|CONFIG_MODVERSIONS" .config \\\r\n',
    b'          grep -E "CONFIG_KSU|CONFIG_KALLSYMS|CONFIG_KSU_SUSFS|CONFIG_REKERNEL|CONFIG_LOCALVERSION|CONFIG_DEBUG_FS|CONFIG_PAGE_OWNER|CONFIG_MODVERSIONS|CONFIG_NETFILTER_NETLINK_GLUE_CT" .config \\\r\n',
    "verify grep += GLUE_CT",
)

# ============ 4. 上传产物 -> 7z + Release ============
marker = b"      - name: "
idx = raw.rfind(marker)
assert idx > 0, "last step marker not found"
tail = raw[idx:]
assert b"upload-artifact@v4" in tail, "last step is not the upload-artifact step"

NEW_TAIL = b"""      # ============ 7. 7z \xe6\x9c\x80\xe5\xa4\xa7\xe5\x8e\x8b\xe7\xbc\xa9 + \xe5\x8f\x91\xe6\xad\xa3\xe5\xbc\x8f\xe7\x89\x88 Release ============
      - name: \xe5\xae\x89\xe8\xa3\x85 7z
        run: |
          sudo apt-get update -qq
          sudo apt-get install -y -qq p7zip-full
          7z | head -3

      - name: 7z \xe6\x9c\x80\xe5\xa4\xa7\xe5\x8e\x8b\xe7\xbc\xa9\xe4\xba\xa7\xe7\x89\xa9
        id: pack
        run: |
          set -e
          LOS_DATE="${{ steps.losresolve.outputs.LOS_DATE }}"
          ASSET="oscarc-sukisu-lto24-${LOS_DATE}-new_boot.7z"
          echo "=== \xe5\x8e\x8b\xe7\xbc\xa9\xe5\x89\x8d ==="
          ls -la new_boot.img SHA256SUMS.txt
          # -mx=9 \xe6\x9c\x80\xe5\xa4\xa7\xe5\x8e\x8b\xe7\xbc\xa9; -m0=lzma2 + -mfb=273 + -md=128m \xe4\xb8\xba\xe6\x9e\x81\xe9\x99\x90\xe5\x8f\x82\xe6\x95\xb0\xe7\xbb\x84\xe5\x90\x88
          # boot.img \xe5\x89\x8d ~45MB \xe6\x98\xaf kernel+ramdisk, \xe5\x90\x8e ~115MB \xe6\x98\xaf\xe9\x9b\xb6\xe5\xa1\xab\xe5\x85\x85, lzma2 \xe5\xaf\xb9\xe9\x9b\xb6\xe5\xa1\xab\xe5\x85\x85\xe5\x87\xa0\xe4\xb9\x8e\xe9\x9b\xb6\xe6\x88\x90\xe6\x9c\xac
          7z a -t7z -m0=lzma2 -mx=9 -mfb=273 -md=128m -ms=on -mmt=on \\
            "$ASSET" new_boot.img SHA256SUMS.txt | tail -22
          echo "=== \xe5\x8e\x8b\xe7\xbc\xa9\xe5\x90\x8e ==="
          ls -la "$ASSET"
          python3 -c "import os;a=os.path.getsize('new_boot.img');b=os.path.getsize('$ASSET');print(f'\xe5\x8e\x8b\xe7\xbc\xa9\xe7\x8e\x87: {a/1048576:.1f}MB -> {b/1048576:.1f}MB ({b/a*100:.1f}%)')"
          sha256sum "$ASSET" > "${ASSET}.sha256"
          cat "${ASSET}.sha256"
          echo "ASSET=$ASSET" >> "$GITHUB_OUTPUT"
          echo "ASSET_SHA=$(cut -d' ' -f1 "${ASSET}.sha256")" >> "$GITHUB_OUTPUT"

      - name: \xe5\x8f\x91\xe5\xb8\x83\xe6\xad\xa3\xe5\xbc\x8f\xe7\x89\x88 Release
        if: success()
        env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        run: |
          set -e
          LOS_DATE="${{ steps.losresolve.outputs.LOS_DATE }}"
          ASSET="${{ steps.pack.outputs.ASSET }}"
          ASSET_SHA="${{ steps.pack.outputs.ASSET_SHA }}"
          TAG="kernel-${LOS_DATE}-r${GITHUB_RUN_NUMBER}"
          VERMAGIC="$(grep -m1 '^CONFIG_LOCALVERSION=' kernel/.config | sed 's/^CONFIG_LOCALVERSION="//;s/"$//')"
          # \xe9\x87\x8d\xe8\xb7\x91\xe5\x90\x8c\xe4\xb8\x80\xe4\xb8\xaa run \xe6\x97\xb6 run_number \xe4\xb8\x8d\xe5\x8f\x98, \xe5\x85\x88\xe6\xb8\x85\xe6\x8e\x89\xe6\x97\xa7 tag/release \xe9\x81\xbf\xe5\x85\x8d create \xe6\x8a\xa5\xe9\x94\x99
          gh release delete "$TAG" --yes --cleanup-tag 2>/dev/null || true
          {
            printf '%s\\n' "## oscarc SukiSU LTO24 \xe5\x86\x85\xe6\xa0\xb8 (LineageOS 24.0)"
            printf '%s\\n' ""
            printf '%s\\n' "- \xe4\xb8\x8a\xe6\xb8\xb8\xe5\x86\x85\xe6\xa0\xb8 commit: \\`22bfaae83596ffb4984c3b6faa43c26f15e03059\\` (20261110 nightly \xe8\xb5\xb7)"
            printf '%s\\n' "- vermagic: \\`5.4.302-qgki-g22bfaae83596\\`"
            printf '%s\\n' "- BakaSU(\xe5\x8e\x9f ReSukiSU): \\`${{ github.event.inputs.resukisu_ref }}\\`"
            printf '%s\\n' "- \xe8\x87\xaa\xe5\xae\x9a\xe4\xb9\x89 LOCALVERSION: \\`${VERMAGIC}\\`"
            printf '%s\\n' "- CFI: \\`${{ github.event.inputs.enable_cfi }}\\`"
            printf '%s\\n' ""
            printf '%s\\n' "### \xe6\x9c\xac\xe7\x89\x88\xe9\x85\x8d\xe7\xbd\xae\xe5\x8f\x98\xe6\x9b\xb4"
            printf '%s\\n' "- **\xe6\x96\xb0\xe5\xa2\x9e \\`CONFIG_NETFILTER_NETLINK_GLUE_CT=y\\`** \xe2\x80\x94\xe2\x80\x94 NFQUEUE \xe5\x8f\xaf\xe6\x90\xba\xe5\xb8\xa6 conntrack \xe5\x85\x83\xe6\x95\xb0\xe6\x8d\xae,"
            printf '%s\\n' "  AD_Killer_By_NFQUEUE \xe7\xad\x89\xe7\x94\xa8\xe6\x88\xb7\xe6\x80\x81\xe5\x8e\xbb\xe5\xb9\xbf\xe5\x91\x8a\xe6\xa8\xa1\xe5\x9d\x97\xe4\xb8\x8d\xe5\x86\x8d\xe9\x99\x8d\xe7\xba\xa7\xe8\xb5\xb0\xe7\x8b\xac\xe7\xab\x8b CTNETLINK socket\xe3\x80\x82"
            printf '%s\\n' ""
            printf '%s\\n' "### \xe5\x88\xb7\xe5\x85\xa5"
            printf '%s\\n' '```'
            printf '%s\\n' "7z x ${ASSET}"
            printf '%s\\n' "adb reboot bootloader"
            printf '%s\\n' "fastboot flash boot new_boot.img"
            printf '%s\\n' '```'
            printf '%s\\n' ""
            printf '%s\\n' "### \xe6\xa0\xa1\xe9\xaa\x8c"
            printf '%s\\n' "- \xe5\x8e\x8b\xe7\xbc\xa9\xe5\x8c\x85 sha256: \\`${ASSET_SHA}\\`"
            printf '%s\\n' "- \xe5\x8c\x85\xe5\x86\x85 \\`SHA256SUMS.txt\\` \xe4\xb8\xba new_boot.img \xe7\x9a\x84 sha256"
            printf '%s\\n' "- boot.img \xe5\xb7\xb2\xe5\xa1\xab\xe5\x85\x85\xe5\x88\xb0 160MB \xe5\x88\x86\xe5\x8c\xba\xe5\xae\x8c\xe6\x95\xb4\xe5\xa4\xa7\xe5\xb0\x8f, header_version=3"
          } > /tmp/notes.md
          echo "----- release notes -----"
          cat /tmp/notes.md
          gh release create "$TAG" "$ASSET" "${ASSET}.sha256" \\
            --title "oscarc \xe5\x86\x85\xe6\xa0\xb8 ${LOS_DATE} (run ${GITHUB_RUN_NUMBER})" \\
            --notes-file /tmp/notes.md \\
            --latest
          echo "\xe5\xb7\xb2\xe5\x8f\x91\xe5\xb8\x83: https://github.com/${{ github.repository }}/releases/tag/$TAG"
"""

# NEW_TAIL 用 \n 书写(便于编辑), 此处统一转为 CRLF, 保持整个文件一致
NEW_TAIL = NEW_TAIL.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
raw = raw[:idx] + NEW_TAIL
print(f"  OK  upload-artifact -> 7z + Release (tail {len(tail)}B -> {len(NEW_TAIL)}B)")

open(P, "wb").write(raw)
assert raw.count(b"\r\n") == raw.count(b"\n"), "CRLF mismatch after edit!"
print(f"\n写入完成: {P}  {orig_len}B -> {len(raw)}B  (CRLF {raw.count(b'\r\n')} / LF {raw.count(b'\n')})")

# ============ 验证 ============
import yaml
d = yaml.safe_load(open(P, "r", encoding="utf-8").read())
job = d["jobs"]["build"]
print(f"\n=== YAML OK: jobs={list(d['jobs'])} steps={len(job['steps'])} ===")
print("permissions:", job.get("permissions"))
names = [s.get("name", "?") for s in job["steps"]]
print("最后 4 个 step:", names[-4:])
