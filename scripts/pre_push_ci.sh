#!/usr/bin/env bash
# pre-push: run the full `make ci`, then put test-results/ back exactly as it was.
# make ci rewrites the tracked test-results/ and pre-commit fails a hook that modifies tracked
# files. Snapshot and restore so freshly regenerated, uncommitted results are never lost.
set -u
snap=$(mktemp -d)
cp -R test-results/. "$snap"/
make ci
rc=$?
rm -rf test-results
mkdir test-results
cp -R "$snap"/. test-results/
rm -rf "$snap"
exit $rc
