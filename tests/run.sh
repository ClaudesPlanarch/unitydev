#!/usr/bin/env bash
# UnityDev Core checks: unit/integration tests, manifest validation, optional C# compile check.
set -u
cd "$(dirname "${BASH_SOURCE[0]}")/.."
status=0
echo "== unit and integration tests"
python3 -m unittest discover -s tests || status=1
if command -v claude >/dev/null 2>&1; then
  echo "== claude plugin validate --strict"
  claude plugin validate --strict plugins/unitydev | tail -1 || status=1
  claude plugin validate --strict . | tail -1 || status=1
else
  echo "== skipped manifest validation (claude CLI not found)"
fi
if command -v mcs >/dev/null 2>&1; then
  echo "== Editor bridge compile check (Mono mcs, C# 7, against tests/unity_api_stubs.cs)"
  out="$(mktemp -d)"
  if mcs -langversion:7 -target:library -define:UNITY_EDITOR -warnaserror+ -nowarn:67,649,169,414 \
       -out:"$out/bridge.dll" tests/unity_api_stubs.cs plugins/unitydev/integrations/editor-bridge/UnityDevBridge.cs; then
    echo "bridge compiles"
  else
    status=1
  fi
  rm -rf "$out"
else
  echo "== skipped C# compile check (mcs not installed)"
fi
exit $status
