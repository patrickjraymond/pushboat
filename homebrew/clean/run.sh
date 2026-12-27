#!/bin/sh
# Installs Pushboat on a Mac that has nothing, the way a stranger does, and tries what a stranger does first.
#   sh homebrew/clean/run.sh     the report is in clean-results/report.txt
# It changes the Mac: it installs Homebrew if needed and removes gh and Python first. So it runs on a virtual Mac only.
cd "$(dirname "$0")/../.." || exit 1
[ -f homebrew/clean/run.sh ] || exit 1
ROOT=$PWD
OUT=$PWD/clean-results
LOG=$OUT/log.txt
REPORT=$OUT/report.txt
X=patrickjraymond/tap/pushboat
END="CLEAN MAC FINISHED"
say() { echo "$*" | tee -a "$REPORT"; }
pass() { say "PASS $*"; }
fail() { say "FAIL $*"; }
virtual() { [ "$(sysctl -n kern.hv_vmm_present 2>/dev/null)" = 1 ]; }

tap() { # tap <version>: a tap on this Mac, with the program packed as a release is
  ball=$OUT/pushboat-$1.tar.gz
  mkdir -p "$OUT/pack/pushboat-$1"
  tar -cf - pushboat docs assets pyproject.toml LICENSE | tar -xf - -C "$OUT/pack/pushboat-$1"
  sed -i '' "s/^VERSION = .*/VERSION = \"$1\"/" "$OUT/pack/pushboat-$1/pushboat/__init__.py"
  tar -czf "$ball" -C "$OUT/pack" "pushboat-$1"
  taps=$(brew --repository)/Library/Taps/patrickjraymond/homebrew-tap
  [ -d "$taps" ] || brew tap-new --no-git patrickjraymond/tap
  mkdir -p "$taps/Formula"
  sed -e "s|@URL@|file://$ball|" -e "s|@SHA@|$(shasum -a 256 "$ball" | cut -d' ' -f1)|" -e "s|@VERSION@|$1|" homebrew/pushboat.rb > "$taps/Formula/pushboat.rb"
}

everything() {
  rm -rf ./clean-results; mkdir -p "$OUT"
  virtual || { say "ERROR this is not a virtual Mac, so nothing was changed"; say "$END"; exit 1; }
  export PUSHBOAT_OPEN=/usr/bin/true HOMEBREW_NO_ENV_HINTS=1 HOMEBREW_NO_ANALYTICS=1
  PATH=/usr/bin:/bin:/usr/sbin:/sbin
  BREW=
  say "MAC macOS $(sw_vers -productVersion), $(sysctl -n machdep.cpu.brand_string), $(( $(sysctl -n hw.memsize) / 1073741824 )) GB, commit $(git rev-parse --short HEAD)"
  say "MAC on screen: $(launchctl print "gui/$(id -u)" > /dev/null 2>&1 && echo yes || echo no), developer tools: $(xcode-select -p 2>/dev/null || echo none)"
  for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x $b ] && BREW=$b && break; done
  if [ -n "$BREW" ]; then
    say "MAC Homebrew was here already: $($BREW --version | head -1), $($BREW list --formula | wc -l | tr -d ' ') formulae"
  else
    say "MAC no Homebrew, installing it"
    NONINTERACTIVE=1 /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x $b ] && BREW=$b && break; done
    [ -n "$BREW" ] || { fail "Homebrew could not be installed here"; say "$END"; exit 1; }
  fi
  eval "$($BREW shellenv sh)"
  brew update --quiet
  for f in gh python@3.14; do
    brew list --versions $f > /dev/null 2>&1 || continue
    say "MAC removed $(brew list --versions $f), so that the install must bring it"
    brew uninstall --ignore-dependencies --force $f
  done
  command -v gh > /dev/null && say "MAC another gh is at $(command -v gh)"
  [ -x "$HOME/.local/bin/claude" ] && say "MAC Claude Code was here already"

  tap 0.1.0
  brew install --dry-run $X < /dev/null > "$OUT/untrusted.txt" 2>&1
  if grep -q "untrusted tap" "$OUT/untrusted.txt"; then pass "Homebrew asks for trust first"; else fail "Homebrew did not ask for trust: $(tail -1 "$OUT/untrusted.txt")"; fi
  brew list --formula | sort > "$OUT/before.txt"
  mine=$(readlink "$(brew --prefix)/bin/python3" 2>/dev/null || echo none)
  began=$(date +%s)
  if brew install $X && pushboat setup; then
    pass "the one line: installed and set up in $(( $(date +%s) - began )) seconds"
  else
    fail "the one line did not end well"
  fi
  brew list --formula | sort > "$OUT/after.txt"
  say "MAC it brought: $(comm -13 "$OUT/before.txt" "$OUT/after.txt" | tr '\n' ' ')"
  now=$(readlink "$(brew --prefix)/bin/python3" 2>/dev/null || echo none)
  if [ "$now" = "$mine" ]; then pass "python3 is still what it was: $mine"; else fail "python3 was $mine and is $now"; fi
  if [ "$(pushboat --version)" = 0.1.0 ]; then pass "pushboat --version"; else fail "pushboat --version said $(pushboat --version 2>&1)"; fi
  if brew test $X; then pass "Homebrew's own test of it"; else fail "Homebrew's own test of it"; fi
  PY=$(brew --prefix python@3.14)/bin/python3.14
  "$PY" homebrew/clean/check.py >> "$REPORT" 2>> "$LOG" || fail "the checks stopped early"

  tap 0.1.1
  if pushboat stop && brew upgrade $X && pushboat setup && [ "$(pushboat --version)" = 0.1.1 ]; then pass "the update steps"; else fail "the update steps, now at $(pushboat --version 2>&1)"; fi
  "$PY" homebrew/clean/check.py answers >> "$REPORT" 2>> "$LOG" || fail "the page after the update"

  pushboat stop --now
  brew uninstall $X
  rm -f "$HOME/Library/LaunchAgents/io.github.patrickjraymond.pushboat.plist"
  hash -r  # else the shell still finds what it ran before
  if command -v pushboat > /dev/null; then fail "the command is left after it was removed"; else pass "the command is removed"; fi
  if launchctl list | grep -q pushboat; then fail "its background job is left"; else pass "its background job is gone"; fi
  say "$END: $(grep -c ^PASS "$REPORT") passed, $(grep -c ^FAIL "$REPORT") failed"
}

[ "${CI:-}" = true ] || { echo "This removes gh and Python. It runs only in the job on GitHub."; exit 1; }
everything
! grep -q -e ^FAIL -e ^ERROR "$REPORT"
