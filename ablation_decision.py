import pandas as pd
import json
import re
import os
import requests

API_URL = "http://localhost:8000/v1/chat/completions"

# === BASELINE NON-AGENTIC PROMPT ===

BASELINE_DECISION_PROMPT = """
You are the Decision Model.

You will receive a full, unstructured interventional radiology (IR) procedural note.

Your task is to directly determine:
1. Whether the drain should be removed.
2. Whether the drain should be exchanged.
3. Provide a concise rationale (2–4 sentences max).

Clinical Heuristics You MUST Use:
---------------------------------
Removal:
- Recommend removal if ALL are true:
    • Output is low (<20 cc/day, or described as minimal/scant)
    • No persistent collection described
    • No fistula described
Otherwise → Do NOT recommend removal.

Exchange:
- If the note already explicitly states the drain was exchanged/repositioned/up-sized → do NOT recommend another exchange.
- Otherwise recommend exchange if ANY:
    • Persistent collection is described
    • Output is low AND fluid is still purulent
    • Ineffective drainage is suggested (purulent + low output)
Else → do NOT recommend exchange.

Rules:
------
- Base decisions ONLY on the note.
- If unclear/ambiguous → choose “Uncertain”.
- Respond ONLY in this JSON format:

{
  "action": "done",
  "observation": {
    "Should Remove Drain": "Yes/No/Uncertain",
    "Should Exchange Drain": "Yes/No/Uncertain",
    "Rationale": "..."
  }
}
"""

# === TEMPLATES ===

DECISION_OUTPUT_TEMPLATE = {
    "Should Remove Drain": "Uncertain",
    "Should Exchange Drain": "Uncertain",
    "Rationale": ""
}

# === Utilities ===

def extract_json_from_response(response_text):
    """Safely extract JSON from LLM response."""
    if isinstance(response_text, list):
        response_text = " ".join(response_text)
    if not isinstance(response_text, str):
        response_text = str(response_text)

    # Direct parse
    try:
        data = json.loads(response_text)
        if isinstance(data, str):
            data = json.loads(data)
        return data
    except Exception:
        pass

    # Regex fallback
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

def validate_decision(data):
    """Ensure the decision JSON contains all required fields."""
    validated = DECISION_OUTPUT_TEMPLATE.copy()

    if not isinstance(data, dict):
        return validated

    obs = data.get("observation", data)
    if not isinstance(obs, dict):
        return validated

    for key in validated:
        value = obs.get(key)
        validated[key] = value if isinstance(value, str) and value.strip() else validated[key]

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

# === Baseline Decision Model ===

def baseline_decision_agent(note, model):
    messages = [
        {"role": "system", "content": BASELINE_DECISION_PROMPT},
        {"role": "user", "content": f"Clinical Note:\n{note}"}
    ]
    raw_response = call_llm(messages, model)
    parsed = extract_json_from_response(raw_response)
    decision = validate_decision(parsed)
    return decision, raw_response


# === Pipeline ===

def run_pipeline(note, model):
    trace = []

    # Single step: baseline non-agentic decision directly from raw note
    decision_data, raw_decision = baseline_decision_agent(note, model)

    trace.append({
        "agent": "Baseline Decision Model",
        "input": note,
        "output": raw_decision,
        "parsed": decision_data
    })

    return decision_data, trace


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

    print("\n✅ All notes processed (non-agentic baseline).")


# === Entry Point ===

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Baseline Non-Agentic Drain Decision Pipeline")
    parser.add_argument("--input", required=True, help="Path to input CSV with clinical notes")
    parser.add_argument("--output", required=True, help="Path to output CSV with decisions")
    parser.add_argument("--model", default="Qwen/Qwen1.5-72B-Chat-AWQ", help="Model name or path")
    args = parser.parse_args()

    main(args.input, args.output, args.model)
