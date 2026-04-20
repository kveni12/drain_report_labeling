import pandas as pd
import json
import re
import os
import requests

API_URL = "http://localhost:8000/v1/chat/completions"

# === Agent Prompts ===

EXTRACTION_AGENT_PROMPT = '''
You are the Extraction Agent.

From the provided clinical note, extract and return all of the following fields:

- Output Volume (numeric, in cc or mL)
    - Include volumes of actual drain outputs only.
    - Exclude saline solution, sterile saline, irrigation, flushing, lavage, or injections.
    - Disregard statements like "10 mL sterile saline".
- Total Output Volume (numeric, in cc or mL - should be a sum of all drains' outputs)
    - Sum volumes from Output Volume if possible.
    - Preserve any units or modifiers (e.g. "daily", "<", etc.).
    - Apply the same exclusions as Output Volume.
- Drain Indication (string)
    - List indications for each drain.
    - Use " | " to separate.
- Is Abscess Drain (Yes/No)
    - If it's an abscess, a drain placed by IR, or a collection draining, always answer "Yes".
    - If a drain is placed in the human body, answer "Yes".
    - Else, answer "No".
- Exchange/Reposition/Upsize (Yes/No)
    - If any of these actions occurred, answer "Yes".
    - Else, "No".
- Purulent (Yes/No)
    - Answer "Yes" if pus is described.
- Fistula (Yes/No)
    - Answer "Yes" only if a fistula is identified.
- Persistent Collection (Yes/No)
    - Answer "Yes" if any collection remains after the procedure.

Return ONLY a valid JSON dictionary with these fields. Do not include any text or explanation.
'''

DECISION_AGENT_PROMPT = '''
You are the Decision Agent.

You will receive structured tabular data with ONLY these 8 fields:
- Output Volume
- Total Output Volume
- Drain Indication
- Is Abscess Drain
- Exchange/Reposition/Upsize
- Purulent
- Fistula
- Persistent Collection

Ignore prior clinical notes. Use ONLY these fields.

Your task:
1. Decide whether the drain should be removed:
   - If Output Volume is less than 20 AND there is NO Persistent Collection AND NO Fistula → the drain **should be removed**.
   - Otherwise, do not recommend removal.

2. Decide whether the drain should be exchanged:
   - If "Exchange/Reposition/Upsize" is already marked YES → do NOT recommend exchange again.
   - If the field is NO or blank, evaluate the need for exchange:
     - Recommend exchange if there is Persistent Collection AND the drain is for an abscess.
     - Recommend exchange if Output Volume is low AND the fluid is still Purulent.
     - Recommend exchange if there's evidence of ineffective drainage (e.g., persistent purulence with low output).
     - Otherwise, do not recommend exchange.

3. Provide a concise rationale based STRICTLY on the 8 input fields.

Respond ONLY in this JSON format:
{
  "action": "done",
  "observation": {
    "Should Remove Drain": "Yes/No/Uncertain",
    "Should Exchange Drain": "Yes/No/Uncertain",
    "Rationale": "..."
  }
}
'''

# === Templates ===

FIELDS_TEMPLATE = {
    "Output Volume": "unknown",
    "Total Output Volume": "unknown",
    "Drain Indication": "unknown",
    "Is Abscess Drain": "unknown",
    "Exchange/Reposition/Upsize": "unknown",
    "Purulent": "unknown",
    "Fistula": "unknown",
    "Persistent Collection": "unknown"
}

DECISION_OUTPUT_TEMPLATE = {
    "Should Remove Drain": "Uncertain",
    "Should Exchange Drain": "Uncertain",
    "Rationale": ""
}

# Mapping from agent keys to template keys
KEY_MAPPING = {
    "OutputVolume": "Output Volume",
    "TotalOutputVolume": "Total Output Volume",
    "DrainIndication": "Drain Indication",
    "IsAbscessDrain": "Is Abscess Drain",
    "ExchangeRepositionUpsize": "Exchange/Reposition/Upsize",
    "Purulent": "Purulent",
    "Fistula": "Fistula",
    "PersistentCollection": "Persistent Collection"
}

# === Utilities ===

