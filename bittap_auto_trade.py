"""Automation scaffolding for placing futures orders on Bittap.

This module provides a Selenium-based helper to script the BTC-USDT-M
perpetual futures interface on https://www.bittap.com.

The implementation focuses on keeping the interactions explicit and
documented so that the DOM selectors can be updated quickly if Bittap
changes its frontend.  The script is intentionally verbose so it can
serve as both executable code and living documentation for anyone who
needs to customise the automation workflow.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Optional

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


BITTAP_FUTURES_URL = "https://www.bittap.com/futures/BTC-USDT-M"


@dataclass
class OrderParams:
    """Parameters that define a single futures order."""

    side: str  # "buy" or "sell"
    order_type: str  # e.g. "limit" or "market"
    quantity: float
    price: Optional[float] = None  # required for limit orders
    leverage: Optional[int] = None
    reduce_only: bool = False
    post_only: bool = False


class BittapAutoTrader:
    """Helper class that wraps Selenium calls for the Bittap futures UI.

    The class intentionally keeps every DOM selector as a dedicated
    attribute so that maintaining the automation does not require hunting
    through imperative code.  Some selectors are left as placeholders
    (they use `TODO_` prefixes) because they depend on dynamic class names
    that can only be obtained from the browser's developer tools.  Update
    them with the real values taken from your session before running the
    automation.
    """

    # --- DOM selector placeholders -------------------------------------------------
    LOGIN_EMAIL_SELECTOR = "input[name='email']"
    LOGIN_PASSWORD_SELECTOR = "input[name='password']"
    LOGIN_SUBMIT_SELECTOR = "button[type='submit']"
    # The following selectors need to be confirmed with browser devtools.
    TODO_SWITCH_TO_USDT_M = "//div[@role='tab' and contains(., 'USDT-M')]/.."
    TODO_QUANTITY_INPUT = "//input[contains(@class, 'quantity')]"
    TODO_PRICE_INPUT = "//input[contains(@class, 'price')]"
    TODO_LEVERAGE_BUTTON = "//button[contains(., 'x')]"
    TODO_LEVERAGE_SLIDER = "//div[contains(@class, 'slider')]"
    TODO_BUY_BUTTON = "//button[contains(., 'Buy')]"
    TODO_SELL_BUTTON = "//button[contains(., 'Sell')]"
    TODO_CONFIRM_BUTTON = "//button[contains(., 'Confirm')]"

    def __init__(self, driver: WebDriver, wait_timeout: int = 15) -> None:
        self.driver = driver
        self.wait = WebDriverWait(driver, wait_timeout)

    # --- Session management --------------------------------------------------------
    @classmethod
    def from_env(
        cls,
        headless: bool = True,
        profile_path: Optional[str] = None,
        driver_executable: Optional[str] = None,
    ) -> "BittapAutoTrader":
        """Create a trader instance using Chrome and environment credentials.

        Environment variables used:
        - `BITTAP_EMAIL`
        - `BITTAP_PASSWORD`
        - `BITTAP_TWO_FA_CODE` (if a static 2FA code is allowed; otherwise
          automation will pause for manual input).
        """

        options = Options()
        if headless:
            options.add_argument("--headless=new")
        options.add_argument("--disable-gpu")
        options.add_argument("--window-size=1440,900")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        if profile_path:
            options.add_argument(f"--user-data-dir={profile_path}")

        if driver_executable:
            service = Service(driver_executable)
        else:
            service = Service()

        driver = webdriver.Chrome(options=options, service=service)

        trader = cls(driver)
        trader.email = os.environ.get("BITTAP_EMAIL", "")
        trader.password = os.environ.get("BITTAP_PASSWORD", "")
        trader.two_fa_code = os.environ.get("BITTAP_TWO_FA_CODE")
        return trader

    # --- High-level workflow -------------------------------------------------------
    def open_trading_page(self) -> None:
        self.driver.get(BITTAP_FUTURES_URL)
        self.wait.until(EC.presence_of_element_located((By.TAG_NAME, "body")))

    def login(self) -> None:
        """Log into Bittap using stored credentials.

        The method assumes a modal login form appears when visiting the
        futures page while unauthenticated.  If your workflow differs, use
        :meth:`open_trading_page` and interact with the login button
        manually before invoking this method.
        """

        email_input = self.wait.until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, self.LOGIN_EMAIL_SELECTOR))
        )
        email_input.clear()
        email_input.send_keys(self.email)

        password_input = self.wait.until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, self.LOGIN_PASSWORD_SELECTOR))
        )
        password_input.clear()
        password_input.send_keys(self.password)

        submit_button = self.wait.until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, self.LOGIN_SUBMIT_SELECTOR))
        )
        submit_button.click()

        if self.two_fa_code:
            self._handle_static_two_fa()
        else:
            self._pause_for_manual_two_fa()

        # Wait until the trading page loads fully by watching for the
        # quantity input element.
        self.wait.until(EC.presence_of_element_located((By.XPATH, self.TODO_QUANTITY_INPUT)))

    def _handle_static_two_fa(self) -> None:
        """Fill a static 2FA code if the account allows it."""

        try:
            two_fa_input = self.wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "input[name='code']"))
            )
        except Exception:
            # If the 2FA modal never appears we simply return early.
            return

        two_fa_input.clear()
        two_fa_input.send_keys(self.two_fa_code)
        two_fa_input.submit()

    def _pause_for_manual_two_fa(self) -> None:
        """Pause execution so the user can complete 2FA manually."""

        print("Waiting for manual 2FA completion...")
        # Poll for the disappearance of the 2FA modal.
        self.wait.until_not(
            EC.presence_of_element_located((By.CSS_SELECTOR, "input[name='code']"))
        )

    def set_leverage(self, leverage: int) -> None:
        """Adjust position leverage using the UI slider or input box."""

        if leverage is None:
            return

        leverage_button = self.wait.until(
            EC.element_to_be_clickable((By.XPATH, self.TODO_LEVERAGE_BUTTON))
        )
        leverage_button.click()

        slider = self.wait.until(
            EC.presence_of_element_located((By.XPATH, self.TODO_LEVERAGE_SLIDER))
        )
        self._drag_slider_to_value(slider, leverage)

        confirm = self.wait.until(
            EC.element_to_be_clickable((By.XPATH, self.TODO_CONFIRM_BUTTON))
        )
        confirm.click()

    def place_order(self, params: OrderParams) -> None:
        """Populate the order ticket and submit the trade."""

        # Ensure we are on the correct contract.
        self.wait.until(EC.element_to_be_clickable((By.XPATH, self.TODO_SWITCH_TO_USDT_M))).click()

        if params.leverage:
            self.set_leverage(params.leverage)

        quantity_input = self.wait.until(
            EC.element_to_be_clickable((By.XPATH, self.TODO_QUANTITY_INPUT))
        )
        quantity_input.clear()
        quantity_input.send_keys(str(params.quantity))

        if params.order_type.lower() == "limit":
            price_input = self.wait.until(
                EC.element_to_be_clickable((By.XPATH, self.TODO_PRICE_INPUT))
            )
            price_input.clear()
            if params.price is None:
                raise ValueError("Limit orders require a price.")
            price_input.send_keys(str(params.price))

        if params.reduce_only:
            self._toggle_checkbox("Reduce Only")
        if params.post_only:
            self._toggle_checkbox("Post Only")

        if params.side.lower() == "buy":
            submit_button = self.wait.until(
                EC.element_to_be_clickable((By.XPATH, self.TODO_BUY_BUTTON))
            )
        else:
            submit_button = self.wait.until(
                EC.element_to_be_clickable((By.XPATH, self.TODO_SELL_BUTTON))
            )

        submit_button.click()

        confirm_button = self.wait.until(
            EC.element_to_be_clickable((By.XPATH, self.TODO_CONFIRM_BUTTON))
        )
        confirm_button.click()

    def _toggle_checkbox(self, label_text: str) -> None:
        """Toggle a checkbox that is labelled with the provided text."""

        checkbox = self.wait.until(
            EC.element_to_be_clickable((By.XPATH, f"//label[contains(., '{label_text}')]"))
        )
        checkbox.click()

    def _drag_slider_to_value(self, slider_element, value: int) -> None:
        """Example helper that drags a slider handle to a specific value.

        The implementation is simplified: it fetches the slider's bounding
        box and calculates an offset proportional to the desired leverage.
        Depending on how Bittap implements the widget you may need to
        replace this logic with JavaScript execution that sets the value
        directly.
        """

        min_value = int(slider_element.get_attribute("aria-valuemin") or 1)
        max_value = int(slider_element.get_attribute("aria-valuemax") or 125)
        value = max(min_value, min(max_value, value))

        proportion = (value - min_value) / (max_value - min_value)

        # Use Selenium's action chains to drag the slider handle.
        handle = slider_element.find_element(By.XPATH, ".//div[contains(@class, 'handle')]")
        start = slider_element.location['x']
        width = slider_element.size['width']
        target_x = start + int(width * proportion)

        actions = ActionChains(self.driver)
        actions.click_and_hold(handle).pause(0.1).move_by_offset(target_x - start, 0).release().perform()

        # Give the UI time to register the change.
        time.sleep(0.5)

    def close(self) -> None:
        """Close the underlying WebDriver session."""

        self.driver.quit()


def example_usage() -> None:
    """Show how to run the automation from a script or notebook."""

    trader = BittapAutoTrader.from_env(headless=False)
    try:
        trader.open_trading_page()
        trader.login()
        trader.place_order(
            OrderParams(
                side="buy",
                order_type="limit",
                quantity=0.001,
                price=26000,
                leverage=10,
                reduce_only=False,
                post_only=False,
            )
        )
    finally:
        trader.close()


if __name__ == "__main__":
    example_usage()
