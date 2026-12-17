"""Where each licence's text lives, so the viewer can link to it. Add a line here when a board brings a new licence."""
LICENCE_URLS = {
    'GPL-3.0': 'https://www.gnu.org/licenses/gpl-3.0.html',
    'GPL-3.0-or-later': 'https://www.gnu.org/licenses/gpl-3.0.html',
    'CC BY-NC-SA 4.0': 'https://creativecommons.org/licenses/by-nc-sa/4.0/',
    'CC BY-SA 4.0': 'https://creativecommons.org/licenses/by-sa/4.0/',
    'CC0': 'https://creativecommons.org/publicdomain/zero/1.0/',
    'CC BY-NC-ND 3.0': 'https://creativecommons.org/licenses/by-nc-nd/3.0/',
    "Author's permission": 'https://github.com/a4091/cheetah',   # no licence file; shown because its author asked (the board's note says so)
    'ReAmiga terms': 'https://www.reamiga.info/',   # no licence type: the author's own terms, quoted in each board's note
}

def licence_url(name):
    try: return LICENCE_URLS[name]
    except KeyError: raise KeyError(f'licence "{name}" has no link: add it to tools/licences.py') from None
