import os
import numpy as np
import pandas as pd

def transform_telco_data(raw_path: str):
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # go up one level
    staged_dir = os.path.join(base_dir, "data", "staged")
    os.makedirs(staged_dir, exist_ok=True)

    df = pd.read_csv(raw_path)

    # ---------- Cleaning ----------
    df["TotalCharges"] = pd.to_numeric(df["TotalCharges"], errors="coerce")

    numeric_cols = ["tenure", "MonthlyCharges", "TotalCharges"]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = df[col].fillna(df[col].median())

    categorical_cols = df.select_dtypes(include="object").columns
    for col in categorical_cols:
        df[col] = df[col].fillna("Unknown")

    # ---------- Feature Engineering ----------
    df["tenure_group"] = pd.cut(
        df["tenure"],
        bins=[0, 12, 36, 60, np.inf],
        labels=["New", "Regular", "Loyal", "Champion"],
        right=True
    )

    df["monthly_charge_segment"] = pd.cut(
        df["MonthlyCharges"],
        bins=[0, 30, 70, np.inf],
        labels=["Low", "Medium", "High"]
    )

    df["has_internet_service"] = df["InternetService"].map({
        "DSL": 1,
        "Fiber optic": 1,
        "No": 0
    }).fillna(0)

    df["is_multi_line_user"] = df["MultipleLines"].apply(lambda x: 1 if x == "Yes" else 0)

    df["contract_type_code"] = df["Contract"].map({
        "Month-to-month": 0,
        "One year": 1,
        "Two year": 2
    }).fillna(-1)

    # ---------- Drop unnecessary fields ----------
    for col in ["customerID", "gender"]:
        if col in df.columns:
            df.drop(columns=[col], inplace=True)

    # ---------- Save transformed data ----------
    staged_path = os.path.join(staged_dir, "telco_transformed.csv")
    df.to_csv(staged_path, index=False)

    print(f"✅ Telco data transformed and saved at: {staged_path}")
    return staged_path


if __name__ == "__main__":
    from extract_telco import extract_telco_data
    raw_path = extract_telco_data()
    transform_telco_data(raw_path)
