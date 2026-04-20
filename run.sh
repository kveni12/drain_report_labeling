#!/bin/bash

export PYENV_VERSION="xray-drift-nlp"

export PYTHONPATH="${HOME}/repos/LLM-Report-Labeling":${PYTHONPATH}


python ${HOME}/repos/LLM-Report-Labeling/create_labels_vllm.py \
    --num_reports 1990 \
    --batch_size 1 \
    --seed 123 \
    --input_file "Drain_10_22_to_10_23.csv" \
    --output_dir "Drain_mistral_zero_shot_string" \
    --prompt_type "zero-shot-string" \
    --model 'mistralai/Mistral-7B-Instruct-v0.2' \
    --use_multiprocessing \
    --verbose
    