


import mysql.connector
import pandas as pd

# MySQL connection
conn = mysql.connector.connect(
    host="192.168.10.13",
    user="nsrf",
    password="nsrf@#1996%$",
    database="cors"
)

# Query
query = """
SELECT state, COUNT(*) as total
FROM cors_app_centre_data
GROUP BY state
"""

# Read data into pandas
df = pd.read_sql(query, conn)

# Save CSV
df.to_csv("state_wise_count.csv", index=False)

print("CSV file downloaded successfully!")

conn.close()