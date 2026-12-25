say() { printf '\n## %s\n' "$*"; }
SAFE="--user $(id -u):$(id -g) --cap-drop ALL --security-opt no-new-privileges --pids-limit 512 --memory 4g --memory-swap 4g"
