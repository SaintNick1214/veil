"""Drive VEIL's actual toolbar in disposable WebDriver profiles.

WebDriver doesn't expose browser action panels as window handles. A passive
packaged notices file gives the test an extension origin for getViews(). It
contains no JS or configuration and never owns a vault or a media session.
"""

from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support.ui import WebDriverWait


def open_firefox_action(d):
    with d.context("chrome"):
        d.execute_script("document.querySelector('#unified-extensions-button').click()")
        action = "#private-player_veil_invalid-BAP"
        WebDriverWait(d, 6, poll_frequency=0.1).until(
            lambda _: d.execute_script(
                "return !!document.querySelector(arguments[0])?.getClientRects().length",
                action,
            )
        )
        d.execute_script("document.querySelector(arguments[0]).click()", action)


def popup(d, script, *args):
    # Never evaluate in the host website, and never log the arguments.
    return d.execute_script(
        """const api=globalThis.browser??chrome;
        const view=api.extension.getViews({type:'popup'})[0];
        const el=id=>view?.document.getElementById(id);
        """ + script,
        *args,
    )


def open_action(d, name):
    if not popup(d, "return !!view"):
        if name == "chrome":
            d.execute_script("return chrome.action.openPopup()")
        else:
            open_firefox_action(d)
    WebDriverWait(d, 8, poll_frequency=0.1).until(
        lambda _: popup(d, "return !!el('state') && el('state').textContent !== 'Checking…'")
    )


def close_action(d):
    popup(d, "view?.close()")
    WebDriverWait(d, 6, poll_frequency=0.1).until(lambda _: popup(d, "return !view"))


def extension_url(d, base):
    if base:
        return base
    with d.context("chrome"):
        return d.execute_script(
            "return WebExtensionPolicy.getByID('private-player@veil.invalid').getURL('')"
        )


def open_toolbar(d, name, base=None):
    web = d.current_window_handle
    url = extension_url(d, base) + "notices.txt"
    d.switch_to.new_window("tab")
    d.get(url)
    open_action(d, name)
    return web, d.current_window_handle


def toolbar_switch(d, name, control):
    def switch(target):
        if d.current_window_handle == control and target != control:
            close_action(d)
        d.switch_to.window(target)
        if target == control:
            open_action(d, name)
    return switch


def firefox_permission_click(d):
    # Only a trusted gesture in the actual popup can request host access.
    x, y = popup(d, """
        const b=el('allow-websites');
        b.scrollIntoView({block:'center'});
        const r=b.getBoundingClientRect();
        return [r.left+r.width/2-view.innerWidth/2,r.top+r.height/2-view.innerHeight/2]
    """)
    with d.context("chrome"):
        panel = d.execute_script("""
            return [...document.querySelectorAll('panel browser')].find(b=>
              b.getBoundingClientRect().width>100 && b.currentURI?.spec?.endsWith('/popup.html'))
        """)
        ActionChains(d).move_to_element_with_offset(panel, int(x), int(y)).click().perform()


class Control:
    """Access a control in the live popup without retaining a closed window."""

    def __init__(self, driver, name):
        self.driver = driver
        self.name = name

    def evaluate(self, operation, *args):
        return popup(self.driver, "const node=el(arguments[0]);" + operation, self.name, *args)

    def is_displayed(self):
        return self.evaluate("return !!node?.getClientRects().length")

    def is_enabled(self):
        return self.evaluate("return !node.disabled")

    def click(self):
        assert self.is_displayed() and self.is_enabled(), self.name
        self.evaluate("node.click()")

    @property
    def text(self):
        return self.evaluate("return node.textContent.trim()")

    def get_property(self, prop):
        return self.evaluate("return node[arguments[1]]", prop)

    def fill(self, text):
        assert self.is_displayed() and self.is_enabled(), self.name
        self.evaluate("""
            node.focus(); node.value=arguments[1];
            node.dispatchEvent(new view.Event('input',{bubbles:true}))
        """, text)


def create_vault(d, password):
    Control(d, "pass").fill(password)
    Control(d, "confirm").fill(password)
    Control(d, "unlock").click()
    WebDriverWait(d, 12).until(lambda _: Control(d, "lock").is_displayed())


def add_access(d):
    Control(d, "add").click()
    assert Control(d, "deviceInvite").is_displayed()


def select_row(d, kind):
    assert popup(d, """
        const row=el('saved').querySelector('[data-item="'+arguments[0]+'"]');
        if (!row?.getClientRects().length) return false;
        row.click();
        return true;
    """, kind)


def forget(d, kind):
    select_row(d, kind)
    Control(d, "forget").click()
    Control(d, "remove").click()
