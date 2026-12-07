# Langkah submit TailScope — Superteam Earn "Long Tail: AI Agents with Coingecko Data"

Deadline submit: **15 Desember 2026, 23:59 UTC** (16 Des 06:59 WIB).
Hadiah: juara 1 US$3.000 / 2 US$2.000 / 3 US$1.250 USDC + paket API CoinGecko.
Listing: https://superteam.fun/earn/listing/long-tail-ai-agents-with-coingecko-data/

Kode sudah jadi, teruji, dan ter-commit lokal di folder ini. Yang tersisa
hanya langkah yang memang harus kamu lakukan sendiri:

## 1. Klaim API key CoinGecko Analyst gratis — SEBELUM 12 Des 2026 23:59 UTC
- Buka listing di atas, klik formulir akses API hackathon (CoinGecko API
  access form), isi dengan email/akunmu, klaim key Analyst gratis.
- Key ini untuk demo live yang lebih mulus (rate limit lebih tinggi) dan
  endpoint onchain. Simpan key-nya sendiri — jangan commit ke repo, jangan
  kirim ke siapa pun. Untuk menjalankan TailScope:
  `export COINGECKO_API_KEY=<key kamu>` lalu `python3 -m tailscope report JUP`.

## 2. Buat repo GitHub publik dan push
- Buat repo publik baru, misalnya `tailscope` (tanpa README awal).
- Dari folder ini:
  ```bash
  git remote add origin https://github.com/<username-kamu>/tailscope.git
  git push -u origin main
  ```
- Pastikan repo publik dan README tampil dengan 3 screenshot.

## 3. Rekam video demo ≤3 menit
- Ikuti naskah per-detik di `DEMO_SCRIPT.md` (bahasa Inggris, total ±2:40).
- Rekam layar: terminal menjalankan `demo`, `report JUP`, `watch`, `serve`,
  lalu browser membuka dashboard.
- Upload ke YouTube (boleh unlisted) atau Loom, salin link-nya.

## 4. Submit di Superteam Earn — SEBELUM 15 Des 2026 23:59 UTC
- Login di superteam.fun/earn, buka listing Long Tail, klik Submit.
- Isi: link repo GitHub publik, link video demo, handle X/Twitter kamu,
  dan deskripsi singkat (contoh di bawah). Pastikan wallet Solana di
  profilmu sudah terhubung untuk hadiah USDC.
- Contoh deskripsi:
  > TailScope — grounded due-diligence agent for Solana long-tail tokens.
  > CoinGecko market data (search, coins, market_chart, category peers,
  > onchain token endpoint) + Solana RPC mint-authority and
  > holder-concentration checks + a Solana Actions endpoint, producing a
  > transparent 0–100 risk score where every figure cites its source
  > endpoint and timestamp. Zero dependencies (Python stdlib), offline
  > demo from a recorded fixture, watch mode with why-it-moved analysis.
  > Data by CoinGecko.

## Checklist sebelum submit
- [ ] Repo GitHub publik, README + screenshot tampil
- [ ] Tidak ada API key di repo (cek `.env` tidak ter-commit)
- [ ] Video ≤3 menit, link bisa dibuka tanpa login
- [ ] `python3 -m tailscope demo` jalan dari clone bersih
- [ ] Wallet Solana terhubung di profil Superteam Earn
