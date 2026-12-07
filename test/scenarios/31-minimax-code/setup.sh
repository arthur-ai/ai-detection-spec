#!/bin/zsh
# PROBE: MiniMax Code's curl installer on macOS; and where Dew and MiniMax's desktop app download from.
setopt nullglob
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
out=()
note() { out+=("$*"); echo "PROBE $*"; }
before=$(ls -1d ~/.*/ | tr '\n' ' ')
curl --retry 3 -fsSL https://filecdn.minimax.chat/public/install.sh -o /tmp/mm-install.sh && note "install.sh: $(wc -c </tmp/mm-install.sh) bytes; dests: $(grep -o -E '(HOME|~)/[A-Za-z0-9._/-]+' /tmp/mm-install.sh | sort -u | tr '\n' ' ')"
note "install: $(perl -e 'alarm 300; exec @ARGV' bash /tmp/mm-install.sh </dev/null 2>&1 | tail -6 | tr '\n' ' ' | cut -c1-600)"
note "new dirs: $(comm -13 <(echo $before | tr ' ' '\n' | sort) <(ls -1d ~/.*/ | sort) | tr '\n' ' ')"
note "tree: $(find ~/.minimax-code -maxdepth 3 2>&1 | head -25 | tr '\n' ' ')"
mc=$(ls ~/.minimax-code/bin/mcode ~/.local/bin/mcode 2>/dev/null | head -1)
note "mcode: $mc; ~/.local/bin: $(ls -1 ~/.local/bin 2>&1 | tr '\n' ' ')"
[ -n "$mc" ] && note "version: $(perl -e 'alarm 30; exec @ARGV' $mc --version </dev/null 2>&1 | head -2 | tr '\n' ' ')"
[ -n "$mc" ] && note "print: $(perl -e 'alarm 45; exec @ARGV' $mc -p 'say hi' </dev/null 2>&1 | tail -3 | tr '\n' ' ' | cut -c1-300)"
note "dirs after run: $(comm -13 <(echo $before | tr ' ' '\n' | sort) <(ls -1d ~/.*/ | sort) | tr '\n' ' ')"
for u in https://agent.minimax.io/download https://dew.so https://dew.app https://dew.ai https://usedew.com https://trydew.com https://getdew.com https://dew.computer https://dewbrowser.com https://dew.browser https://joindew.com https://dew.inc https://www.dew.so; do
  r=$(curl -s -m 15 -L -o /tmp/p.html -w '%{http_code} %{url_effective}' "$u")
  t=$(perl -0ne 'print $1 if /<title>(.*?)<\/title>/s' /tmp/p.html 2>/dev/null | head -c 100)
  dl=$(grep -o -E 'https?://[^"'"'"' ]+\.(dmg|zip|exe|msi|pkg)' /tmp/p.html 2>/dev/null | sort -u | head -5 | tr '\n' ' ')
  note "url $u -> $r [$t] $dl"
done
note "brew cask search dew: $(brew search --cask dew 2>&1 | head -5 | tr '\n' ' ')"
echo "::warning title=probe 31 $(sw_vers -productVersion)::${(j:%0A:)out}"
exit 0
