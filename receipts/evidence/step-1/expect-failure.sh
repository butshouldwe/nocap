#!/bin/sh
# Run a command that MUST fail (a gate rejecting its fixture); invert the
# status so the probe itself exits 0 only when the rejection happened.
"$@"
rc=$?
if [ "$rc" -eq 0 ]; then
    echo "expected a non-zero exit, got 0"
    exit 1
fi
echo "rejected as required: exit $rc"
