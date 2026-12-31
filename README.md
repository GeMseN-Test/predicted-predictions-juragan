# Gemsen Selective Favorite

[![make.fun](https://make.fun/badge/predicted-predictions-week-01.svg)](https://make.fun/bounty/predicted-predictions-week-01)
[![entry](https://make.fun/badge/predicted-predictions-week-01/GeMseN-Test/predicted-predictions-juragan.svg)](https://make.fun/bounty/predicted-predictions-week-01)
[![rank](https://make.fun/badge/predicted-predictions-week-01/GeMseN-Test/predicted-predictions-juragan/rank.svg)](https://make.fun/bounty/predicted-predictions-week-01)
[![reward](https://make.fun/badge/predicted-predictions-week-01/GeMseN-Test/predicted-predictions-juragan/reward.svg)](https://make.fun/bounty/predicted-predictions-week-01)

Bot kertas prediction market buat bounty make.fun
[Race a live prediction market bot on predicted.gg for a week](https://make.fun/bounty/predicted-predictions-week-01).

## Strategi: Selective Favorite Value

Versi ketat dari ide favorit moderat, hasil bedah risiko: versi longgar
ditolak, yang jalan hanya yang lolos semua gerbang ini.

- Beli sisi favorit hanya di ask 0,62-0,75, spread maks 1 sen.
- Nilai wajar konservatif dari komplemen YES/NO harus minimal 1,5 sen
  di atas ask sesudah buffer biaya 0,5 sen. Tidak ada edge, tidak trade.
- Limit di ask teramati (tidak mengejar harga), sisa order dibatalkan
  tiap siklus (setara IOC; venue hanya menerima day/gtc).
- Risiko maks 0,05% equity per trade, 0,025% sesudah kalah.
- Maks 2 posisi independen, risiko terbuka gabungan maks 0,10%,
  1 posisi per event/family.
- Stop harian -0,15%, drawdown maks -0,25%, 2 kalah beruntun pause.
- Resolusi 1-12 jam dari entry, settlement >=12 jam sebelum deadline,
  quote segar <=5 detik, depth ask >=5x qty.
- Target 10 fills terverifikasi minimum, 12 maksimum. Sesudah 10 fills
  + flat + proyeksi untung, berhenti trading.
- Cutoff entry 24 jam sebelum deadline. Kill switch fail-closed.
- Semua order race tag `mf1.<commit8>.<n>`.

Harga pasar dibaca dari API publik Polymarket; order kertas dipasang di
predicted.gg (`asset_class: prediction`). `main.py` hanya menyalin
`PREDICTED.json` ke `/output` buat grader, tanpa jaringan dan tanpa rahasia.

## Jalan

```bash
CT_API_KEY=... COMMIT8=<8 hex commit> python3 bot.py --once
CT_API_KEY=... COMMIT8=<8 hex commit> python3 bot.py --loop
python3 -m unittest test_bot.py
```

API key tidak pernah masuk repo. Lisensi MIT.
