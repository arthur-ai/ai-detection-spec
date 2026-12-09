#!/bin/bash
# PROBE ONLY, never merged: what OpenWorker, Capy and Qoder serve on Linux. Lists release
# assets and update feeds, installs a .deb or .rpm where one exists, unpacks a tarball to read
# its layout, and prints what osquery reads. Every line is also joined into ::warning
# annotations. Exits 1 on purpose: there is nothing to assert yet.
set -u
LOG=$(mktemp)
say() { echo "$*" | tee -a "$LOG"; }
emit() {
  local i=0 chunk
  while [ $i -lt 9 ]; do
    chunk=$(sed -n "$((i*40+1)),$((i*40+40))p" "$LOG" | cut -c1-320 | sed 's/%/%25/g' | awk 'BEGIN{ORS="%0A"} {print}')
    [ -n "$chunk" ] && echo "::warning title=probe Linux $(uname -m) part $((i+1))::$chunk"
    i=$((i+1))
  done
}
trap emit EXIT
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
arch=$(dpkg --print-architecture)
say "runner: $(. /etc/os-release; echo "$PRETTY_NAME") $(uname -m)"
WORK=$(mktemp -d)
ls -1 /usr/share/applications ~/.local/share/applications 2>/dev/null | sort > "$WORK/desk0"

# --- OpenWorker ------------------------------------------------------------------------------------
say "== OpenWorker releases"
curl -sSL --max-time 60 -o "$WORK/ow.json" "https://api.github.com/repos/andrewyng/openworker/releases?per_page=4"
python3 -I -c '
import json,sys
for r in json.load(open(sys.argv[1]))[:4]:
    print(r["tag_name"], r["published_at"][:10], "prerelease" if r["prerelease"] else "", " ".join(a["name"] for a in r["assets"])[:260])
' "$WORK/ow.json" 2>&1 | tee -a "$LOG"
say "latest: $(curl -sS -o /dev/null -w '%{redirect_url}' https://github.com/andrewyng/openworker/releases/latest)"
urls=$(python3 -I -c '
import json,sys
rs=[r for r in json.load(open(sys.argv[1])) if not r["prerelease"]]
for a in rs[0]["assets"]:
    n=a["name"].lower()
    if "linux" in n or n.endswith((".deb",".rpm",".appimage")): print(a["browser_download_url"])
' "$WORK/ow.json" 2>/dev/null)
say "linux assets: $(echo "$urls" | tr '\n' ' ')"
case "$arch" in amd64) want='x86_64|amd64|x64' ;; arm64) want='aarch64|arm64' ;; esac
for u in $(echo "$urls" | grep -E "$want"); do
  f="$WORK/$(basename "$u")"
  curl -sSL --retry 2 --max-time 900 -o "$f" "$u" || { say "download failed: $u"; continue; }
  say "-- $(basename "$u"): $(file -b "$f" | cut -c1-80), $(stat -c %s "$f") bytes"
  case "$f" in
    *.tar.gz|*.tgz) say "  contents: $(tar tzf "$f" | head -40 | tr '\n' ' ' | cut -c1-320)"
                    d=$(mktemp -d); tar xzf "$f" -C "$d"
                    say "  .desktop / install scripts: $(find "$d" \( -name '*.desktop' -o -name '*install*' -o -name 'README*' \) | sed "s|$d/||" | head -10 | tr '\n' ' ')"
                    for s in $(find "$d" -name '*install*.sh' | head -2); do say "  $(basename "$s") head: $(grep -v '^#' "$s" | grep -E 'HOME|/usr|\.local|desktop|bin' | head -12 | tr '\n' ' ' | cut -c1-320)"; done ;;
    *.deb) say "  Package: $(dpkg-deb -f "$f" Package) $(dpkg-deb -f "$f" Version)"
           sudo apt-get -qq install -y --no-install-recommends "$f" >/dev/null 2>&1 && say "  installed" ;;
    *.AppImage) say "  AppImage" ;;
  esac
done

# --- Capy -------------------------------------------------------------------------------------------
for y in latest-linux.yml latest-linux-arm64.yml latest.yml latest-mac.yml; do
  say "== capy $y: $(curl -sS --max-time 60 -w ' [%{http_code}]' "https://downloads.capy.ai/stable/$y" | tr '\n' ' ' | cut -c1-300)"
done
for y in latest-linux.yml latest-linux-arm64.yml; do
  for p in $(curl -sS --max-time 60 "https://downloads.capy.ai/stable/$y" | grep -E '^ *- url:|^path:' | sed 's/.*: *//'); do
    case "$p" in *.deb) ;; *) continue ;; esac
    case "$arch:$p" in amd64:*arm64*|arm64:*amd64*|arm64:*x64*) continue ;; esac
    f="$WORK/$p"; curl -sSL --retry 2 --max-time 900 -o "$f" "https://downloads.capy.ai/stable/$p" || continue
    say "-- capy $p: Package $(dpkg-deb -f "$f" Package) $(dpkg-deb -f "$f" Version)"
    say "   files: $(dpkg-deb -c "$f" | awk '{print $6}' | grep -E 'desktop$|/usr/bin/|^\./opt/[^/]*/$' | head -8 | tr '\n' ' ')"
    sudo apt-get -qq install -y --no-install-recommends "$f" >/dev/null 2>&1 && say "   installed" || say "   install failed"
  done
done

# --- Qoder ------------------------------------------------------------------------------------------
for u in https://qoder.com/download https://qoder.com/en/download https://qoder.com.cn/download; do
  curl -sSL -A "$UA" --max-time 60 -o "$WORK/q.html" "$u"
  say "== $u: $(grep -o -E 'https?://[^"'"'"' <>)\\]+\.(exe|msi|deb|rpm|AppImage|dmg|zip|tar\.gz)' "$WORK/q.html" | sort -u | head -12 | tr '\n' ' ' | cut -c1-320)"
  say "   other download hosts: $(grep -o -E 'https?://(download|static|update)[a-z0-9.-]*qoder[a-z.]*/[^"'"'"' <>)\\]{0,80}' "$WORK/q.html" | sort -u | head -6 | tr '\n' ' ' | cut -c1-300)"
done

# --- what landed --------------------------------------------------------------------------------
ls -1 /usr/share/applications ~/.local/share/applications 2>/dev/null | sort > "$WORK/desk1"
say "new .desktop: $(comm -13 "$WORK/desk0" "$WORK/desk1" | tr '\n' ' ')"
say "osquery deb: $(sudo osqueryi --json "select name, version from deb_packages where name like '%capy%' or name like '%openworker%' or name like '%qoder%';" 2>&1 | tr -d '\n ' | cut -c1-300)"
exit 1
