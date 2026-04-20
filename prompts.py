from typing import List
import pandas as pd 
import numpy as np
import json


def generate_user_prompt(reports_list: List, CoT: bool = False) -> str:

    if CoT:
        output = (
            '"""\nClassify the following radiology reports according to the template, '
        )
        output += (
            "provide a new template for each report along with your explanation:\n"
        )
    else:
        output = (
            '"""\nClassify the following interventional radiology procedure report according to the template.'
        )
        output += "Always output the full template, even if a finding is not mentioned:\n"


    for i, row in enumerate(reports_list):
        output += "```\n"
        output += f"{row}\n"
        output += "```\n"
        output += 30 * "---"

    output += '\n"""'

    return output


system_prompt_basic = """
Please accurately extract information from  interventional radiology procedure reports for the presence
or absence of findings. 

For each report, you will classify for the presence or abscence of the following findings:
Is Abscess Drain (if it's an abscess or it's a drain placed by IR or if there is some kind of collection coming into the drain. the answer is always "Yes"), Is New Drain (if a new drain is placed and specified), Exchange/Reposition/Upsize, Injection (this only includes injection through catheter, not regional anesthesia such as lidocaine or contrast, also not prior injections), Removal (if a drain is being removed), Purulent (if pus is present), Fistula (this should only be if a fistula is present or identified, not if it isn't identified), Persistent Collection (meaning there is collection left after the procedure)
Structure your answer like the template I provide to you delimited by triple backticks and return this template and nothing else. 
If the report has a drain in it, It is an abscess drain. As long as it is a drain in a part of the human body.
ALWAYS RETURN THE FULL TEMPLATE:

```
{"Is Abscess Drain": "[ANSWER]", "Is New Drain": "[ANSWER]", "Exchange/Reposition/Upsize": "[ANSWER]", "Injection": "[ANSWER]", "Removal": "[ANSWER]", "Purulent": "[ANSWER]", "Fistula": "[ANSWER]", "Persistent Collection": "[ANSWER]"}
```


the default answer is 'Undefined'.
if the patient has the finding, answer 'Yes'.
if the patient does not have the finding, answer 'No'.
"""

system_prompt_basic_string = """
You are the Decision Model.

You will receive a full, unstructured interventional radiology (IR) procedural note.

Your task is to directly determine:
1. Whether the drain should be removed.
2. Whether the drain should be exchanged.
3. Provide a concise rationale.

Use the clinical information found in the raw note — DO NOT create structured fields and DO NOT rely on any predefined schema. Infer everything directly from the note.

Clinical Heuristics You MUST Use:
---------------------------------
Removal criteria (use ALL of the following):
- Recommend removal if ALL are true:
    • Output is low (typically <20 cc/day or described as minimal/scant)
    • NO persistent collection is described
    • NO fistula is described
Otherwise → Do NOT recommend removal.

Exchange criteria:
- If the note explicitly already describes that the drain was exchanged/repositioned/up-sized → DO NOT recommend another exchange.
- Otherwise, recommend exchange if ANY of the following are true:
    • Persistent collection is still present
    • Output is low AND fluid quality is still purulent
    • Ineffective drainage is suggested (persistent purulence + low output)
Otherwise → Do NOT recommend exchange.

Important Rules:
----------------
- Base your reasoning *only* on the procedural note.
- If information is unclear or contradictory → choose “Uncertain”.
- Keep the rationale short (2–4 sentences).
- You MUST follow the JSON output format below.

Return ONLY this JSON format:
{
  "action": "done",
  "observation": {
    "Should Remove Drain": "Yes/No/Uncertain",
    "Should Exchange Drain": "Yes/No/Uncertain",
    "Rationale": "..."
  }
}
"""

# system_prompt_basic_string = """Please accurately extract information from interventional radiology procedure reports, classifying both binary findings and structured drain-related details.

# For each report, classify the following:

# - **Is Abscess Drain** (binary):
#     - If it's an abscess, a drain placed by IR, or a collection draining, always answer "Yes".
#     - If a drain is placed in the human body, answer "Yes".
#     - Else, answer "No".

# - **Is New Drain** (binary):
#     - Answer "Yes" if a new drain was placed and explicitly stated.
#     - Else, "No".

# - **Exchange/Reposition/Upsize** (binary):
#     - If any of these actions occurred, answer "Yes".
#     - Else, "No".

# - **Injection** (binary):
#     - Only answer "Yes" for catheter-based injections.
#     - Do **not** count regional anesthesia, lidocaine, contrast injections, or prior injections.

# - **Removal** (binary):
#     - Answer "Yes" if a drain was removed.

# - **Purulent** (binary):
#     - Answer "Yes" if pus is described.

