# Rekonsiliasi Master Saham Excel vs Neon STAGING

Tanggal audit: 2026-12-13
Branch: `chore/staging-schema-audit-workflow`
Workflow: [49125875420](https://github.com/Kepetdarasta/idxscreener/actions/runs/49125875420)
Commit yang diaudit: `367b995554c2631db5bec7a3eb56014b9de71bdb`
Database terverifikasi oleh workflow: `neondb` (STAGING), transaksi read-only.

## 1. Hasil aktual dari artefak audit

File `idxscreener_staging_stock_master_audit.json`:

| Metrik | Hasil |
|---|---:|
| `public.stocks` total rows | 45 |
| Kode saham unik | 45 |
| Aktif | 45 |
| Nonaktif | 0 |
| Status aktif tidak dikenal | 0 |
| Kode kosong | 0 |
| Nama kosong | 0 |
| Papan kosong/tidak tersedia | 45 |
| Field special monitoring tersedia | Tidak |
| Saham dengan OHLCV | 45 |
| Saham tanpa OHLCV | 0 |
| Total baris `daily_ohlcv` | 4.359 |
| Kode unik di `daily_ohlcv` | 45 |
| OHLCV pertama | 2026-06-22 |
| OHLCV terbaru | 2026-12-11 |

Semua 45 master saham memiliki setidaknya satu baris OHLCV. Tidak ada bukti dalam audit agregat ini mengenai 898 saham lain yang tercatat pada hasil import historis 4 Desember.

## 2. Rekonsiliasi dengan catatan historis Excel

Catatan historis pekerjaan 2026-12-04 menyebut:
- Workbook: `Stock List - 20261204.xlsx`
- Importer: `idx_master_importer.py`
- Master: 943 baris dan 943 kode unik.
- Distribusi universe: MAIN 256, DEVELOPMENT 591, ACCELERATION 43, WATCHLIST 51.
- Audit OHLCV historis: 917 saham dengan OHLCV valid, 26 tanpa OHLCV valid.

Perbandingan total:
- Historis: 943 kode unik.
- STAGING saat ini: 45 kode unik.
- Selisih: 898 kode.
- Master STAGING sekarang hanya sekitar 4,77% dari jumlah historis.

Catatan historis adalah bukti laporan pekerjaan terdahulu, bukan snapshot database 4 Desember yang dapat diverifikasi dari artefak saat ini.

## 3. Pemeriksaan struktur schema

Metadata schema aktual menunjukkan:
- `public.stocks` memiliki kolom `stock_code`, `stock_name`, `sector`, `subsector`, `is_active`, `board`, `is_liquid`, `liquidity_rank`, timestamp.
- Kolom papan tersedia di schema, tetapi nilainya kosong pada semua 45 record menurut agregat audit.
- Kolom khusus watchlist/special monitoring tidak terlihat pada tabel.
- `public.daily_ohlcv` memiliki unique index pada (`stock_code`, `trade_date`).
- OHLCV hanya memiliki 45 kode unik dan tanggal histori mulai 2026-06-22.

## 4. Repository dan file sumber lama

Pemeriksaan branch staging dan branch `main`:
- `idx_master_importer.py` tidak ditemukan.
- `data/universe/Stock List - 20261204.xlsx` tidak ditemukan.
- `config.py` di main masih mengatur `DEFAULT_UNIVERSE = LQ45`.
- `run_screening.py` di main masih menjelaskan LQ45 sebagai default CLI.
- Pencarian repository tidak menemukan importer atau workbook lama.

## 5. Interpretasi yang dapat dipertanggungjawabkan

Yang sudah terbukti:
1. Neon STAGING yang diaudit sekarang berisi 45 master aktif.
2. OHLCV di database yang sama juga hanya mencakup 45 kode.
3. Kolom board tersedia tetapi kosong pada semua record master.
4. File Excel dan importer lama tidak ada di branch yang diperiksa.

Yang BELUM dapat disimpulkan:
- Apakah 943 record pernah dihapus, apakah pernah berada di database Neon lain/branch lain, atau apakah catatan historis menunjuk ke database yang berbeda.
- Apakah 45 kode saat ini merupakan subset dari 943 kode historis.
- Kode mana yang hilang, karena snapshot Excel 943 dan daftar kode aktual belum tersedia.
- Klasifikasi saham biasa vs preferen.

## 6. Rencana pemulihan yang aman

1. Dapatkan kembali workbook `Stock List - 20261204.xlsx` dari komputer/backup pengguna. Jangan minta pengguna mengetik ulang daftar.
2. Bila workbook tidak ada, cari backup/riwayat file dari sumber aslinya sebelum mengunduh ulang.
3. Setelah workbook diunggah, parse secara lokal dalam sesi untuk membuat daftar kode dan checksum; jangan menampilkan data rahasia (workbook daftar saham tidak diharapkan mengandung secret, tetapi tetap periksa).
4. Jalankan perbandingan offline: kode workbook vs kode master aktual. Keluarkan daftar intersection, missing-from-db, extra-in-db, duplikat, dan ringkasan papan.
5. Periksa OHLCV coverage untuk kode yang hilang hanya setelah ada daftar kode sumber yang dapat diverifikasi.
6. Buat rencana import dry-run dan backup sebelum perubahan STAGING apa pun.
7. Minta persetujuan eksplisit sebelum apply/upsert ke Neon STAGING.

## 7. Guardrails

- Audit yang menghasilkan angka di atas read-only.
- Tidak ada INSERT/UPDATE/DELETE.
- Tidak ada schema migration.
- Tidak ada ETL pipeline.
- Tidak ada perubahan `DEFAULT_UNIVERSE`.
- Tidak ada merge ke `main` atau akses ke production DB.
- Jangan menganggap 943 sebagai target aktif final sebelum workbook asli diverifikasi.
