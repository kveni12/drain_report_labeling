#!/bin/bash
#SBATCH -o /space/dotter/1/users/kp1113/LLM-report-labeling/ablation_mistral.out
#SBATCH -J ablation_mistral
#SBATCH -p rtx8000
#SBATCH -A qtim
#SBATCH -n 1
#SBATCH --cpus-per-task=2
#SBATCH --mem=400G
#SBATCH --gpus=1
#SBATCH -t 12:00:00

LOG_DIR="/space/dotter/1/users/kp1113/LLM-report-labeling"
OUTPUT_LOG="${LOG_DIR}/output_ablation_mistral_${SLURM_JOB_ID}.log"

export NCCL_P2P_DISABLE=1

mkdir -p "$LOG_DIR"

# Function to wait for VLLM startup
wait_for_vllm() {
    timeout 600 bash -c "until tail -n 20 \"$OUTPUT_LOG\" | grep -q 'Application startup complete'; do sleep 1; done"
}

export PYENV_VERSION="xray-drift-nlp-new"

# Launch VLLM server for Mistral
python -m vllm.entrypoints.openai.api_server \
    --model mistralai/Mistral-7B-Instruct-v0.2 \
    --tensor-parallel-size 1 \
    --download-dir /autofs/space/crater_001/projects/xray-drift-nlp/mixtral \
    --gpu-memory-utilization 0.99 \
    --enforce-eager > "$OUTPUT_LOG" 2>&1 &

sleep 30
wait_for_vllm

if [ $? -eq 0 ]; then
    echo "VLLM started successfully — running Mistral ablation baseline script."

    export PYTHONPATH="/space/dotter/1/users/kp1113/LLM-report-labeling:$PYTHONPATH"

    python ablation_decision.py \
        --input "/space/dotter/1/users/kp1113/LLM-report-labeling/Drain_10_22_to_10_23.csv" \
        --output "/space/dotter/1/users/kp1113/LLM-report-labeling/ablation_mistral/ablation_mistral_results.csv" \
        --model "mistralai/Mistral-7B-Instruct-v0.2"

else
    echo "❌ ERROR: VLLM did not start properly within the timeout."
    exit 1
fi

exit $?
