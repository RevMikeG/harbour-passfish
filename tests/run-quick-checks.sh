#!/bin/sh
set -eu
testdir="$(mktemp -d "${TMPDIR:-/tmp}/passfish-quick-tests.XXXXXX")"
trap 'rm -rf "$testdir"' EXIT HUP INT TERM
python3 -m unittest discover -s tests -p 'test_*.py'
c++ -std=c++11 -fPIC -Wall -Wextra -Werror -Wno-error=deprecated-copy \
    src/quickidentity.cpp tests/test_quickidentity.cpp \
    $(pkg-config --cflags --libs Qt5Core Qt5Network Qt5DBus) -o "$testdir/identity"
"$testdir/identity"
