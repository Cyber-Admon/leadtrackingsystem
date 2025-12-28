import os
import sys
import time

class CrelivioErrorHandler:
    @staticmethod
    def handle_browser_crash(error):
        """Kills zombie processes and signals for a restart."""
        print(f"\n🧨 BROWSER CRASH DETECTED: {error}")
        print("🛠️  Cleaning up zombie processes...")
        # Cross-platform cleanup (Windows & Linux)
        if os.name == 'nt':
            os.system("taskkill /f /im chrome.exe /t >nul 2>&1")
            os.system("taskkill /f /im chromedriver.exe /t >nul 2>&1")
        else:
            os.system("pkill -9 chrome > /dev/null 2>&1")
            os.system("pkill -9 chromedriver > /dev/null 2>&1")
        time.sleep(5)
        
    @staticmethod
    def handle_db_error(error):
        """Logs DB errors and waits before retrying."""
        print(f"\n❌ DATABASE CONNECTION ERROR: {error}")
        print("⏳ Waiting 10 seconds for DB to breathe...")
        time.sleep(10)

    @staticmethod
    def critical_exit(error):
        """Exits the script so Systemd (on VPS) or the user can restart."""
        print(f"\n🚨 CRITICAL FAILURE: {error}")
        print("🔄 Exiting engine...")
        sys.exit(1)