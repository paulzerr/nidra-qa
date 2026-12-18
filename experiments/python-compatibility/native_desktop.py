"""Operate native windows only on disposable Windows/macOS Actions desktops."""
import ctypes
import subprocess
import sys
import time

import pyautogui


def screenshot(path):
    pyautogui.screenshot().save(str(path))


def apple(script):
    return subprocess.check_output(['osascript', '-e', script], text=True, timeout=20).strip()


def mac_process():
    return 'first application process whose name starts with "neutralino-mac"'


def windows_window(title):
    found = []
    user32 = ctypes.windll.user32
    callback = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    @callback
    def visit(handle, _):
        text = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(ctypes.c_void_p(handle), text, len(text))
        if user32.IsWindowVisible(ctypes.c_void_p(handle)) and title.lower() in text.value.lower():
            found.append(handle)
        return True

    user32.EnumWindows(visit, 0)
    assert found, 'Native window not found: ' + title
    return ctypes.c_void_p(found[0])


def dismiss_network_prompt():
    if sys.platform != 'darwin':
        return {'not_applicable': True}
    result = apple('''tell application "System Events"
repeat with p in (application processes whose visible is true)
  repeat with w in windows of p
    try
      set elements to entire contents of w
      set promptText to ""
      repeat with itemRef in elements
        if class of itemRef is static text then set promptText to promptText & (value of itemRef as text)
      end repeat
      if promptText contains "local networks" then
        repeat with itemRef in elements
          if class of itemRef is button and name of itemRef starts with "Don" then
            click itemRef
            return "Denied local-network discovery prompt"
          end if
        end repeat
      end if
    end try
  end repeat
end repeat
return "No local-network prompt"
end tell''')
    return {'prompt_action': result}


def picker(path, folder=False, cancel=False):
    time.sleep(2)
    if sys.platform == 'win32':
        title = 'Select a folder' if folder else 'Select an input file'
        deadline = time.monotonic() + 15
        while True:
            try:
                handle = windows_window(title)
                break
            except AssertionError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(.2)
        ctypes.windll.user32.SetForegroundWindow(handle)
    else:
        dismiss_network_prompt()
        title = apple('tell application "System Events" to tell (' + mac_process() + ') to get name of front window')
        assert title, 'Native picker window not found'
    if cancel:
        pyautogui.press('esc')
        time.sleep(1)
        return
    if sys.platform == 'darwin':
        pyautogui.hotkey('command', 'shift', 'g')
        time.sleep(.5)
    else:
        pyautogui.hotkey('alt', 'd' if folder else 'n')
        pyautogui.hotkey('ctrl', 'a')
    pyautogui.write(str(path), interval=.001)
    pyautogui.press('enter')
    time.sleep(1)
    if folder and sys.platform == 'win32':
        user32 = ctypes.windll.user32
        user32.GetDlgItem.restype = ctypes.c_void_p
        button = user32.GetDlgItem(handle, 1)
        assert button, 'Select Folder button not found'
        assert user32.PostMessageW(ctypes.c_void_p(button), 0x00F5, 0, 0)
        time.sleep(.5)
    elif sys.platform == 'darwin':
        pyautogui.press('enter')
        time.sleep(.5)


def resize(page):
    sizes = []
    for width, height in [(950, 650), (1200, 800)]:
        if sys.platform == 'win32':
            handle = windows_window('NIDRA Sleep Autoscorer')
            ctypes.windll.user32.ShowWindow(handle, 9)
            assert ctypes.windll.user32.MoveWindow(handle, 0, 0, width, height, True)
        else:
            apple('tell application "System Events" to tell (' + mac_process() + ')\n'
                  'set position of front window to {0, 25}\n'
                  f'set size of front window to {{{width}, {height}}}\nend tell')
        time.sleep(1)
        value = page.evaluate('''return {width:innerWidth, height:innerHeight,
visible:['#input-dir','#model-name','#run-btn','#console'].every(selector => {
const box=document.querySelector(selector).getBoundingClientRect();
return box.width>0 && box.height>0 && box.left>=0 && box.top>=0 && box.right<=innerWidth && box.bottom<=innerHeight;
})};''')
        assert value['visible'], value
        sizes.append(value)
    assert sizes[0]['width'] != sizes[1]['width'], sizes
    return sizes


def close():
    if sys.platform == 'win32':
        ctypes.windll.user32.PostMessageW(windows_window('NIDRA Sleep Autoscorer'), 0x0010, 0, 0)
    else:
        apple('tell application "System Events" to tell (' + mac_process() + ') to click (first button of front window whose subrole is "AXCloseButton")')
