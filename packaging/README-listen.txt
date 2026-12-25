LumiListen {version}

The recognition server of Lumi. It turns English speech into text for a game PC running Lumi on the
same network, so the game PC spends almost no CPU on it. Best on a machine with an NVIDIA GPU.

Start:   double-click LumiListen.exe. A terminal window opens. The first time it asks to download the
         recognition runtime, the NVIDIA libraries (only with an NVIDIA GPU) and the model.
         It asks before every download.
Pairing: the window shows the machine's addresses and a 6-digit code. On the game PC open Lumi, a
         profile that reads audio, choose the recognizer on another machine, press "Tìm máy chủ" (or type the
         address), enter the code. A new code is made after every pairing. Five wrong codes lock pairing for a minute.
Stop:    close the terminal window (or press Ctrl+C in it).
Port:    8766. If Windows Firewall asks, allow it on private networks. Search by name needs multicast;
         across a VPN, a guest network or a VLAN type the address on the game PC by hand.
Privacy: the speech crosses the network unencrypted: use a home network or a VPN.

Options (run from a terminal):  LumiListen.exe --model small.en --device cuda --port 8766 --yes
  --model small.en|base.en|turbo   which model to run (asked when missing)
  --device auto|cuda|cpu           auto (default): the GPU when there is one
  --host ADDRESS                   listen on one address only
  --name NAME                      the name shown on the game PC
  --yes                            never ask: the default model, download when needed

No installation: this folder is the whole program.
  data\        the pairing file (hashes of the paired tokens). Keep it so paired PCs stay paired.
  components\  the recognition runtime and NVIDIA libraries. models\  the Whisper models.
