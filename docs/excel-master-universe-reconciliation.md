# Rekonsiliasi Master Universe dari Excel BEI (4 Desember 2026)

## Riwayat yang pernah dijalankan

Catatan pekerjaan 4 Desember 2026 menyebut:
- Workbook sumber lokal: `data/universe/Stock List - 20261204.xlsx`
- Nama file: `Stock List - 20261204.xlsx`
- Importer lokal: `idx_master_importer.py`
- Lokasi importer di laptop saat itu: `D:\\Frans\\Belajar\\AI\\idxscreener\\idx_master_importer.py`
- Mode import yang digunakan: `python idx_master_importer.py --apply`
- Proteksi importer: menggunakan `STAGING_DATABASE_URL` dan `STAGING_DATABASE_NAME`; tidak diarahkan ke production.
- Hasil yang pernah dilaporkan: 943 baris dan 943 kode unik, lalu 943 baris aktif di `neondb.public.stocks`.

Catatan Universe Manager pada saat itu:
- ALL_STOCKS: 943
- MAIN: 256
- DEVELOPMENT: 591
- ACCELERATION: 43
- WATCHLIST: 51
- LQ45: 45
- IDXHIDIV20: 20

Catatan audit OHLCV pada saat itu:
- 917 saham memiliki OHLCV valid (97,24%).
- 26 saham berstatus NO_VALID_OHLCV.
- Watchlist tetap berada di ALL_STOCKS dan ditandai `special_monitoring_status=TRUE`.

Angka di atas adalah hasil historis dari pekerjaan 4 Desember, bukan hasil pembacaan database saat ini. Jangan menganggapnya masih sama tanpa audit ulang.

## Temuan pada branch saat ini

Pemeriksaan repository pada branch `chore/staging-schema-audit-workflow` menemukan:
- `idx_master_importer.py` tidak ditemukan.
- `data/universe/Stock List - 20261204.xlsx` tidak ditemukan.
- Direktori `data/universe` tidak ditemukan di branch.
- `config.py` masih menetapkan `DEFAULT_UNIVERSE = LQ45`.
- `run_screening.py` hanya menyediakan preset `lq45`, `hidiv20`, dan `custom`.
- Skema repository `schema_v2.sql` mendefinisikan `public.stocks` dengan `stock_code`, `stock_name`, `sector`, `subsector`, dan `is_active`. Kolom papan/monitoring belum terlihat pada file skema tersebut.

Dengan demikian, keberhasilan import 4 Desember tidak boleh disamakan dengan integrasi yang sudah tersedia di branch sekarang.

## Langkah rekonsiliasi aman

1. Jalankan audit agregat read-only terhadap Neon STAGING untuk memastikan jumlah baris dan status aktif saat ini.
2. Bandingkan hasil aktual dengan angka historis 943; jangan melakukan upsert atau delete.
3. Pastikan apakah kolom papan dan status pemantauan khusus masih ada pada tabel aktual.
4. Pulihkan importer Excel sebagai alat terpisah setelah file sumber dan kontrak kolom ditemukan kembali.
5. Tambahkan mode dry-run dan validasi jumlah/kode sebelum mode apply.
6. Integrasikan pembacaan master ke screener hanya setelah audit dan tes lolos.

## Guardrails

- Hanya Neon STAGING (`neondb`), koneksi `STAGING_DATABASE_URL`.
- Audit SQL hanya SELECT dan workflow memaksa `default_transaction_read_only=on`.
- Tidak ada ETL OHLCV, screening, INSERT, UPDATE, DELETE, atau schema migration.
- Tidak mengubah `DEFAULT_UNIVERSE` atau preset CLI pada tahap rekonsiliasi.
- Tidak merge ke `main` dan tidak menyentuh production.
