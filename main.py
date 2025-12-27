import os
import re
import time
import random
import psycopg2
import undetected_chromedriver as uc
from selenium_stealth import stealth
from dotenv import load_dotenv
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

# Load database credentials from .env
load_dotenv()

# --- CONFIGURATION ---
DB_CONFIG = {
    "dbname": os.getenv("DB_NAME"),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASS"),
    "host": os.getenv("DB_HOST"),
    "port": os.getenv("DB_PORT")
}

# High-opportunity London Postcodes
REGION_MAP = {
    "W1": "Central/West", "NW1": "North West", "EC1": "City", 
    "E1": "East", "N1": "North", "SW1": "South West", 
    "SE1": "South East", "W2": "Paddington", "E14": "Canary Wharf"
}

INDUSTRIES = [# Construction & Home Services (High Intent)
    "Roofing Contractor", "Plumbing & Heating", "Kitchen Renovation", 
    "Home Extensions UK", "Landscaping & Garden Design", "Electrician",
    # Service & Care
    "Pet Grooming", "Dog Training School", "Private Dental Clinic",
    # Professional & High Ticket
    "Real Estate Agency", "Family Law Solicitor", "Immigration Lawyer"]
LOCATIONS = list(REGION_MAP.keys())

# --- DATABASE LOGIC ---
def save_to_postgres(data):
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        cur = conn.cursor()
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
        print(f"❌ DB Error: {e}")
        return False

# --- STEALTH DRIVER ---
def get_driver(headless=False):
    options = uc.ChromeOptions()
    options.add_argument("--window-size=1920,1080")
    if headless:
        options.add_argument("--headless")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")

    driver = uc.Chrome(options=options, use_subprocess=True)
    
    stealth(driver,
        languages=["en-GB", "en"],
        vendor="Google Inc.",
        platform="Win32",
        webgl_vendor="Intel Inc.",
        renderer="Intel Iris OpenGL Engine",
        fix_hairline=True,
    )
    return driver

# --- CORE ENGINE ---
def run_crelivio_engine(goal=1000):
    # Set headless=True when running on your VPS
    driver = get_driver(headless=False) 
    leads_saved = 0

    try:
        for industry in INDUSTRIES:
            for postcode in LOCATIONS:
                if leads_saved >= goal: break
                
                region_name = REGION_MAP[postcode]
                query = f"{industry} in {postcode}, London"
                print(f"\n🚀 SEARCHING: {query} ({region_name})")

                driver.get(f"https://www.google.com/maps/search/{query.replace(' ', '+')}")
                time.sleep(random.uniform(5, 8))

                # Scroll to load leads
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

                        # Data Extraction
                        try: addr = driver.find_element(By.XPATH, '//button[@data-item-id="address"]').text.replace("", "").strip()
                        except: addr = "N/A"
                        try: phone = driver.find_element(By.XPATH, '//button[contains(@data-item-id, "phone:tel")]').text.replace("", "").strip()
                        except: phone = "N/A"
                        try: web = driver.find_element(By.XPATH, '//a[@data-item-id="authority"]').get_attribute('href')
                        except: web = "N/A"

                        # Signal Logic
                        page_source = driver.page_source.lower()
                        bad_signal = any(word in page_source for word in ["no answer", "missed call", "ignored", "didn't pick up"])

                        lead_data = {
                            "name": name, "phone": phone, "website": web, "address": addr,
                            "email": "N/A", "signal": bad_signal, "region": region_name, "industry": industry
                        }

                        # Save lead (Broadened filter: we save everyone but mark the 'Hot' ones in DB)
                        if phone != "N/A":
                            if save_to_postgres(lead_data):
                                leads_saved += 1
                                status = "🔥 HOT" if (web == "N/A" or bad_signal) else "✅"
                                print(f"{status} [{leads_saved}/{goal}] {name}")
                    except: continue

                time.sleep(random.uniform(10, 20)) # Prevent IP block

    finally:
        print(f"\n🏁 Finished. Total Leads: {leads_saved}")
        try:
            driver.quit()
        except:
            pass

if __name__ == "__main__":
    run_crelivio_engine(goal=1000)