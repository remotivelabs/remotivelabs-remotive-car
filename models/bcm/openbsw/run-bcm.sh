#!/bin/bash
# Runs the BCM and restarts it after a UDS ECU Reset.
#
# OpenBSW's POSIX platform implements a hard reset by shutting the lifecycle down and exiting the
# process with status 0, so a reset on a real ECU corresponds to a restart of the process here.
# Any other exit status is a crash and ends the container, so that it does not go unnoticed.

set -u

pid=
stop() {
    if [ -n "$pid" ]; then
        kill -TERM "$pid" 2>/dev/null
        wait "$pid"
    fi
    exit 0
}
trap stop TERM INT

while true; do
    bcm &
    pid=$!
    wait "$pid"
    status=$?
    pid=
    if [ "$status" -ne 0 ]; then
        echo "run-bcm: bcm exited with status $status" >&2
        exit "$status"
    fi
    echo "run-bcm: bcm exited for reset, restarting"
done
