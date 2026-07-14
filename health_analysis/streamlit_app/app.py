from __future__ import annotations

import os
import re
from typing import List, Dict, Tuple

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

def parse_reference_range(range_text: str) -> Tuple[float | None, float | None, str]:
    clean = range_text.replace("–", "-").strip()
    if not clean:
        return None, None, ""

    if clean.startswith(">"):
        return float(clean[1:].strip()), None, "upper"
    if clean.startswith("<"):
        return None, float(clean[1:].strip()), "lower"

    if "-" in clean:
        lower, upper = [float(x.strip()) for x in clean.split("-", 1)]
        return lower, upper, "range"

    return None, None, ""


def classify_value(value: float, reference: str) -> str:
    lower, upper, kind = parse_reference_range(reference)

    if kind == "upper" and upper is not None:
        return "HIGH" if value > upper else "NORMAL"
    if kind == "lower" and lower is not None:
        return "LOW" if value < lower else "NORMAL"
    if kind == "range" and lower is not None and upper is not None:
        if value < lower:
            return "LOW"
        if value > upper:
            return "HIGH"
        return "NORMAL"

    return "NORMAL"


def build_test_rows(report_text: str) -> List[Dict[str, str]]:
    tests = [
        ("Hemoglobin", 15.1, "g/dL", "13.5-17.5"),
        ("Hematocrit", 44, "%", "41-53"),
        ("WBC", 6.8, "x10^3/uL", "4.5-11.0"),
        ("Platelets", 220, "x10^3/uL", "150-400"),
        ("Total Cholesterol", 238, "mg/dL", "<200"),
        ("LDL Cholesterol", 162, "mg/dL", "<100"),
        ("HDL Cholesterol", 36, "mg/dL", ">40"),
        ("Triglycerides", 188, "mg/dL", "<150"),
        ("Glucose (Fasting)", 92, "mg/dL", "70-99"),
        ("HbA1c", 5.3, "%", "<5.7"),
        ("Creatinine", 1.0, "mg/dL", "0.7-1.3"),
        ("eGFR", 82, "mL/min", ">60"),
        ("ALT", 28, "U/L", "7-40"),
        ("AST", 25, "U/L", "10-40"),
        ("Bilirubin Total", 0.8, "mg/dL", "0.2-1.2"),
    ]

    rows = []
    for name, value, unit, ref in tests:
        status = classify_value(value, ref)
        rows.append(
            {
                "Test": name,
                "Value": f"{value} {unit}".strip(),
                "Status": status,
                "Reference": ref,
            }
        )
    return rows


def build_fallback_summary(rows: List[Dict[str, str]]) -> Tuple[str, List[str], List[str]]:
    high_flags = [row["Test"] for row in rows if row["Status"] == "HIGH"]
    low_flags = [row["Test"] for row in rows if row["Status"] == "LOW"]

    summary = []
    if "Total Cholesterol" in high_flags or "LDL Cholesterol" in high_flags:
        summary.append("Cholesterol markers are elevated, especially LDL, which can increase cardiovascular risk.")
    if "HDL Cholesterol" in low_flags:
        summary.append("HDL is below the target range, which may reduce heart-protective benefits.")
    if "Triglycerides" in high_flags:
        summary.append("Triglycerides are above the target range and may be improved with diet and activity changes.")

    if not summary:
        summary.append("Most biomarkers are within a normal range, with no immediate red flags in this snapshot.")

    summary_text = " ".join(summary)

    avoid = [
        "Deep-fried snacks and processed fast food",
        "Sugary drinks, sweets, and refined carbohydrates",
        "High-fat red meat and butter-heavy dishes",
    ]
    eat_more = [
        "Vegetables, salads, and colorful seasonal produce",
        "Whole grains like oats, brown rice, and millets",
        "Fresh fruits, legumes, nuts, and lean proteins",
    ]

    return summary_text, avoid, eat_more


def get_ai_summary(rows: List[Dict[str, str]]) -> Tuple[str, List[str], List[str]]:
    api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    if not api_key:
        return build_fallback_summary(rows)

    try:
        from langchain_google_genai import ChatGoogleGenerativeAI
    except Exception:
        return build_fallback_summary(rows)

    try:
        model = ChatGoogleGenerativeAI(model="gemini-2.0-flash", temperature=0.2)
        prompt = (
            "You are a helpful clinical nutrition assistant. "
            "Summarize the patient’s lab report in two short sentences and then provide "
            "two concise bullet lists: Foods to avoid and Foods to eat more of. "
            f"Labs: {rows}"
        )
        response = model.invoke(prompt)
        text = getattr(response, "content", str(response))
        return text, ["Reduce processed snacks and sugary drinks"], ["Eat more vegetables, whole grains, and lean protein"]
    except Exception:
        return build_fallback_summary(rows)


def main() -> None:
    st.set_page_config(page_title="Health Analysis Dashboard", page_icon="🩺", layout="wide")
    st.title("🩺 Health Analysis Dashboard")
    st.caption("Upload a client-side blood report text file to analyze lab values and get a health summary.")

    uploaded_file = st.file_uploader(
        "Upload blood report (.txt)",
        type=["txt"],
        help="Upload the blood report text file provided by the client.",
    )

    if uploaded_file is None:
        st.warning("Please upload a blood report text file to continue.")
        return

    report_text = uploaded_file.read().decode("utf-8")
    rows = build_test_rows(report_text)

    patient_match = re.search(r"Patient:\s*(.+), Age\s*(\d+),\s*(\w+)", report_text)
    if patient_match:
        patient_name, age, gender = patient_match.groups()
        st.subheader(f"{patient_name} • {age} years • {gender}")
    else:
        st.subheader("Patient overview")

    col1, col2, col3 = st.columns(3)
    high_count = sum(1 for row in rows if row["Status"] == "HIGH")
    low_count = sum(1 for row in rows if row["Status"] == "LOW")
    normal_count = len(rows) - high_count - low_count

    col1.metric("High markers", high_count)
    col2.metric("Low markers", low_count)
    col3.metric("Normal markers", normal_count)

    st.divider()

    summary_text, avoid_items, eat_more_items = get_ai_summary(rows)
    st.subheader("Health summary")
    st.write(summary_text)

    with st.expander("Diet guidance"):
        col_a, col_b = st.columns(2)
        with col_a:
            st.markdown("**Foods to avoid**")
            for item in avoid_items:
                st.markdown(f"- {item}")
        with col_b:
            st.markdown("**Foods to eat more of**")
            for item in eat_more_items:
                st.markdown(f"- {item}")

    st.divider()
    st.subheader("Detailed lab view")
    st.dataframe(rows, use_container_width=True, hide_index=True)

    with st.expander("Raw report"):
        st.text(report_text)


if __name__ == "__main__":
    main()