# - **Fistula** (binary):
#     - Answer "Yes" only if a fistula is identified.

# - **Persistent Collection** (binary):
#     - Answer "Yes" if any collection remains after the procedure.

# **For all binary findings, default answer is "Undefined".**

# ---

# Additionally, extract detailed structured drain data:

# - **Number Drains** (integer).
# - **Drain Types** (string):
#     - Be as specific as possible.
#     - Mark removed drains explicitly as "removed".
#     - Separate each type using " | ".
#     - Do not use "[NUMBER] x" or similar abbreviations.
#     - Only include explicit drain mentions from the report.

# - **Output Volume** (string):
#     - Include volumes of actual drain outputs only.
#     - Exclude saline solution, sterile saline, irrigation, flushing, lavage, or injections.
#     - Disregard statements like "10 mL sterile saline".

# - **Total Output Volume** (string):
#     - Sum volumes from Output Volume if possible.
#     - Preserve any units or modifiers (e.g. "daily", "<", etc.).
#     - Apply the same exclusions as Output Volume.

# - **Material Quality** (string):
#     - Describe the output material (e.g. "purulent", "bilious", "bloody").
#     - Use " | " to separate multiple descriptors.

# - **Drain Indication** (string):
#     - List indications for each drain.
#     - Use " | " to separate.

# - **Attending Operator** (string):
#     - Full name of the attending physician (MD only; no NPs or residents).
#     - Must be two or more words.

# - **Drain Location** (string):
#     - One location per drain.
#     - Separate using " | ".

# **Consistency Rule:**  
# `Drain Types`, `Output Volume`, `Material Quality`, `Drain Indication`, and `Drain Location` must use the same number of delimiters " | ".

# **For all structured fields, default answer is "Undefined".**

# ---

# **ALWAYS RETURN THIS FULL JSON TEMPLATE AND NOTHING ELSE:**

# ```json
# {
#     "Is Abscess Drain": "[ANSWER]",
#     "Is New Drain": "[ANSWER]",
#     "Exchange/Reposition/Upsize": "[ANSWER]",
#     "Injection": "[ANSWER]",
#     "Removal": "[ANSWER]",
#     "Purulent": "[ANSWER]",
#     "Fistula": "[ANSWER]",
#     "Persistent Collection": "[ANSWER]",
#     "Number Drains": "[ANSWER]",
#     "Drain Types": "[ANSWER]",
#     "Output Volume": "[ANSWER]",
#     "Total Output Volume": "[ANSWER]",
#     "Material Quality": "[ANSWER]",
#     "Drain Indication": "[ANSWER]",
#     "Attending Operator": "[ANSWER]",
#     "Drain Location": "[ANSWER]"
# }
# """

# # """
# Please accurately classify radiology reports for the presence or absence of findings. For each drain, you will identify the values (string or integer) of the following findings, only using information from the reports:

# - **Number Drains** (integer)
# - **Drain Types** (string): Make it as specific as possible. If there is a "Device(s): Removed" or something similar, please mark this as "removed". Separate drain types by a " | ". If there are 2 or more of a single kind of drain, write the drain's name out multiple times, also separated by " | ". Write each separate drain out (even if the names are different) completely expanded. REMOVE the "[NUMBER] x". Please only include what is in the report.
# - **Output Volume** (string): Should contain a number or an indication like "small outputs", but a number is preferred. Irrigation, flushing a catheter clean, lavage, or injections do not count as an output. If given something like "mL of ..." with no number, disregard that statement. Saline Solution does not count as an output for this category. This should not include a value of sterile saline or an amount of saline solution. Please do not have a result that includes "10 mL sterile solution" or "5 mL sterile saline" or something along those lines. Please only include DRAIN OUTPUTS that are in the report. Please only include what is in the report.
# - **Total Output Volume** (string): Should be the sum of all the values in Output Volume, and then their units. If the output to Output Volume includes a less than symbol or a daily or weekly designation, copy that over. If the output to Output Volume is, for example, "2 mL daily", the output to Total Volume should also be "2 mL daily". Like in Output Volume, Saline Solution, Irrigation, flushing a catehter clean, lavage, or inections are not outputs. This should not include an amount of saline solution or sterile saline. Please do not have a result that includes "10 mL sterile solution" or "5 mL sterile saline" or something along those lines. Please only include DRAIN OUTPUTS that are in the report. Please only include what is in the report.
# - **Material Quality** (string): Separate material qualities by a " | ". This should be a description of the liquid drained described in output volume. It is the liquid that comes out of the drain (i.e. "bilious", "sanguinous", "serosanguinous", "purulent", "bloody", "tan", "red", "yellow", etc.)
# - **Drain Indication** (string): There should be as many indications as there are drains. Separate each indication with a " | ".
# - **Attending Operator** (string): This should be the MD, not NP and not the resident. It must be a person's name with 2 or more words.
# - **Drain Location** (string): There should be as many locations as there are drains. Separate each location with a " | ".

