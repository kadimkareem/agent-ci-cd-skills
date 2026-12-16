#!/bin/bash
# Start the screening website with the project's Python (it has pyarrow), then open it in the browser.
# Run from any folder:  bash replication-package/data-collection/screening-tool/run.sh   (Ctrl+C to stop)

# Step 1: find this folder and the project's Python in .env at the repository root
HERE="$(cd "$(dirname "$0")" && pwd)"
PYTHON="$HERE/../../../.env/bin/python3"

# Step 2: open the page once the server answers (it takes a few seconds to load the skill texts)
(until curl -s -o /dev/null http://127.0.0.1:8765; do sleep 1; done; open http://127.0.0.1:8765) &

# Step 3: start the server; it saves every decision straight into the CSV files
"$PYTHON" "$HERE/server.py"
