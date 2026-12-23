LumiSpeech {version}

The speech server of Lumi. It speaks Vietnamese for a game PC running Lumi on the same network,
so a weak or GPU-less machine can do the reading.

Start:   double-click LumiSpeech.exe. A terminal window opens. The first time it asks to download
         the speech runtime and the model (it asks before every download). Choose CPU-light on a weak PC.
Pairing: the window shows the machine's addresses and a 6-digit code. On the game PC open Lumi,
         Settings > "Máy chủ giọng nói", press "Tìm máy chủ" (or type the address), enter the code.
         A new code is made after every pairing. Five wrong codes lock pairing for a minute.
Stop:    close the terminal window (or press Ctrl+C in it).
Port:    8765. If Windows Firewall asks, allow it on private networks. Search by name needs
         multicast; on a guest network or VLAN type the address on the game PC by hand.

Options (run from a terminal):  LumiSpeech.exe --profile cpu-light --port 8765 --yes
  --profile cpu-light|cpu   which engine to run (asked when missing; the GPU engine is not in this package)
  --name NAME               the name shown on the game PC
  --yes                     never ask: CPU-light, download when needed

No installation: this folder is the whole program.
  data\        the pairing file (hashes of the paired tokens). Keep it so paired PCs stay paired.
  components\  the speech runtime. models\  the speech models.
