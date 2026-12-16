#!/bin/sh
set -eu

umask 077

SESSION_FILE=/app/data/.session_secret
DEVICE_FILE=/app/data/device_token

if [ -z "${SESSION_SECRET:-}" ]; then
    if [ -s "$SESSION_FILE" ]; then
        SESSION_SECRET=$(cat "$SESSION_FILE")
    else
        SESSION_SECRET=$(python -c 'import secrets; print(secrets.token_urlsafe(32))')
        printf '%s\n' "$SESSION_SECRET" > "$SESSION_FILE"
    fi
fi

if [ -z "${DEVICE_TOKEN:-}" ]; then
    if [ -s "$DEVICE_FILE" ]; then
        DEVICE_TOKEN=$(cat "$DEVICE_FILE")
    else
        DEVICE_TOKEN=$(python -c 'import secrets; print(secrets.token_urlsafe(32))')
        printf '%s\n' "$DEVICE_TOKEN" > "$DEVICE_FILE"
    fi
fi

export SESSION_SECRET DEVICE_TOKEN
exec "$@"
