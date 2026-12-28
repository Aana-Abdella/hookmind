#!/bin/bash
# docker-start.sh — alias for start-docker.sh; kept for backwards compatibility
exec "$(dirname "$0")/start-docker.sh" "$@"
