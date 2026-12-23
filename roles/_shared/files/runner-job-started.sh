#!/usr/bin/env bash
# The runner starts this before every job; a non-zero exit would stop the job.
# GitHub then prints *** for the store's host in every later step's log.
[ -z "${OPENBAO_ADDR:-}" ] || echo "::add-mask::${OPENBAO_ADDR#*://}"
exit 0
