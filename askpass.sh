#!/bin/sh
exec "$COPY_PYTHON" -B -c 'import sys; sys.path.insert(0, sys.argv[1]); import copy_from_car as c; print(c.login()[1])' "$(dirname "$0")"