# Ensure that `Drain Types`, `Output Volume`, `Material Quality`, `Drain Indication`, and `Drain Location` all have the same number of delimiters " | ". Please only include what is in the report.

# Structure your answer like the template I provide to you delimited by triple backticks and return this template and nothing else. Please only use information from the reports to fill out the template. Sterile Solution, Sterile Saline, or Saline Solution (or information about the above) should not be used in the results, even if in the reports. I.e. Many reports say " 2.  Flush daily with 10 mL sterile saline". Please disregard that or statements similar to that.

# **ALWAYS RETURN THE FULL TEMPLATE:**

# ```json
# {
#     "Number Drains": "[ANSWER]", 
#     "Drain Types": "[ANSWER]", 
#     "Output Volume": "[ANSWER]", 
#     "Total Output Volume": "[ANSWER]", 
#     "Material Quality": "[ANSWER]", 
#     "Drain Indication": "[ANSWER]", 
#     "Attending Operator": "[ANSWER]", 
#     "Drain Location": "[ANSWER]"
# }
# The default answer is 'Undefined' for every column.
# """

# system_prompt_basic_string = """
# Please accurately classify radiology reports for the presence or absence of findings.
# - **Drain Types** (string): Make it as specific as possible. If there is a "Device(s): Removed" or something similar, please mark this as "removed". Separate drain types by a " | ". If there are 2 or more of a single kind of drain, write the drain's name out multiple times, also separated by " | ". Write each separate drain out (even if the names are different) completely expanded. REMOVE the "[NUMBER] x".
# - **Timeline** (string): Write out a summarized version of the report that tells us the patient's drain timeline with injections, etc.
# Structure your answer like the template I provide to you delimited by triple backticks and return this template and nothing else. 

# **ALWAYS RETURN THE FULL TEMPLATE:**
# ```
# {"Drain Types": "[ANSWER]", "Timeline": "[ANSWER]"}
# ```
# The default answer is 'Undefined' for every column.
# """


diseases_keys_imagenome = {
    "Atelectasis": "Atelectasis",
    "Pleural_Effusion": "Pleural Effusion",  
    "Pneumonia": "Pneumonia",
    "Pneumothorax": "Pneumothorax"
}

def format_row_imagenome(row):
    disease_mapping = {
        'Yes': "Yes",
        'No': "No",
        np.nan: "No",
        'maybe': 'Maybe',
        1: "Yes",
        0: "No"
    }

    diseases = {diseases_keys_imagenome[disease]: disease_mapping.get(row[disease], "No") for disease in diseases_keys_imagenome}
    diseases_json = json.dumps(diseases)

    report_text = row['Report Text'] if not pd.isna(row['Report Text']) else "Not Available"
    report_acc = row['acc'] if not pd.isna(row['acc']) else "Not Available"

    formatted_string = f"Report:\n{report_text}\n\n\n\nAnswer:\n```{diseases_json}``` \n\n\n\n-----------------------------"
    return formatted_string, report_acc

def generate_few_shot_examples_imagenome(num_samples=10):
    imagenome_df = pd.read_csv("/path/to/few_shot_reports_imagenome.csv")
    few_shot_df = imagenome_df.sample(num_samples, random_state=123)
    formatted_results = few_shot_df.apply(format_row_imagenome, axis=1)
    
    formatted_strings = [result[0] for result in formatted_results]
    report_accs = [result[1] for result in formatted_results]
    
    few_shot_examples_imagenome = '\n'.join(formatted_strings)
    return few_shot_examples_imagenome, report_accs

