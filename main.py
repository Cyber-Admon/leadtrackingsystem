import os
import re
import time
import random
import psycopg2
from selenium.common.exceptions import WebDriverException, TimeoutException
from urllib3.exceptions import ProtocolError, MaxRetryError
import undetected_chromedriver as uc
from selenium_stealth import stealth
from dotenv import load_dotenv
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from handler import CrelivioErrorHandler as ErrorHandler
import logging

# Load environment variables
load_dotenv()

# Setup Logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# --- CONFIGURATION ---
DB_CONFIG = {
    "dbname": os.getenv("DB_NAME"),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASS"),
    "host": os.getenv("DB_HOST"),
    "port": os.getenv("DB_PORT")
}

REGION_MAP = {
    "W1": "Central/West", "NW1": "North West", "EC1": "City", 
    "E1": "East", "N1": "North", "SW1": "South West", 
    "SE1": "South East", "W2": "Paddington", "E14": "Canary Wharf"
}

INDUSTRIES = [
    "Roofing Contractor", "Plumbing & Heating", "Kitchen Renovation", 
    "Home Extensions UK", "Landscaping & Garden Design", "Electrician",
    "Pet Grooming", "Dog Training School", "Private Dental Clinic",
    "Real Estate Agency", "Family Law Solicitor", "Immigration Lawyer"
]
LOCATIONS = list(REGION_MAP.keys())

# --- DATABASE LOGIC ---
def save_to_postgres(data):
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        cur = conn.cursor()
        
        # Deduplication check
        cur.execute("SELECT id FROM leads WHERE company_name = %s AND phone = %s", (data['name'], data['phone']))
        if cur.fetchone():
            cur.close()
            conn.close()
            return "exists"

        cur.execute("""
            INSERT INTO leads (company_name, phone, website, address, email, bad_comm_signal, region, industry)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (company_name) DO NOTHING;
        """, (data['name'], data['phone'], data['website'], data['address'], 
              data['email'], data['signal'], data['region'], data['industry']))
        conn.commit()
        cur.close()
        conn.close()
        return True
    except Exception as e:
        logger.error(f"❌ DB Error: {e}")
        return False

# --- DRIVER FACTORY ---
def create_driver(headless=True):
    """Silent driver creation for local and VPS use."""
    options = uc.ChromeOptions()
    
    if headless:
        options.add_argument('--headless=new') # Silent mode
    
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--disable-gpu')
    options.add_argument('--remote-debugging-port=0')
    options.add_argument('--window-size=1920,1080')
    
    # Path handling for VPS vs Local
    if os.name != 'nt': # Linux path
        options.binary_location = "/usr/bin/google-chrome"

    try:
        driver = uc.Chrome(options=options, use_subprocess=True)
        # Apply stealth to avoid detection
        stealth(driver,
            languages=["en-GB", "en"],
            vendor="Google Inc.",
            platform="Win32",
            webgl_vendor="Intel Inc.",
            renderer="Intel Iris OpenGL Engine",
            fix_hairline=True,
        )
        return driver
    except Exception as e:
        ErrorHandler.critical_exit(f"Failed to create driver: {e}")

# --- CORE ENGINE ---
def run_crelivio_engine(goal=1000):
    # Set to True for SILENT mode on your PC
    driver = create_driver(headless=True) 
    leads_saved = 0

    try:
        for industry in INDUSTRIES:
            for postcode in LOCATIONS:
                if leads_saved >= goal: break
                
                region_name = REGION_MAP[postcode]
                query = f"{industry} in {postcode}, London"
                logger.info(f"🚀 SEARCHING: {query} ({region_name})")

                try:
                    driver.get(f"https://www.google.com/maps/search/{query.replace(' ', '+')}")
                    time.sleep(random.uniform(5, 8))
                except (ProtocolError, MaxRetryError, WebDriverException) as e:
                    ErrorHandler.handle_browser_crash(e)
                    ErrorHandler.critical_exit("Connection lost during navigation")

                # Scroll logic
                try:
                    pane = WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.XPATH, '//div[@role="feed"]')))
                    for _ in range(2):
                        driver.execute_script('arguments[0].scrollTop = arguments[0].scrollHeight', pane)
                        time.sleep(2)
                except: pass

                items = driver.find_elements(By.CLASS_NAME, "hfpxzc")
                for item in items:
                    if leads_saved >= goal: break
                    try:
                        driver.execute_script("arguments[0].click();", item)
                        time.sleep(random.uniform(3, 5))

                        name = driver.find_element(By.CLASS_NAME, "DUwDvf").text
                        if not name or name == "Results": continue

                        try: addr = driver.find_element(By.XPATH, '//button[@data-item-id="address"]').text.strip()
                        except: addr = "N/A"
                        try: phone = driver.find_element(By.XPATH, '//button[contains(@data-item-id, "phone:tel")]').text.strip()
                        except: phone = "N/A"
                        try: web = driver.find_element(By.XPATH, '//a[@data-item-id="authority"]').get_attribute('href')
                        except: web = "N/A"

                        source = driver.page_source.lower()
                        bad_signal = any(word in source for word in ["no answer", "missed call", "ignored"])

                        if phone != "N/A":
                            lead_data = {
                                "name": name, "phone": phone, "website": web, "address": addr,
                                "email": "N/A", "signal": bad_signal, "region": region_name, "industry": industry
                            }
                            
                            db_status = save_to_postgres(lead_data)
                            if db_status == True:
                                leads_saved += 1
                                status = "🔥 HOT" if (web == "N/A" or bad_signal) else "✅"
                                print(f"{status} [{leads_saved}/{goal}] {name}")
                            elif db_status == "exists":
                                print(f"⏩ Skip: {name} (Duplicate)")

                    except Exception as e:
                        if "Connection refused" in str(e):
                            ErrorHandler.handle_browser_crash(e)
                            ErrorHandler.critical_exit("Lost connection to Chrome")
                        continue

                time.sleep(random.uniform(10, 20))

    finally:
        logger.info(f"🏁 Finished. Total Leads: {leads_saved}")
        if driver:
            driver.quit()

if __name__ == "__main__":
    run_crelivio_engine(goal=1000)