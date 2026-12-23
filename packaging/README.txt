Lumi {version}

Reads English text from a game or app window, translates it to Vietnamese, shows the
subtitle and speaks it.

Start:   double-click Lumi.exe. A terminal window opens and the page opens in your browser.
         If the page does not open, use the address printed in the terminal.
Stop:    close the terminal window (or press Ctrl+C in it).
Port:    18765; if another program uses it, the next free port is used (shown in the terminal).

No installation: this folder is the whole program. You can move or copy it.
  data\        your settings: profiles, API keys (engines.json), glossary. Keep it when you update.
  components\  optional downloads (see below). Keep it when you update.
  models\      speech models, downloaded the first time a speech engine is loaded.

Optional components: the program is small on purpose. In the page, section "Thành phần tải thêm",
press the button to download RapidOCR (more accurate subtitle reading) or the Vietnamese speech
engine for the CPU. Downloads are checked against a checksum before use.

Add a translation engine: open the page, section "Engine dịch", paste your API key and press
Lưu. Keys stay in data\engines.json on this computer.
