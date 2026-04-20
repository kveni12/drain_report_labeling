#!/bin/bash
#SBATCH -o /space/dotter/1/users/kp1113/LLM-report-labeling/ablation_qwen.out
#SBATCH -J ablation_qwen
#SBATCH -p rtx8000
#SBATCH -A qtim
#SBATCH -n 1
#SBATCH --cpus-per-task=4
#SBATCH --mem=700G
#SBATCH --gpus=4
#SBATCH -t 12:00:00

LOG_DIR="/space/dotter/1/users/kp1113/LLM-report-labeling"
OUTPUT_LOG="${LOG_DIR}/output_ablation_qwen_${SLURM_JOB_ID}.log"

export NCCL_P2P_DISABLE=1

mkdir -p "$LOG_DIR"

# Wait for VLLM readiness
wait_for_vllm() {
    timeout 600 bash -c "until tail -n 20 \"$OUTPUT_LOG\" |grep -q 'Application startup complete'; do sleep 1; done"
}

export PYENV_VERSION="xray-drift-nlp-new"

# Start VLLM API server for Qwen
python -m vllm.entrypoints.openai.api_server \
    --model Qwen/Qwen1.5-72B-Chat-AWQ \
    --tensor-parallel-size 4 \
    --download-dir /autofs/space/crater_001/projects/xray-drift-nlp/qwen \
    --gpu-memory-utilization 0.85 \
    --max-num-seqs 32 \
    --max-model-len 4096 \
    --enforce-eager \
    --quantization awq > "$OUTPUT_LOG" 2>&1 &

sleep 30
wait_for_vllm

if [ $? -eq 0 ]; then
    echo "VLLM started successfully — running Qwen ablation baseline script."

    export PYTHONPATH="/space/dotter/1/users/kp1113/LLM-report-labeling:$PYTHONPATH"

    python ablation_decision.py \
        --input "/space/dotter/1/users/kp1113/LLM-report-labeling/Drain_10_22_to_10_23.csv" \
        --output "/space/dotter/1/users/kp1113/LLM-report-labeling/ablation_qwen/ablation_qwen_results.csv" \
        --model "Qwen/Qwen1.5-72B-Chat-AWQ"

else
    echo "❌ ERROR: VLLM did not start properly within the timeout."
    exit 1
fi

exit $?
