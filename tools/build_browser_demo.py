"""Build a single offline HTML file; the end user needs only a browser."""

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "custom_components/heatzone_pilot/frontend"


def build(output):
    css = (FRONTEND / "panel.css").read_text(encoding="utf-8")
    # The HA sidebar menu has no purpose in a standalone browser window.
    css += "\n.menu { display: none; }\n"
    model = (FRONTEND / "model.js").read_text(encoding="utf-8")
    history = (FRONTEND / "history.js").read_text(encoding="utf-8")
    insights = (FRONTEND / "insights.js").read_text(encoding="utf-8")
    panel = (FRONTEND / "panel.js").read_text(encoding="utf-8")
    simulator = (ROOT / "browser/simulator.js").read_text(encoding="utf-8")
    ventilation = (FRONTEND / "ventilation.js").read_text(encoding="utf-8")
    simulator, simulator_imports = re.subn(
        r'^import \{.*?\} from "\.\./custom_components/heatzone_pilot/frontend/ventilation.js";\s*',
        "",
        simulator,
        flags=re.S | re.M,
    )
    assert simulator_imports == 1
    model, model_imports = re.subn(r'^import \{.*?\} from "\./history.js";\s*', "", model, flags=re.S | re.M)
    assert model_imports == 1
    panel, imports = re.subn(
        r'^import \{.*?\} from "\./(?:model|history|ventilation|insights).js";\s*',
        "",
        panel,
        flags=re.S | re.M,
    )
    assert imports == 4
    stylesheet = '<link rel="stylesheet" href="${new URL("panel.css", import.meta.url).href}">'
    assert panel.count(stylesheet) == 1
    panel = panel.replace(stylesheet, "<style>${OFFLINE_CSS}</style>")
    script = "\n".join(
        re.sub(r"^export ", "", part, flags=re.M)
        for part in (ventilation, simulator, history, model, insights, panel)
    )
    script = "const OFFLINE_CSS = " + json.dumps(css, ensure_ascii=False) + ";\n" + script
    script += """
const offlineSimulator = new BrowserSimulator();
const offlinePanel = document.querySelector('heatzone-pilot-panel');
offlinePanel.hass = {language: 'en', callWS: async (message) => offlineSimulator.command(message)};
document.querySelector('#theme').addEventListener('click', () => {
  const dark = document.body.classList.toggle('dark');
  document.querySelector('#theme').setAttribute('aria-pressed', String(dark));
});
document.querySelector('#startup').remove();
"""
    script = script.replace("</script", "<\\/script")
    assert "import.meta" not in script and not re.search(r"^import ", script, re.M)
    page = (
        """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'none'; img-src data: blob:; object-src 'none'; base-uri 'none'; form-action 'none'">
<title>HeatZone Pilot – Offline browser test</title>
<style>
body{margin:0;background:#f6f7fb;color:#202735;font:15px system-ui,sans-serif}
.offline-help{padding:14px 20px;border-bottom:1px solid #cbd1de;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.offline-help div{flex:1;min-width:200px}.offline-help p{margin:4px 0 0;font-size:13px;line-height:1.5}
#theme{padding:10px 14px;font:inherit;border:1px solid currentColor;border-radius:8px;background:transparent;color:inherit;min-height:44px}
body.dark{background:#131521;color:#e9edf7;--primary-background-color:#131521;--card-background-color:#1e2231;--primary-text-color:#e9edf7;--secondary-text-color:#9ea8bf;--divider-color:#32394b;--primary-color:#a8b7ff;--text-primary-color:#151b30;--error-color:#ff929b}
#startup{padding:20px}
</style></head><body>
<div class="offline-help"><div><strong>Browser test · no installation · fully offline</strong>
<p>Start with “Add zone”. All values are virtual and changes last until reload. Use “Documentation” to download your configuration. English and German are available in the language selector.</p></div>
<button id="theme" type="button" aria-pressed="false">Light / Dark</button></div>
<p id="startup" role="status">Loading the test interface. If this message remains, download the file and open it in a regular browser with JavaScript enabled.</p>
<noscript>This test interface requires JavaScript. No additional software is needed.</noscript>
<heatzone-pilot-panel></heatzone-pilot-panel>
<script>
(() => { 'use strict';
"""
        + script
        + "\n})();\n</script></body></html>\n"
    )
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(page, encoding="utf-8")
    print(f"Created {output.name}: {output.stat().st_size} bytes; no external dependencies")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    build(parser.parse_args().output)
