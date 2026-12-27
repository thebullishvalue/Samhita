"""The table's own script. It runs in the browser, where a mistake shows only once the right thing is pressed."""

import re
from pathlib import Path

SCRIPT = (Path(__file__).parents[1] / "ui" / "ledger_table" / "index.html").read_text("utf-8").split("<script>")[1]
_NAMES = r"(?:const|let|function)\s+([A-Za-z_]\w*)"


def test_no_name_of_the_whole_script_is_used_again_inside_it():
    """``draw`` had a list called ``words`` where the script has a function ``words``: opening one share's row on a phone called the list,
    and as that row stayed marked as open, every later drawing failed too: no heading opened, nothing sorted, nothing was found."""
    outer = set(re.findall(rf"^{_NAMES}", SCRIPT, re.M)) | set(re.findall(r"(\w+) = ", re.search(r"^let last.*$", SCRIPT, re.M)[0]))
    assert {"words", "draw", "size", "open", "shut"} <= outer
    again = []
    for line in SCRIPT.splitlines():
        if line[:1] not in (" ", "}"):
            continue                    # the declarations themselves
        for found in re.finditer(r"\b(?:const|let) ([^;]*)", line):
            depth, name, flat = 0, "", []
            for c in found[1]:          # the names at the top of the declaration, not those within its values
                depth += (c in "([{") - (c in ")]}")
                if c == "," and not depth:
                    flat.append(name)
                    name = ""
                else:
                    name += c
            flat.append(name)
            again += [n for part in flat for n in re.findall(r"\w+", part.split("=")[0]) if n in outer]
    assert not again, again


def test_no_box_on_a_touch_screen_has_letters_an_iphone_enlarges_the_page_for():
    """Under 16px it does. The family's sheet sets its sizes in a layer, whose !important only the same layer can answer."""
    css = (Path(__file__).parents[1] / "ui" / "ledger.css").read_text("utf-8")
    assert re.search(r"@media \(hover: none\) \{ @layer family-inputs \{[^}]*input, textarea[^}]*font-size: 16px !important", css)
    page = (Path(__file__).parents[1] / "ui" / "ledger_table" / "index.html").read_text("utf-8")
    assert "@media (hover: none) { #q { font-size: 16px } }" in page
