# Audit Sumber Universe Saham Biasa BEI

Status: rancangan/audit sumber — belum mengubah default universe dan belum mengaktifkan ingestion universe penuh.

## Keputusan cakupan proyek

Universe target IDX Screener adalah seluruh saham biasa yang masih tercatat di BEI, pada seluruh papan pencatatan. Universe ini tidak dibatasi pada LQ45, IDXHIDIV20, atau papan tertentu.

Universe master berbeda dari eligibility harian:
- Master mencatat emiten/saham yang memenuhi kriteria instrumen dan status pencatatan.
- Saham tetap berada di master meskipun tidak memiliki candle pada suatu tanggal.
- Screening harian menerapkan Policy A: wajib ada candle tepat pada tanggal screening dengan volume > 0.
- Candle volume 0 tetap disimpan di histori OHLCV, tetapi tidak dihitung sebagai sesi indikator.

## Kandidat sumber resmi

Halaman resmi BEI "Daftar Saham":
https://www.idx.co.id/id/data-pasar/data-saham/daftar-saham

Kolom yang terlihat pada direktori tersebut:
- Kode saham
- Nama perusahaan
- Tanggal pencatatan
- Jumlah saham
- Papan pencatatan

Hasil pencarian halaman resmi BEI pada saat audit menampilkan 944 baris. Daftar papan yang terlihat mencakup Utama, Pengembangan, Akselerasi, dan Pemantauan Khusus. Direktori ini adalah kandidat sumber utama untuk inventaris kode dan papan.

Halaman resmi profil perusahaan tercatat:
https://www.idx.co.id/id/perusahaan-tercatat/profil-perusahaan-tercatat/

Halaman profil juga menampilkan 944 entri, dengan kode, nama, dan tanggal pencatatan.

## Batasan yang harus diselesaikan sebelum implementasi

1. **Jenis saham biasa vs saham preferen.** Kolom direktori yang terlihat belum secara eksplisit menyatakan kelas/jenis saham (ordinary/common atau preferred). Karena target proyek secara eksplisit saham biasa, jangan menganggap semua baris direktori otomatis memenuhi kriteria tanpa memeriksa field detail/API atau sumber resmi pendukung.
2. **Status pencatatan.** Perlu definisi field yang membedakan masih tercatat, suspensi, papan pemantauan khusus, dan delisting. Suspensi/pemantauan khusus bukan otomatis berarti delisting; jangan mengeluarkan emiten hanya karena tidak aktif diperdagangkan.
3. **Perubahan universe.** IPO baru, delisting, perubahan kode, dan perpindahan papan harus tercermin pada snapshot bertanggal serta audit perubahan.
4. **Ticker Yahoo Finance.** Kode BEI tidak selalu dijamin tersedia/identik di Yahoo Finance. Status master dan status ketersediaan data harga harus dipisahkan.
5. **Kegagalan sumber.** Jika sumber resmi gagal diambil atau struktur berubah, jangan mengganti master dengan daftar parsial atau LQ45 secara diam-diam.

## Rancangan implementasi

- Buat adapter sumber BEI terpisah yang mengambil direktori dan metadata detail secara terkontrol.
- Simpan snapshot sumber mentah beserta waktu pengambilan dan checksum untuk audit.
- Normalisasi kode, nama, tanggal pencatatan, papan, jenis saham, dan status pencatatan ke model master.
- Terapkan allowlist hanya untuk saham biasa yang dapat diverifikasi; simpan record yang belum jelas ke daftar review, bukan masukkan secara otomatis.
- Tambahkan diff harian: new listing, code/name change, board change, suspended/watchlist, delisted, dan unresolved type.
- Uji parser dengan fixture tersimpan dan validasi jumlah/keunikan kode sebelum mengubah master.
- Setelah lolos audit dan pengujian, baru ubah DEFAULT_UNIVERSE/CLI agar memakai master universe; tetap sediakan preset LQ45 dan IDXHIDIV20 sebagai filter opsional.

## Guardrails

- Tidak menjalankan ETL terhadap database produksi dalam pekerjaan audit ini.
- Tidak mengubah data Neon.
- Tidak mengubah branch main atau melakukan merge.
- Tidak mengaktifkan universe penuh sampai klasifikasi saham biasa dan status pencatatan dapat diverifikasi.
