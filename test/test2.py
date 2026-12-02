import time
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, ElementClickInterceptedException

# CSV with tracking numbers separated by commas, in the data folder next to this code's folder
CSV_FILE = Path(__file__).resolve().parent.parent / "data" / "tracking-numbers.csv"

UPS_URL = "https://www.ups.com"

# HTML placeholders (swap the guesses for real ones when you have them)
COOKIE_ACCEPT = (By.ID, "onetrust-accept-btn-handler")
COOKIE_OVERLAY = (By.CLASS_NAME, "onetrust-pc-dark-filter")
TRACKING_LINK = (By.LINK_TEXT, "Tracking")
TRACKING_BOX = (
    By.CSS_SELECTOR,
    "input[id*='rack' i], textarea[id*='rack' i], "
    "input[placeholder*='rack' i], textarea[placeholder*='rack' i]",
)
TRACK_BUTTON = (By.XPATH, "//button[normalize-space()='Track' or contains(@id, 'btnTrack')]")
ERROR_MESSAGE = (By.CSS_SELECTOR, "[id*='error'], .ups-alert_error")
PACKAGE_STATUS = (By.ID, "stApp_nameKey")  # real one, shows "Delivered" etc.
DELIVERY_DATE = (By.ID, "stApp_deliveryDateLabel")  # still a guess


def read_numbers(path):
    with open(path, encoding="utf-8-sig") as f:
        text = f.read().replace("\r", "").removesuffix("\n").replace("\n", ",")

    # Blank spots are kept on purpose, so UPS can tell us they're empty
    return [n.strip() for n in text.split(",")]


def visible_text(driver, locator):
    for element in driver.find_elements(*locator):
        if element.is_displayed() and element.text.strip():
            return element.text.strip()
    return ""


def wait_for_result(driver, seconds=15):
    # UPS either shows a message or loads the tracking page
    end = time.time() + seconds
    while time.time() < end:
        if visible_text(driver, PACKAGE_STATUS) or visible_text(driver, ERROR_MESSAGE):
            return
        time.sleep(1)


def close_cookie_popup(driver):
    # The cookie popup covers the page and blocks every click, so close it first
    try:
        WebDriverWait(driver, 8).until(EC.element_to_be_clickable(COOKIE_ACCEPT)).click()
        WebDriverWait(driver, 8).until(EC.invisibility_of_element_located(COOKIE_OVERLAY))
    except TimeoutException:
        pass  # no popup this time


def track(driver, number):
    driver.get(UPS_URL)
    close_cookie_popup(driver)
    wait = WebDriverWait(driver, 15)
    wait.until(EC.element_to_be_clickable(TRACKING_LINK)).click()

    box = wait.until(EC.visibility_of_element_located(TRACKING_BOX))
    box.clear()
    if number:
        box.send_keys(number)

    # Assertion 2: the box holds exactly what we meant to type (blank stays blank)
    assert box.get_attribute("value") == number, f"Tracking box has the wrong text for '{number}'"

    button = driver.find_element(*TRACK_BUTTON)
    try:
        button.click()
    except ElementClickInterceptedException:
        # Something (like the UPS chat window) is covering the button, so click it directly
        driver.execute_script("arguments[0].click();", button)

    wait_for_result(driver)

    label = number or "(blank)"

    # Tracking page loaded, so read the status first
    status = visible_text(driver, PACKAGE_STATUS)

    # Assertion 3: a blank entry must never come back with tracking info
    assert number or not status, "Blank entry returned a tracking status"

    if status:
        status = status.replace("check_circle", "").strip()  # drops the icon text
        if "label created" in status.lower():
            print(f"{label}: Label Created")
            return
        date = visible_text(driver, DELIVERY_DATE)
        if date:
            print(f"{label}: {status} | Delivery date: {date}")
        else:
            print(f"{label}: {status}")
        return

    # No tracking page, so see what UPS said
    message = visible_text(driver, ERROR_MESSAGE)
    lowered = message.lower()
    if not number or "enter" in lowered:
        print(f"{label}: tracking number is empty")
    elif "valid" in lowered:
        print(f"{label}: tracking number is invalid")
    elif message:
        print(f"{label}: {message}")
    else:
        print(f"{label}: could not read tracking info")


def main():
    # Assertion 1: the CSV is really where we expect it
    assert CSV_FILE.exists(), f"CSV file not found: {CSV_FILE}"
    numbers = read_numbers(CSV_FILE)

    # Deny the location prompt so Chrome doesn't pop it up
    options = webdriver.ChromeOptions()
    options.add_experimental_option(
        "prefs", {"profile.default_content_setting_values.geolocation": 2}
    )

    driver = webdriver.Chrome(options=options)
    driver.maximize_window()
    try:
        for number in numbers:
            track(driver, number)
    finally:
        driver.quit()


if __name__ == "__main__":
    main()