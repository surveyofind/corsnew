import pandas as pd
import mysql.connector
from mysql.connector import Error
import warnings

# Suppress pandas openpyxl warning if needed
warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")

# ───────────────────────────────────────────────────────────────
#          CONFIGURATION - CHANGE THESE VALUES
# ───────────────────────────────────────────────────────────────
EXCEL_PATH = r"C:\inetpub\wwwroot\corsdatabaseproject\NHSRCL CORS.xlsx"

DB_CONFIG = {
    'host': '192.168.10.13',          # ← change if needed
    'database': 'cors',  # ← very important!
    'user': 'nsrf',
    'password': 'nsrf@#1996%$',
    'raise_on_warnings': True
}

# Column mapping: Excel → Database
MAPPING = {
    'Site Name': 'site_name',
    'Site Code': 'site_code',
    'Premise Address': 'address',
    'gdc_name': 'gdc_name'
}

# ───────────────────────────────────────────────────────────────

def main():
    # 1. Read Excel
    try:
        df = pd.read_excel(EXCEL_PATH, engine='openpyxl')
        print(f"Excel file read successfully. {len(df)} rows found.")
    except Exception as e:
        print("Error reading Excel file:", e)
        return

    # Normalize column names (remove extra spaces etc.)
    df.columns = df.columns.str.strip()

    # Check required columns exist
    required_cols = ['CORS ID'] + list(MAPPING.keys())
    missing = [col for col in required_cols if col not in df.columns]
    if missing:
        print("Missing required columns in Excel:", missing)
        return

    # 2. Connect to MySQL
    connection = None
    cursor = None
    try:
        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor(dictionary=True)
        print("Connected to MySQL database.")

        updated_count = 0

        for _, row in df.iterrows():
            cors_id = str(row['CORS ID']).strip()

            if not cors_id:
                continue  # skip empty CORS ID

            # Debug: Print the current CORS ID being processed
            print(f"Processing CORS ID: {cors_id}")

            # Prepare update values
            updates = {}
            for excel_col, db_col in MAPPING.items():
                value = row.get(excel_col)
                # Convert to string, handle NaN/None
                if pd.isna(value):
                    value = None
                else:
                    value = str(value).strip()

                updates[db_col] = value

            # Build SET clause dynamically
            set_clause = ", ".join(f"{col} = %s" for col in updates.keys())
            values = list(updates.values())
            values.append(cors_id)  # for WHERE

            query = f"""
            UPDATE cors_app_gdc_data
            SET {set_clause}
            WHERE corsid = %s
            """

            # Debug: Print the query and the values being executed
            print(f"Executing query: {query}")
            print(f"Values: {values}")

            try:
                cursor.execute(query, values)
                # Print feedback if rows are updated
                print(f"Rows affected: {cursor.rowcount}")
                if cursor.rowcount > 0:
                    updated_count += 1
                    print(f"✓ Updated CORS ID: {cors_id}")
                else:
                    print(f"❌ No match for CORS ID: {cors_id}")
            except Error as e:
                print(f"Error updating CORS ID {cors_id}: {e}")

        # ────────────────
        connection.commit()
        print(f"\nUpdate completed.")
        print(f"Total records updated: {updated_count}")
        # ────────────────

    except Error as e:
        print("Database connection error:", e)

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()
            print("MySQL connection closed.")


if __name__ == "__main__":
    main()
