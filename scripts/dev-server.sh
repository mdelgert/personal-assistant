#!/usr/bin/env bash
# The backend with throwaway data, for `make dev` and browser tests.
# Never use it for staging or production. With PA_DEV_PASSWORD it asks for that password.
set -euo pipefail
port=$1
shift
PA_DATA_DIR=$(mktemp -d)
PA_PASSWORD_HASH=
[ -z "${PA_DEV_PASSWORD:-}" ] || PA_PASSWORD_HASH=$(python -c 'import os
from personal_assistant.auth import hash_password
print(hash_password(os.environ["PA_DEV_PASSWORD"]))')
export PA_DATA_DIR PA_PASSWORD_HASH
exec uvicorn --factory "${PA_DEV_APP:-personal_assistant.api:app}" --port "$port" "$@"
