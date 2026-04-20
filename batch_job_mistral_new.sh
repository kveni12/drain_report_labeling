#!/bin/bash
#SBATCH -o /space/dotter/1/users/kp1113/LLM-report-labeling/labeling_mistral.out
#SBATCH -J labeling_mistral
#SBATCH -p rtx8000
#SBATCH -A qtim
#SBATCH -n 1
#SBATCH --cpus-per-task=8
#SBATCH --mem=90G
#SBATCH --gpus 1
#SBATCH -t 0:20:00

# Define the log directory

LOG_DIR="/space/dotter/1/users/kp1113/LLM-report-labeling"

OUTPUT_LOG="${LOG_DIR}/output_mistral_${SLURM_JOB_ID}.log"




# Ensure log directory exists

mkdir -p $LOG_DIR




# Function to wait for VLLM to start successfully

wait_for_vllm() {

   timeout 600 bash -c "while ! tail -n 10 $OUTPUT_LOG | grep -q 'Uvicorn running on'; do sleep 1; done"

}




export PYENV_VERSION="xray-drift-nlp"




# Start VLLM with output directed to the log file in the specified directory

python -m vllm.entrypoints.openai.api_server --model mistralai/Mistral-7B-Instruct-v0.2 --tensor-parallel-size 1 --download-dir /autofs/space/crater_001/projects/xray-drift-nlp/mixtral --dtype half > $OUTPUT_LOG 2>&1 &





# Wait for VLLM to report it's running, needs a little time to start up so sleep for 30 seconds

sleep 30

wait_for_vllm




export PYTHONPATH="/space/dotter/1/users/kp1113/LLM-report-labeling":${PYTHONPATH}




if [ $? -eq 0 ]; then

   echo "VLLM started successfully, running Python script."

   # Run Python script

   python /space/dotter/1/users/kp1113/LLM-report-labeling/create_labels_vllm.py --num_reports 1990 --batch_size 1 --seed 123 --input_file "/space/dotter/1/users/kp1113/LLM-report-labeling/Drain_10_22_to_10_23.csv" --output_dir "/space/dotter/1/users/kp1113/LLM-report-labeling/mistral_drain_decision_ablation" --prompt_type "zero-shot-string" --model 'mistralai/Mistral-7B-Instruct-v0.2' --use_multiprocessing




else

   echo "VLLM did not start properly within the timeout."

   exit 1

fi




# The script exits with the status of the Python script

exit $?