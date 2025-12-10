# ===========================
# extract_telco.py
# ===========================

import os
import pandas as pd

def extract_telco_data():
    """
    Read Telco Customer Churn CSV from data/raw and save as telco_raw.csv
    """
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # go up one level
    data_dir = os.path.join(base_dir, "data", "raw")
    os.makedirs(data_dir, exist_ok=True)

    source_filename = "WA_Fn-UseC_-Telco-Customer-Churn.csv"
    source_path = os.path.join(data_dir, source_filename)

    if not os.path.exists(source_path):
        raise FileNotFoundError(
            f"❌ Telco dataset not found at: {source_path}\n"
            f"👉 Please download it from Kaggle and place it there."
        )

    df = pd.read_csv(source_path)
    raw_path = os.path.join(data_dir, "telco_raw.csv")
    df.to_csv(raw_path, index=False)

    print(f"✅ Telco data extracted and saved at: {raw_path}")
    return raw_path


if __name__ == "__main__":
    extract_telco_data()