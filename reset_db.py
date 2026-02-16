import mysql.connector
import logging
import sys
import os
from dotenv import load_dotenv

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')

def reset_database():
    load_dotenv()
    
    config = {
        'host': os.getenv('DB_HOST', 'localhost'),
        'user': os.getenv('DB_USER', 'root'),
        'password': os.getenv('DB_PASSWORD', ''),
        'port': int(os.getenv('DB_PORT', 3306))
    }
    
    db_name = os.getenv('DB_NAME', 'JewelleryDB')

    try:
        conn = mysql.connector.connect(**config)
        cursor = conn.cursor()
        
        logging.info(f"⚠️ WARNING: This will DELETE all data in '{db_name}'!")
        logging.info("Connecting to MySQL server...")

        logging.info(f"Dropping database '{db_name}'...")
        cursor.execute(f"DROP DATABASE IF EXISTS {db_name}")
        
        logging.info(f"Recreating database '{db_name}'...")
        cursor.execute(f"CREATE DATABASE {db_name} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        
        logging.info("✅ Database reset successfully.")
        logging.info("Now run 'main.py' to rebuild tables.")
        
    except mysql.connector.Error as err:
        logging.error(f"❌ Failed: {err}")
    finally:
        if 'conn' in locals() and conn.is_connected():
            cursor.close()
            conn.close()

if __name__ == "__main__":
    confirm = input("Are you sure you want to DELETE the database? (yes/no): ")
    if confirm.lower() == 'yes':
        reset_database()
    else:
        print("Operation cancelled.")