#!/bin/bash
#SBATCH -o /space/dotter/1/users/kp1113/LLM-report-labeling/labeling_llama.out
#SBATCH -J labeling_llama
#SBATCH -p rtx8000
#SBATCH -A qtim
#SBATCH -n 1
#SBATCH --cpus-per-task=16
#SBATCH --mem=100G
#SBATCH --gpus 2
#SBATCH -t 0:80:00

# Define the log directory

LOG_DIR="/space/dotter/1/users/kp1113/LLM-report-labeling"

OUTPUT_LOG="${LOG_DIR}/output_llama_${SLURM_JOB_ID}.log"




# Ensure log directory exists

mkdir -p $LOG_DIR




# Function to wait for VLLM to start successfully

wait_for_vllm() {

   timeout 600 bash -c "while ! tail -n 10 $OUTPUT_LOG | grep -q 'Uvicorn running on'; do sleep 1; done"

}




export PYENV_VERSION="xray-drift-nlp"




# Start VLLM with output directed to the log file in the specified directory

python -m vllm.entrypoints.openai.api_server --model meta-llama/Llama-2-13b-chat-hf --tensor-parallel-size 2 --download-dir /vast/qtim/projects/xray-drift-nlp/llama --dtype half > $OUTPUT_LOG 2>&1 &





# Wait for VLLM to report it's running, needs a little time to start up so sleep for 30 seconds

sleep 30

wait_for_vllm




export PYTHONPATH="/space/dotter/1/users/kp1113/LLM-report-labeling":${PYTHONPATH}




if [ $? -eq 0 ]; then

   echo "VLLM started successfully, running Python script."

   # Run Python script

   python /space/dotter/1/users/kp1113/LLM-report-labeling/create_labels_vllm.py --num_reports 19990 --batch_size 1 --seed 123 --input_file "/space/dotter/1/users/kp1113/LLM-report-labeling/Drain_10_22_to_10_23.csv" --output_dir "/space/dotter/1/users/kp1113/LLM-report-labeling/drain_decision_ablation/" --prompt_type "zero-shot-string" --model 'meta-llama/Llama-2-13b-chat-hf' --use_multiprocessing




else

   echo "VLLM did not start properly within the timeout."

   exit 1

fi




# The script exits with the status of the Python script

exit $?