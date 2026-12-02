from pathlib import Path

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException,
    ElementClickInterceptedException,
    StaleElementReferenceException,
)

# CSV with postal codes separated by commas, in the data folder next to this code's folder
CSV_FILE = Path(__file__).resolve().parent.parent / "data" / "postal-codes.csv"

UPS_URL = "https://www.ups.com/ca/en/home"

# HTML locators
COOKIE_BUTTON = (By.XPATH, "//button[normalize-space()='Essential Cookies Only']")
LOCATION_FINDER = (By.ID, "location-finder")
SEARCH_BOX = (By.ID, "loc-searchbox")
SEARCH_BUTTON = (By.ID, "geoCodeLookUp")
FIRST_RESULT = (By.CSS_SELECTOR, "#upsStoreResults li.each-location")
ADDRESS = (By.CLASS_NAME, "address_line_1")
HOURS = (By.CLASS_NAME, "operating-hours")
PAGE = (By.TAG_NAME, "body")


def read_codes(path):
    with open(path, encoding="utf-8-sig") as f:
        text = f.read().replace("\r", "").removesuffix("\n").replace("\n", ",")

    # Blank spots are kept on purpose, so they show up as blank
    return [c.strip().upper() for c in text.split(",")]


def wait(driver, seconds=30):
    # The UPS page reloads parts of itself, so an element can go "stale".
    # Ignoring that error makes the wait just look for the element again.
    # If something covers a button, the wait just tries the click again.
    return WebDriverWait(
        driver, seconds,
        ignored_exceptions=(StaleElementReferenceException, ElementClickInterceptedException),
    )


def click(driver, locator, seconds=30):
    def find_and_click(d):
        # Find and click in one step, so a stale element is found again
        d.find_element(*locator).click()
        return True

    wait(driver, seconds).until(find_and_click)


def close_cookie_popup(driver):
    # The cookie popup covers the page and blocks every click, so close it first.
    # It only shows on the first visit, so this runs once from main().
    click(driver, COOKIE_BUTTON)
    wait(driver).until(EC.invisibility_of_element_located(COOKIE_BUTTON))


def search(driver, code):
    label = code or "(blank)"

    # Every code goes through UPS, even blanks, so the site decides what's valid
    driver.get(UPS_URL)
    click(driver, LOCATION_FINDER)

    box = wait(driver).until(EC.visibility_of_element_located(SEARCH_BOX))
    box.clear()
    if code:
        box.send_keys(code)
    click(driver, SEARCH_BUTTON)

    def read_page(d):
        # UPS either shows a result or an error message, so wait for one of them
        result = EC.visibility_of_element_located(FIRST_RESULT)(d)
        if result:
            address = result.find_element(*ADDRESS).text.strip()
            hours = result.find_element(*HOURS).text.strip()
            return ("result", address, hours) if address else False
        # Look through the text on screen for a message like "invalid postal code"
        for line in d.find_element(*PAGE).text.splitlines():
            if "valid" in line.lower():
                return ("error", line.strip(), "")
        return False

    try:
        kind, first, second = wait(driver).until(read_page)
    except TimeoutException:
        # Took too long, so treat it as invalid and move on
        print(f"{label}: INVALID")
        return

    if kind == "error":
        # Only the UPS page decides a code is invalid
        if not code:
            print(f"{label}: blank")
        else:
            print(f"{label}: INVALID ({first})")
        return

    print(f"{label}: VALID")
    print(f"  Address: {first}")
    print(f"  Hours: {second}")


def main():
    assert CSV_FILE.exists(), f"CSV file not found: {CSV_FILE}"
    codes = read_codes(CSV_FILE)

    # Deny the location prompt so Chrome doesn't pop it up
    options = webdriver.ChromeOptions()
    options.add_experimental_option(
        "prefs", {"profile.default_content_setting_values.geolocation": 2}
    )

    driver = webdriver.Chrome(options=options)
    driver.maximize_window()
    try:
        driver.get(UPS_URL)
        close_cookie_popup(driver)

        for code in codes:
            try:
                search(driver, code)
            except TimeoutException:
                # Any step took too long, so mark it invalid and move on
                print(f"{code or '(blank)'}: INVALID")
    finally:
        driver.quit()


if __name__ == "__main__":
    main()