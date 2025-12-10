import os
import pandas as pd
from supabase import create_client, Client
from dotenv import load_dotenv

# Initialize Supabase client
def get_supabase_client():
    load_dotenv()
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")

    if not url or not key:
        raise ValueError("❌ Missing SUPABASE_URL or SUPABASE_KEY in .env")
    
    return create_client(url, key)

def load_to_supabase(staged_path: str, table_name: str = "titanic_data"):
    if not os.path.isabs(staged_path):
        staged_path = os.path.abspath(os.path.join(os.path.dirname(__file__), staged_path))
    
    print(f"🔍 Looking for data file at: {staged_path}")
    
    if not os.path.exists(staged_path):
        print(f"❌ Error: File not found at {staged_path}")
        print("ℹ  Please run transform.py first to generate the transformed data")
        return

    try:
        supabase = get_supabase_client()
        df = pd.read_csv(staged_path)
        total_rows = len(df)
        batch_size = 50

        print(f"📊 Loading {total_rows} rows into '{table_name}'...")

        for i in range(0, total_rows, batch_size):
            batch = df.iloc[i:i + batch_size].copy()
            batch = batch.where(pd.notnull(batch), None)
            records = batch.to_dict('records')

            try:
                response = supabase.table(table_name).insert(records).execute()
                if hasattr(response, 'error') and response.error:
                    print(f"⚠  Error in batch {i//batch_size + 1}: {response.error}")
                else:
                    end = min(i + batch_size, total_rows)
                    print(f"✅ Inserted rows {i+1}-{end} of {total_rows}")
            except Exception as e:
                print(f"⚠  Error in batch {i//batch_size + 1}: {str(e)}")
                continue

        print(f"🎯 Finished loading data into '{table_name}'.")
    except Exception as e:
        print(f"❌ Error loading data: {e}")

if __name__ == "__main__":
    staged_csv_path = os.path.join("..", "data", "staged", "titanic_transformed.csv")
    load_to_supabase(staged_csv_path)
