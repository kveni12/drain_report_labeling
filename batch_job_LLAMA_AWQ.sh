#!/bin/bash
#SBATCH -o /homes/9/kp1113/repos/LLM-Report-Labeling/labeling_llama_awq.out
#SBATCH -J labeling_llama_awq
#SBATCH -p dgx-a100
#SBATCH -A qtim
#SBATCH -n 1
#SBATCH --cpus-per-task=16
#SBATCH --mem=256G
#SBATCH --gpus 4
#SBATCH -t 0:30:00

# Define the log directory

LOG_DIR="/homes/9/kp1113/repos/LLM-Report-Labeling/"

OUTPUT_LOG="${LOG_DIR}/output_llama_awq_${SLURM_JOB_ID}.log"




# Ensure log directory exists

mkdir -p $LOG_DIR




# Function to wait for VLLM to start successfully

wait_for_vllm() {

   timeout 600 bash -c "while ! tail -n 10 $OUTPUT_LOG | grep -q 'Uvicorn running on'; do sleep 1; done"

}




export PYENV_VERSION="xray-drift-nlp"




# Start VLLM with output directed to the log file in the specified directory

python -m vllm.entrypoints.openai.api_server --model TechxGenus/Meta-Llama-3-70B-Instruct-AWQ --tensor-parallel-size 4 --download-dir /vast/qtim/projects/xray-drift-nlp/qwen --gpu-memory-utilization 0.95 --enforce-eager --quantization awq > $OUTPUT_LOG 2>&1 &





# Wait for VLLM to report it's running, needs a little time to start up so sleep for 30 seconds

sleep 30

wait_for_vllm




export PYTHONPATH="${HOME}/repos/LLM-Report-Labeling":${PYTHONPATH}




if [ $? -eq 0 ]; then

   echo "VLLM started successfully, running Python script."

   # Run Python script

   python ${HOME}/repos/LLM-Report-Labeling/create_labels_vllm.py --num_reports 1990 --batch_size 1 --seed 123 --input_file "/homes/9/kp1113/repos/LLM-Report-Labeling/Drain_10_22_to_10_23.csv" --output_dir "/homes/9/kp1113/repos/LLM-Report-Labeling/Drain_llama_awq_zero_shot_string_different_prompt" --prompt_type "zero-shot-string" --model 'TechxGenus/Meta-Llama-3-70B-Instruct-AWQ' --use_multiprocessing




else

   echo "VLLM did not start properly within the timeout."

   exit 1

fi




# The script exits with the status of the Python script

exit $?