def extract_json_from_response(response_text):
    """Safely extract JSON from LLM response, handling nested stringified JSON."""
    if isinstance(response_text, list):
        response_text = ' '.join(response_text)
    if not isinstance(response_text, str):
        response_text = str(response_text)

    # Step 1: Try direct parsing
    try:
        data = json.loads(response_text)
        if isinstance(data, str):
            data = json.loads(data)
        return data
    except Exception:
        pass

    # Step 2: Try regex to extract first JSON object
    json_match = re.search(r'\{(?:[^{}]|(?:\{[^{}]*\}))*\}', response_text, re.DOTALL)
    if json_match:
        try:
            data = json.loads(json_match.group())
            if isinstance(data, str):
                data = json.loads(data)
            return data
        except Exception:
            pass

    return {}

def validate_fields(data, template):
    """Ensure all required fields exist and normalize numeric values."""
    validated = template.copy()
    if not isinstance(data, dict):
        data = {}

    # Map keys from agent to template
    data = {KEY_MAPPING.get(k, k): v for k, v in data.items()}

    for key in validated:
        value = data.get(key)
        if value is None or (isinstance(value, str) and not value.strip()):
            validated[key] = "unknown"
        else:
            if key in ["Output Volume", "Total Output Volume"]:
                try:
                    numeric_value = re.sub(r"[^\d.]", "", str(value))
                    validated[key] = float(numeric_value) if numeric_value else "unknown"
                except Exception:
                    validated[key] = "unknown"
            else:
                validated[key] = str(value).strip()
    return validated

def call_llm(messages, model):
    try:
        response = requests.post(API_URL, json={
            "model": model,
            "messages": messages,
            "temperature": 0.0
        }, headers={"Content-Type": "application/json"}, timeout=60)
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]
    except Exception as e:
        print(f"[LLM ERROR] {e}")
        return ""

# === Agents ===

def extraction_agent(note, model):
    messages = [
        {"role": "system", "content": EXTRACTION_AGENT_PROMPT},
        {"role": "user", "content": f"Clinical Note:\n{note}\n\nReturn valid JSON only."}
    ]
    raw_response = call_llm(messages, model)
    parsed_data = extract_json_from_response(raw_response)
    fields = validate_fields(parsed_data, FIELDS_TEMPLATE)
    return fields, raw_response

def decision_agent(structured_data, model):
    messages = [
        {"role": "system", "content": DECISION_AGENT_PROMPT},
        {"role": "user", "content": f"Structured Data:\n{json.dumps(structured_data, indent=2)}"}
    ]
    raw_response = call_llm(messages, model)
    parsed_decision = extract_json_from_response(raw_response)
    decision_fields = validate_fields(parsed_decision.get("observation", parsed_decision), DECISION_OUTPUT_TEMPLATE)
    return decision_fields, raw_response

# === Pipeline ===

def run_pipeline(note, model):
    trace = []

    # Phase 1: Extraction
    structured_data, raw_extract = extraction_agent(note, model)
    trace.append({
        "agent": "Extraction Agent",
        "input": note,
        "output": raw_extract,
        "parsed": structured_data
    })

    # Phase 2: Decision
    decision_data, raw_decision = decision_agent(structured_data, model)
    trace.append({
        "agent": "Decision Agent",
        "input": structured_data,
        "output": raw_decision,
        "parsed": decision_data
    })

    result = {**structured_data, **decision_data}
    return result, trace

# === Main Loop ===

def main(input_csv, output_csv, model):
    if not os.path.exists(input_csv):
        print(f"Input file not found: {input_csv}")
        return

    df = pd.read_csv(input_csv)
    results = []

    print(f"Processing {len(df)} clinical notes...")

    for idx, row in df.iterrows():
        note = row.get("NoteTXT", "")
        if not isinstance(note, str) or not note.strip():
            print(f"Skipping empty note at index {idx}")
            continue

        print(f"\n[{idx+1}/{len(df)}] Processing Note ID: {row.get('NoteID', '')}")
        result, trace = run_pipeline(note, model)

        result.update({
            "NoteID": row.get("NoteID", ""),
            "NoteCSNID": row.get("NoteCSNID", ""),
            "NoteTXT": note,
            "Trace": json.dumps(trace, indent=2)
        })

        results.append(result)

        # Incremental save
        pd.json_normalize(results).to_csv(output_csv, index=False)
        print(f"Saved progress to {output_csv}")

    print("\n✅ All notes processed.")

# === Entry Point ===

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Agentic Drain Decision Support Pipeline")
    parser.add_argument("--input", required=True, help="Path to input CSV with clinical notes")
    parser.add_argument("--output", required=True, help="Path to output CSV with decisions")
    parser.add_argument("--model", default="Qwen/Qwen1.5-72B-Chat-AWQ", help="Model name or path")
    args = parser.parse_args()

    main(args.input, args.output, args.model)