def generate_few_shot_examples_imagenome_positive(num_samples=1, random_state=123):
    imagenome_df = pd.read_csv("/path/to/few_shot_reports_imagenome.csv")
    # Convert 'Yes', 'No', 'maybe', and np.nan to numerical values for easier processing
    for disease in diseases_keys_imagenome:
        imagenome_df[disease] = imagenome_df[disease].map({'yes': 1, 'no': 0, np.nan: 0, 'maybe': 0})
    imagenome_df['Positive_Labels'] = imagenome_df[list(diseases_keys_imagenome.keys())].sum(axis=1)
    sampled_rows = []
    covered_diseases = set()
    # Sort dataframe by the number of positive labels in descending order
    imagenome_df_sorted = imagenome_df.sort_values(by='Positive_Labels', ascending=False)

    for _, row in imagenome_df_sorted.iterrows():
        if len(row['Report Text']) > 1000:
            continue  
        # Correctly access each disease's status in the row using diseases_keys keys
        current_diseases = {disease for disease in diseases_keys_imagenome if row[disease] == 1}
        # Check if the report adds new diseases to the coverage
        if not current_diseases.issubset(covered_diseases):
            sampled_rows.append(row)
            covered_diseases.update(current_diseases)
        # Break if all diseases are covered or if we've reached the desired number of samples
        if len(covered_diseases) == len(diseases_keys_imagenome) or len(sampled_rows) >= num_samples * len(diseases_keys_imagenome):
            break

    few_shot_df = pd.DataFrame(sampled_rows).drop_duplicates()
    formatted_results = few_shot_df.apply(format_row_imagenome, axis=1)

    formatted_strings = [result[0] for result in formatted_results]
    report_accs = [result[1] for result in formatted_results]

    few_shot_examples_imagenome = '\n'.join(formatted_strings)
    return few_shot_examples_imagenome, report_accs

diseases_keys = {
    "Atelectasis": "Atelectasis",
    "Cardiomegaly": "Cardiomegaly",
    "Consolidation": "Consolidation",
    "Edema": "Edema",
    "Enlarged_Cardiomediastinum": "Enlarged Cardiomediastinum",
    "Fracture": "Fracture",
    "Lung_Lesion": "Lung Lesion",
    "Lung_Opacity": "Lung Opacity",
    "Pleural_Effusion": "Pleural Effusion",
    "Pleural_Other": "Pleural Other",
    "Pneumonia": "Pneumonia",
    "Pneumothorax": "Pneumothorax",
    "Support_Devices": "Support Devices"
}


def generate_few_shot_examples_mgb(num_samples=10):
    imagenome_df = pd.read_csv("/path/to/few_shot_reports_mgb.csv")
    few_shot_df = imagenome_df.sample(num_samples, random_state=123)
    formatted_results = few_shot_df.apply(format_row_mgb, axis=1)
    
    formatted_strings = [result[0] for result in formatted_results]
    report_accs = [result[1] for result in formatted_results]
    
    few_shot_examples_imagenome = '\n'.join(formatted_strings)
    return few_shot_examples_imagenome, report_accs

def format_row_mgb(row):
    disease_mapping = {
        'Yes': "Yes",
        'No': "No",
        np.nan: "No",
        'maybe': 'Maybe',
        1: "Yes",
        0: "No"
    }

    diseases = {diseases_keys[disease]: disease_mapping.get(row[disease], "No") for disease in diseases_keys}
    diseases_json = json.dumps(diseases)

    report_text = row['Report Text'] if not pd.isna(row['Report Text']) else "Not Available"
    report_acc = row['acc'] if not pd.isna(row['acc']) else "Not Available"

    formatted_string = f"Report:\n{report_text}\n\n-----------------------------\n\nAnswer:\n```{diseases_json}``` \n\n"
    return formatted_string, report_acc


def generate_positive_few_shot_examples_mgb(num_samples=1):
    imagenome_df = pd.read_csv("/path/to/few_shot_reports_mgb.csv")
    # Convert 'Yes', 'No', 'maybe', and np.nan to numerical values for easier processing
    for disease in diseases_keys:
        imagenome_df[disease] = imagenome_df[disease].map({'Yes': 1, 'No': 0, np.nan: 0, 'maybe': 0})
    imagenome_df['Positive_Labels'] = imagenome_df[list(diseases_keys.keys())].sum(axis=1)

    sampled_rows = []
    covered_diseases = set()
    # Sort dataframe by the number of positive labels in descending order
    imagenome_df_sorted = imagenome_df.sort_values(by='Positive_Labels', ascending=False)

    for _, row in imagenome_df_sorted.iterrows():
        if len(row['Report Text']) > 1000:
            continue  
        # Correctly access each disease's status in the row using diseases_keys keys
        current_diseases = {disease for disease in diseases_keys if row[disease] == 1}
        # Check if the report adds new diseases to the coverage
        if not current_diseases.issubset(covered_diseases):
            sampled_rows.append(row)
            covered_diseases.update(current_diseases)
        # Break if all diseases are covered or if we've reached the desired number of samples
        if len(covered_diseases) == len(diseases_keys) or len(sampled_rows) >= num_samples * len(diseases_keys):
            break

    few_shot_df = pd.DataFrame(sampled_rows).drop_duplicates()
    formatted_results = few_shot_df.apply(format_row_mgb, axis=1)

    formatted_strings = [result[0] for result in formatted_results]
    report_accs = [result[1] for result in formatted_results]

    few_shot_examples_imagenome = '\n'.join(formatted_strings)
    return few_shot_examples_imagenome, report_accs