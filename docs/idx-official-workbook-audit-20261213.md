# Hasil pemeriksaan workbook Daftar Saham BEI 2026-12-13

## Sumber

- File yang diunggah: `Daftar Saham  - 20261213.xlsx`
- Sheet: `Sheet1`
- SHA-256 file: `50c3bab43dd9507ad033558754c344daa08cae5903969ff64930bf3e70baa68a`
- Pemeriksaan dilakukan terhadap file unggahan; workbook tidak diubah.

## Validasi struktur dan kualitas data

| Metrik | Hasil |
|---|---:|
| Jumlah baris data | 944 |
| Kode unik | 944 |
| Duplikasi kode | 0 |
| Kode kosong | 0 |
| Nama perusahaan kosong | 0 |
| Tanggal pencatatan kosong | 0 |
| Jumlah saham kosong | 0 |
| Papan pencatatan kosong | 3 |

Kolom sumber:
- `No`
- `Kode`
- `Nama Perusahaan`
- `Tanggal Pencatatan`
- `Saham`
- `Papan Pencatatan`

## Distribusi papan dari workbook

| Papan | Baris |
|---|---:|
| Utama | 256 |
| Pengembangan | 593 |
| Akselerasi | 43 |
| Pemantauan Khusus | 49 |
| Kosong | 3 |
| **Total** | **944** |

## Perbandingan dengan data historis

Catatan proyek 2026-12-04 menyebut 943 kode unik, dengan distribusi 256 Main, 591 Development, 43 Acceleration, dan 51 Watchlist.

Workbook baru berisi 944 kode unik. Perubahan jumlah bersih adalah +1 dibanding angka historis, tetapi ini TIDAK berarti hanya ada satu perubahan kode. Diperlukan perbandingan per-kode untuk mengetahui penambahan/penghapusan secara akurat.

Kategori papan juga berubah secara nominal:
- Pemantauan Khusus sekarang 49.
- Catatan lama Watchlist 51.

Jangan menganggap Watchlist lama identik secara otomatis dengan kategori Pemantauan Khusus tanpa memeriksa definisi dan tanggal snapshot.

## Batas interpretasi

1. Workbook membuktikan direktori berisi 944 baris dan 944 kode unik pada file yang diunggah.
2. Kolom `Saham` adalah jumlah saham, bukan klasifikasi eksplisit jenis instrumen.
3. File tidak menyediakan bukti eksplisit yang cukup untuk menyatakan seluruh 944 baris merupakan saham biasa.
4. Tiga baris tanpa papan harus dipertahankan sebagai `board_status=REVIEW_REQUIRED`, bukan diisi berdasarkan tebakan.
5. Angka agregat Neon STAGING dari audit run 49125875420 adalah 45 baris, 45 kode unik, dan 45 aktif. Audit tersebut tidak mengekspor daftar kode, sehingga overlap persis belum dihitung.
6. Tidak ada bukti yang menghubungkan 45 kode Neon dengan daftar 944 kode workbook selain agregat jumlah.

## Langkah rekonsiliasi berikutnya

1. Gunakan workbook ini sebagai snapshot sumber terbaru yang terverifikasi untuk tahap perbandingan.
2. Tambahkan perbandingan exact-code secara read-only antara 944 kode workbook dan `public.stocks` Neon STAGING.
3. Hasil perbandingan harus melaporkan hanya agregat: overlap, workbook-only, database-only, duplikat, dan board coverage. Daftar kode individual tidak perlu dipublikasikan di artefak CI.
4. Cocokkan kode workbook dengan `daily_ohlcv` untuk mengukur coverage OHLCV pada 944 kode.
5. Setelah rekonsiliasi kode selesai, susun dry-run importer. Jangan apply sebelum backup dan persetujuan eksplisit.

## Guardrails

- Tidak ada perubahan database pada pemeriksaan workbook.
- Tidak ada import atau upsert otomatis.
- Tidak mengubah `DEFAULT_UNIVERSE`.
- Tetap bekerja pada branch staging.
- Tidak menyentuh production DB atau merge ke `main`.
