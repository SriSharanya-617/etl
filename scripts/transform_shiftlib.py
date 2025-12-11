import os
import json
import time
import requests
import pandas as pd
from datetime import datetime


# ===========================================================
#                   CONFIGURATION
# ===========================================================

API_DELIVERY_URL = "https://api.swiftshipexpress.in/v1/deliveries/live"
API_TRAFFIC_URL  = "https://api.swiftshipexpress.in/v1/traffic/routes"

RAW_PATH = "data/raw/"
STAGED_PATH = "data/staged/"

os.makedirs(RAW_PATH, exist_ok=True)
os.makedirs(STAGED_PATH, exist_ok=True)


# ===========================================================
#                   UTILITY FUNCTIONS
# ===========================================================

def timestamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def fetch_api(url, retries=3):
    """Fetch data from API with retry logic."""
    for attempt in range(retries):
        try:
            print(f"Fetching: {url} (Attempt {attempt+1})")
            response = requests.get(url, timeout=10)

            if response.status_code == 200:
                return response.json()

            print("Error:", response.status_code, response.text)

        except Exception as e:
            print(f"Error: {e}")

        time.sleep(2)

    print("❌ API FAILED AFTER 3 RETRIES:", url)
    return None


def save_raw(data, filename):
    """Save raw JSON response to file."""
    filepath = RAW_PATH + filename
    with open(filepath, "w") as f:
        json.dump(data, f, indent=4)
    print("Saved:", filepath)


# ===========================================================
#                   EXTRACT STEP
# ===========================================================

def extract_data():
    # Fetch delivery data
    delivery_data = fetch_api(API_DELIVERY_URL)
    traffic_data = fetch_api(API_TRAFFIC_URL)

    if delivery_data:
        save_raw(delivery_data, f"live_delivery_{timestamp()}.json")

    if traffic_data:
        save_raw(traffic_data, f"traffic_routes_{timestamp()}.json")

    return delivery_data, traffic_data


# ===========================================================
#                   TRANSFORM STEP
# ===========================================================

def transform_data(delivery_data, traffic_data):

    print("\n🔄 Transforming data...")

    # Convert JSON to DataFrame
    delivery_df = pd.DataFrame(delivery_data)
    traffic_df  = pd.DataFrame(traffic_data)

    # -----------------------------------------
    # Clean Delivery Data
    # -----------------------------------------

    # Convert timestamps
    delivery_df['dispatch_time'] = pd.to_datetime(delivery_df['dispatch_time'])
    delivery_df['expected_delivery_time'] = pd.to_datetime(delivery_df['expected_delivery_time'])
    delivery_df['actual_delivery_time'] = pd.to_datetime(delivery_df['actual_delivery_time'])

    # Remove invalid time rows
    delivery_df = delivery_df.dropna(subset=['dispatch_time', 'expected_delivery_time', 'actual_delivery_time'])
    delivery_df = delivery_df[delivery_df['actual_delivery_time'] >= delivery_df['dispatch_time']]

    # Convert weights
    def convert_to_kg(w):
        if isinstance(w, str) and "g" in w.lower():
            return float(w.replace("g", "")) / 1000
        return float(w)

    delivery_df['package_weight'] = delivery_df['package_weight'].apply(convert_to_kg)

    # Add delay in minutes
    delivery_df['delay_minutes'] = (
        (delivery_df['actual_delivery_time'] - delivery_df['expected_delivery_time'])
        .dt.total_seconds() / 60
    )

    # -----------------------------------------
    # Delay Classification
    # -----------------------------------------

    def classify_delay(d):
        if d <= 0:
            return "On-Time"
        elif d <= 60:
            return "Slight Delay"
        elif d <= 180:
            return "Major Delay"
        else:
            return "Critical Delay"

    delivery_df['delay_class'] = delivery_df['delay_minutes'].apply(classify_delay)

    # -----------------------------------------
    # Agent performance score
    # -----------------------------------------

    def agent_score(delay):
        if delay <= 0:
            return 5
        elif delay <= 30:
            return 4
        elif delay <= 60:
            return 3
        elif delay <= 180:
            return 2
        else:
            return 1

    delivery_df['agent_score'] = delivery_df['delay_minutes'].apply(agent_score)

    # -----------------------------------------
    # Merge with Traffic Data
    # -----------------------------------------

    merged = delivery_df.merge(
        traffic_df,
        left_on="source_city",
        right_on="city_name",
        how="left",
        suffixes=("", "_source")
    ).merge(
        traffic_df,
        left_on="destination_city",
        right_on="city_name",
        how="left",
        suffixes=("", "_dest")
    )

    # Rename columns
    merged.rename(columns={
        "congestion_score": "source_congestion",
        "avg_speed": "source_avg_speed",
        "congestion_score_dest": "dest_congestion",
        "avg_speed_dest": "dest_avg_speed"
    }, inplace=True)

    # -----------------------------------------
    # Feature Engineering
    # -----------------------------------------

    # Combine congestion and speed
    merged['route_congestion'] = (merged['source_congestion'] + merged['dest_congestion']) / 2
    merged['route_speed'] = (merged['source_avg_speed'] + merged['dest_avg_speed']) / 2

    # Traffic impact score
    merged['traffic_impact_score'] = merged['route_congestion'] * (1 / merged['route_speed']) * 10

    def traffic_risk(score):
        if score > 15:
            return "High Risk"
        elif score > 7:
            return "Moderate Risk"
        else:
            return "Low Risk"

    merged['traffic_risk'] = merged['traffic_impact_score'].apply(traffic_risk)

    # Efficiency
    merged['efficiency'] = (
        merged['package_weight'] / (merged['delay_minutes'] + 1)
    ) * merged['agent_score']

    # Predicted Delay Risk
    def predict_delay(row):
        if row['traffic_impact_score'] > 15 or row['agent_score'] <= 2:
            return "High Delay Risk"
        elif row['delay_minutes'] > 60:
            return "Medium Delay Risk"
        else:
            return "Low Delay Risk"

    merged['predicted_delay_risk'] = merged.apply(predict_delay, axis=1)

    # Delivery Efficiency Index
    merged['delivery_efficiency_index'] = (
        merged['efficiency'] * (1 / merged['traffic_impact_score'])
    )

    # -----------------------------------------
    # Save Staged CSV
    # -----------------------------------------

    output_path = STAGED_PATH + f"deliveries_transformed_{timestamp()}.csv"
    merged.to_csv(output_path, index=False)

    print("\n✅ Transformation Completed.")
    print("Saved staged file:", output_path)

    return merged


# ===========================================================
#                   MAIN PIPELINE
# ===========================================================

def run_pipeline():
    print("\n🚀 Starting ETL Pipeline...")

    delivery_data, traffic_data = extract_data()

    if delivery_data is None or traffic_data is None:
        print("❌ ETL stopped: Could not fetch required API data.")
        return

    transform_data(delivery_data, traffic_data)

    print("\n🎉 ETL Pipeline Completed Successfully!")


# Run the pipeline
if __name__ == "__main__":
    run_pipeline()
