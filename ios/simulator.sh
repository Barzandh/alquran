#!/bin/bash
set -euo pipefail
device=$(xcrun simctl list devices available -j | python3 -c 'import sys,json; print(next(d["udid"] for k,v in json.load(sys.stdin)["devices"].items() if "iOS" in k for d in v if "iPhone" in d["name"]))')
xcrun simctl bootstatus "$device" -b
app=com.barzandh.alquran.travel
xcrun simctl install "$device" "$1"
xcrun simctl launch "$device" "$app" -ReaderSmokeTest
data=$(xcrun simctl get_app_container "$device" "$app" data)
for round in {1..100}; do
  if [[ -f "$data/Documents/check.txt" ]]; then
    cat "$data/Documents/check.txt"; echo
    grep -q '^PASS' "$data/Documents/check.txt"
    exit
  fi
  sleep 1
done
echo 'Simulator did not finish the reader check'
xcrun simctl spawn "$device" log show --last 60s --predicate 'process == "AlQuran"' | tail -40
exit 1
