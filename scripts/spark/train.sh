#!/usr/bin/env bash
# Start one SmolVLA worker per prepared host. See docs/training.md.
set -euo pipefail
job=${1:?Pass a new run name}
port=${MASTER_PORT:-29500}
batch=${GLOBAL_BATCH:-64}
steps=${STEPS:-20000}
master=${MASTER_ADDR:-${NODES%%,*}}
IFS=, read -r -a nodes <<< "${NODES:?Set NODES to comma-separated host names}"
world=${#nodes[@]}
[[ $job =~ ^[[:alnum:]][[:alnum:]_-]*$ && $master =~ ^[[:alnum:]][[:alnum:].-]*$ ]]
for value in "$port" "$steps" "$batch"; do
    [[ $value =~ ^[1-9][0-9]*$ ]] || exit 2
done
if ((port > 65535 || batch % world != 0)); then
    echo "Use a valid port and a global batch divisible by the node count" >&2
    exit 2
fi
[[ $NODES != *, && $(printf '%s\n' "${nodes[@]}" | sort -u | wc -l) -eq $world ]]
for node in "${nodes[@]}"; do
    [[ $node =~ ^[[:alnum:]][[:alnum:].-]*$ ]] || exit 2
done

# Each remote command checks the reserved GPU. Compare the verified input
# manifests on all nodes before starting any detached sessions.
digest=
for node in "${nodes[@]}"; do
    hash=$(sshb "$node" "cd EmbodiedOSWorld && bash scripts/spark/worker.sh check $job")
    [[ $hash =~ ^[0-9a-f]{64}$ && $hash == "${digest:-$hash}" ]] || {
        echo "Missing or inconsistent training inputs on $node" >&2
        exit 1
    }
    digest=$hash
done
for rank in "${!nodes[@]}"; do
    node=${nodes[$rank]}
    sshb "$node" "cd EmbodiedOSWorld && bash scripts/spark/worker.sh start $job $world $rank $master $port $((batch/world)) $steps"
    echo "Started $job on $node (rank $rank)"
done
