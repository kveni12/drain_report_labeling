#!/bin/bash
#SBATCH -o /space/dotter/1/users/kp1113/LLM-report-labeling/ablation_llama.out
#SBATCH -J ablation_llama
#SBATCH -p rtx8000
#SBATCH -A qtim
#SBATCH -n 1
#SBATCH --cpus-per-task=4
#SBATCH --mem=600G
#SBATCH --gpus=2
#SBATCH -t 12:00:00

LOG_DIR="/space/dotter/1/users/kp1113/LLM-report-labeling"
OUTPUT_LOG="${LOG_DIR}/output_ablation_llama_${SLURM_JOB_ID}.log"

export NCCL_P2P_DISABLE=1

mkdir -p "$LOG_DIR"

# Wait for VLLM API server to start
wait_for_vllm() {
    timeout 600 bash -c "until tail -n 20 \"$OUTPUT_LOG\" | grep -q 'Application startup complete'; do sleep 1; done"
}

export PYENV_VERSION="xray-drift-nlp-new"

# Start VLLM server
python -m vllm.entrypoints.openai.api_server \
    --model meta-llama/Llama-2-13b-chat-hf \
    --tensor-parallel-size 2 \
    --download-dir /autofs/space/crater_001/projects/xray-drift-nlp/llama \
    --gpu-memory-utilization 0.9 \
    --enforce-eager > "$OUTPUT_LOG" 2>&1 &

sleep 30
wait_for_vllm

if [ $? -eq 0 ]; then
    echo "VLLM started successfully — running ablation baseline script."

    export PYTHONPATH="/space/dotter/1/users/kp1113/LLM-report-labeling:$PYTHONPATH"

    python ablation_decision.py \
        --input "/space/dotter/1/users/kp1113/LLM-report-labeling/Drain_10_22_to_10_23.csv" \
        --output "/space/dotter/1/users/kp1113/LLM-report-labeling/ablation_llama/ablation_llama_results.csv" \
        --model "meta-llama/Llama-2-13b-chat-hf"

else
    echo "❌ ERROR: VLLM did not start properly within the timeout."
    exit 1
fi

exit $?
