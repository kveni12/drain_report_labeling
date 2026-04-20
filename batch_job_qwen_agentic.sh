#!/bin/bash
#SBATCH -o /space/dotter/1/users/kp1113/LLM-report-labeling/labeling_qwen.out
#SBATCH -J labeling_qwen
#SBATCH -p dgx-a100
#SBATCH -A qtim
#SBATCH -n 1
#SBATCH --cpus-per-task=2
#SBATCH --mem=207G
#SBATCH --gpus=2
#SBATCH -t 12:00:00

LOG_DIR="/space/dotter/1/users/kp1113/LLM-report-labeling"
OUTPUT_LOG="${LOG_DIR}/output_qwen_${SLURM_JOB_ID}.log"

export NCCL_P2P_DISABLE=1


mkdir -p "$LOG_DIR"

# Function to wait for VLLM to start by checking the log
wait_for_vllm() {
    timeout 600 bash -c "until tail -n 20 \"$OUTPUT_LOG\" | grep -q 'Uvicorn running on'; do sleep 1; done"
}

export PYENV_VERSION="xray-drift-nlp-new"

# Start VLLM in background, redirect output to log
python -m vllm.entrypoints.openai.api_server \
    --model Qwen/Qwen1.5-72B-Chat-AWQ \
    --tensor-parallel-size 2 \
    --download-dir /autofs/space/crater_001/projects/xray-drift-nlp/qwen \
    --gpu-memory-utilization 0.99 \
    --max-model-len 10000 \
    --enforce-eager \
    --quantization awq > "$OUTPUT_LOG" 2>&1 &

sleep 30
wait_for_vllm

if [ $? -eq 0 ]; then
    echo "VLLM started successfully, running Python script."

    export PYTHONPATH="/space/dotter/1/users/kp1113/LLM-report-labeling:$PYTHONPATH"

    python agentic_drain_removal.py \
        --input "/space/dotter/1/users/kp1113/LLM-report-labeling/Drain_10_22_to_10_23.csv" \
        --output "/space/dotter/1/users/kp1113/LLM-report-labeling/agentic_qwen/agentic_qwen_init_results.csv" \
        --model "Qwen/Qwen1.5-72B-Chat-AWQ"
else
    echo "VLLM did not start properly within the timeout."
    exit 1
fi

exit $?
