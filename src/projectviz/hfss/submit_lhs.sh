#!/bin/bash -l
# Submit the LHS setups to Slurm as two job arrays:
#   solve   : solve_one.py,   many cores, MAX_SOLVES at a time
#   extract : extract_one.py, 1 core each, task N is queued as soon as solve task N finished ok (aftercorr)
# Edit the settings, then:  bash submit_lhs.sh

# ---------------------------------------------------------------- settings
FIRST=1
LAST=1000
SOLVE_CORES=4           # requested as tasks (AEDT counts Slurm tasks, not cpus-per-task)
SOLVE_MEM=32G           # check with: sacct -j <jobid> --format=JobID,MaxRSS,Elapsed
SOLVE_TIME=02:00:00
EXTRACT_MEM=10G
EXTRACT_TIME=02:00:00
MAX_SOLVES=10
ANSYS_MODULE="ansys/2025.R2"
# Cluster runs AlmaLinux 9, which AEDT does not officially list -> skip the OS check (ANS_IGNOREOS).
# AEDT on the cluster has no service pack: old-style gRPC start (PYAEDT_USE_PRE_GRPC_ARGS)
# and insecure mode (~/pyaedt_settings.yaml with  grpc: grpc_secure_mode: false)
AEDT_ENV="export AEDT_VERSION=2025.2 ANSYSEM_ROOT252=/ansys_inc/2025R2/v252/AnsysEM ANS_IGNOREOS=1 PYAEDT_USE_PRE_GRPC_ARGS=True"

REPO=$HOME/projectViz
PY=$REPO/.venv/bin/python
HFSS=$REPO/src/projectviz/hfss
SETUPS=$REPO/data/lhs_full.csv              # setups to solve (make with datasets/sampling.py)
# Storage (TUHH HPC): $HOME 20 GB quota -> only repo + result CSVs.
#   $WORK (/work) 5 TB, deleted after 2 months -> solved projects. Seen by all nodes.
#   $SCRATCH is local per node -> NOT usable here (solve and extract run on different nodes).
AEDT=$WORK/lhs/vhp_lhs_datacollection.aedt   # base project
WORK_DIR=$WORK/lhs/work                      # solved projects
RESULTS=$HOME/lhs/results                    # small CSVs, safe from the 2-month deletion
ARCHIVE=                                     # e.g. /fileserver/lhs ; empty = no copy, nothing deleted
# -------------------------------------------------------------------------

FOLDERS="--setups $SETUPS --work $WORK_DIR --results $RESULTS"
CLEANUP=""
if [ -n "$ARCHIVE" ]; then
    FOLDERS="$FOLDERS --archive $ARCHIVE"
    CLEANUP="--cleanup"
fi
mkdir -p "$WORK_DIR/logs" "$RESULTS"

# Slurm allows array indices only up to MaxArraySize-1 (999 here), so the arrays run 0..N-1
# and every task computes its setup number: setup = FIRST + index. Logs keep the setup number;
# Slurm's own output (only used if a job dies before Python starts) goes to logs/slurm/.
N=$((LAST - FIRST + 1))
SETUP_ID="ID=\$((SLURM_ARRAY_TASK_ID + $FIRST))"
mkdir -p "$WORK_DIR/logs/slurm"

solve_id=$(sbatch --parsable --job-name=lhs_solve --array=0-$((N - 1))%$MAX_SOLVES \
    --nodes=1 --ntasks=$SOLVE_CORES --cpus-per-task=1 --mem=$SOLVE_MEM --time=$SOLVE_TIME \
    --output="$WORK_DIR/logs/slurm/solve_%a.out" \
    --wrap="$SETUP_ID; exec > $WORK_DIR/logs/solve_\$ID.log 2>&1; . /etc/profile.d/module.sh; module load $ANSYS_MODULE; $AEDT_ENV; $PY $HFSS/solve_one.py \$ID $SOLVE_CORES --aedt $AEDT $FOLDERS")
echo "solve array: $solve_id  (setups $FIRST-$LAST = array 0-$((N - 1)))"

extract_id=$(sbatch --parsable --job-name=lhs_extract --array=0-$((N - 1)) \
    --dependency=aftercorr:$solve_id \
    --cpus-per-task=1 --mem=$EXTRACT_MEM --time=$EXTRACT_TIME \
    --output="$WORK_DIR/logs/slurm/extract_%a.out" \
    --wrap="$SETUP_ID; exec > $WORK_DIR/logs/extract_\$ID.log 2>&1; . /etc/profile.d/module.sh; module load $ANSYS_MODULE; $AEDT_ENV; $PY $HFSS/extract_one.py \$ID $FOLDERS $CLEANUP")
echo "extract array: $extract_id"
