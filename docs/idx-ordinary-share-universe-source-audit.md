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


## Addendum verifikasi endpoint dan kondisi integrasi (13 Desember 2026)

### Endpoint direktori dan detail BEI

Audit lanjutan menemukan referensi endpoint berikut pada dokumentasi teknis publik yang menguji portal BEI:
- `GET /primary/ListedCompany/GetCompanyProfiles?start=0&length=9999`
- `GET /primary/ListedCompany/GetCompanyProfilesDetail?KodeEmiten={kode}&language=id-id`

Referensi tersebut melaporkan direktori berisi field kode emiten, sektor, subsektor, industri, subindustri, dan papan pencatatan. Endpoint detail dilaporkan memuat informasi direksi, komisaris, pemegang saham, komite audit, dan anak perusahaan.

**Batas verifikasi:** endpoint BEI tidak dapat diakses langsung melalui pemeriksa web pada sesi audit ini. Karena itu, parameter dan struktur respons di atas masih merupakan referensi teknis sekunder, bukan kontrak API yang sudah diuji langsung oleh proyek ini. Dokumentasi yang ditemukan juga belum membuktikan adanya field eksplisit untuk klasifikasi saham biasa vs preferen. Jangan membangun allowlist jenis saham dari asumsi nama emiten, papan, atau sektor.

### Kondisi kode proyek saat audit

Pemeriksaan branch `chore/staging-schema-audit-workflow` menunjukkan:
- `config.py` masih menetapkan `DEFAULT_UNIVERSE = LQ45`.
- `run_screening.py` masih membatasi preset CLI ke `lq45`, `hidiv20`, dan `custom`.
- `etl_pipeline.py` membaca `data/universe/stocks_master.csv` untuk nama/sektor, tetapi file tersebut tidak ditemukan pada branch saat pemeriksaan.
- ETL default tetap mengambil `cfg.DEFAULT_UNIVERSE`, sehingga universe seluruh saham biasa belum aktif.
- Integrasi Policy A untuk ADMD, Swing Screener, dan Swing Trend Tracker sudah berada di branch; workflow CI untuk tracker dan audit dokumen ini berhasil.

### Keputusan teknis lanjutan

1. Jangan mengubah `DEFAULT_UNIVERSE` ke direktori mentah BEI sebelum tersedia klasifikasi jenis instrumen yang dapat diaudit.
2. Buat adapter direktori BEI yang menyimpan respons mentah dan metadata pengambilan; parser harus menolak respons kosong, skema berubah, kode duplikat, dan hasil yang terpotong.
3. Pisahkan status `instrument_type_verified` dari status `listing_status` dan `price_data_available`. Hanya record yang terverifikasi sebagai saham biasa yang boleh masuk universe aktif.
4. Gunakan status `REVIEW_REQUIRED` untuk efek yang jenis sahamnya belum dapat dibuktikan; jangan otomatis memasukkannya atau menghapusnya diam-diam.
5. Tambahkan fixture respons yang telah ditinjau dan uji parser sebelum mengaktifkan adapter pada ETL.
6. Sampai verifikasi selesai, pertahankan default LQ45 yang ada agar perilaku screening tidak berubah tanpa sengaja.

Tidak ada perubahan pada konfigurasi runtime, ETL, atau database dalam addendum ini.


## Addendum pemeriksaan halaman resmi (13 Desember 2026)

Pemeriksaan ulang hasil indeks publik halaman resmi BEI "Daftar Saham" menunjukkan:
- Halaman resmi dapat ditemukan pada URL yang tercantum di atas.
- Hasil halaman yang terindeks menampilkan kolom Kode, Nama Perusahaan, Tanggal Pencatatan, Saham, dan Papan Pencatatan.
- Tampilan hasil menyatakan "1 - 10 dari 944".
- Contoh papan yang terlihat meliputi Utama, Pengembangan, dan Pemantauan Khusus; audit sebelumnya juga mencatat Akselerasi pada daftar papan.

Sumber publik:
- https://www.idx.co.id/id/data-pasar/data-saham/daftar-saham

Batas pemeriksaan:
- Halaman tidak dapat dibuka langsung oleh pemeriksa pada sesi ini, sehingga hasil ini hanya memverifikasi metadata yang ditampilkan oleh indeks pencarian, bukan respons HTTP mentah atau seluruh 944 baris.
- Pencarian publik tidak menghasilkan bukti yang cukup untuk mengonfirmasi kontrak endpoint JSON `GetCompanyProfiles` dan `GetCompanyProfilesDetail`. Kedua endpoint tetap berstatus BELUM DIVERIFIKASI.
- Kolom "Saham" pada direktori menunjukkan jumlah saham, bukan klasifikasi eksplisit saham biasa atau preferen.
- Jumlah 944 adalah hasil yang ditampilkan pada saat pemeriksaan dan tidak boleh dijadikan nilai konstan di parser atau validasi runtime.

Keputusan:
1. Halaman resmi dapat dipakai sebagai referensi inventaris dan nama kolom, tetapi belum sebagai bukti klasifikasi saham biasa.
2. Jangan menambahkan HTTP fetcher berdasarkan endpoint sekunder yang belum diuji langsung.
3. Tahap implementasi berikutnya harus menggunakan fixture respons mentah yang diperoleh dari akses resmi yang dapat direproduksi, lengkap dengan timestamp, URL, status HTTP, dan metadata pagination.
4. Sebelum fixture tersedia, parser dan snapshot tetap hanya menerima input yang diberikan caller; tidak ada ingestion otomatis.


## Addendum standar bukti klasifikasi instrumen (24 Desember 2026)

### Tujuan dan prinsip

Admission gate harus membuktikan kelas instrumen untuk efek yang diwakili oleh setiap kode saham, bukan sekadar membuktikan bahwa emitennya tercatat. Satu emiten dapat memiliki lebih dari satu kelas saham; karena itu, bukti harus dapat dihubungkan ke kelas/seri efek yang tepat (idealnya melalui kode efek, ISIN, atau uraian kelas dalam dokumen).

### Hierarki bukti yang dapat diterima

1. **Dokumen primer emiten/regulator untuk efek terkait**: prospektus atau prospektus ringkas, pernyataan pendaftaran/penawaran umum, keterbukaan informasi aksi korporasi, atau dokumen resmi perubahan anggaran dasar yang secara eksplisit menyebut kelas dan hak saham.
2. **Dokumen resmi KSEI/BEI untuk efek yang sama**: dapat digunakan bila deskripsi efek secara eksplisit mengidentifikasi saham biasa/common atau kelas khusus dan identitas efeknya cocok dengan kode/ISIN yang direview.
3. **Laporan tahunan atau laporan keuangan auditan emiten**: bukti pendukung jika menguraikan modal saham yang diterbitkan dan kelas/hak yang melekat; harus cocok dengan efek yang tercatat.
4. **Sumber sekunder**: hanya petunjuk untuk menemukan dokumen primer, bukan dasar tunggal untuk mengubah status menjadi VERIFIED.

### Aturan keputusan

- Terima `ORDINARY_SHARE` hanya jika bukti primer/otoritatif mengidentifikasi kelas efek terkait sebagai saham biasa/common stock.
- Saham preferen, saham istimewa dengan hak khusus, dan kelas yang tidak dapat dipastikan tidak boleh dipromosikan menjadi ordinary share.
- Saham dengan hak suara multipel tidak otomatis ditolak atau diterima hanya karena label hak suaranya; review harus memastikan bahwa dokumen resmi mengklasifikasikannya sebagai saham biasa dan merekam atribut hak suara terpisah.
- Saham dwiwarna/hak khusus negara harus ditinjau terpisah; jangan menyimpulkan kelas saham biasa hanya dari status emiten BUMN.
- Akhiran ticker, pola nama kode, sektor, papan pencatatan, likuiditas, dan frekuensi perdagangan bukan bukti kelas instrumen.
- Jika dokumen hanya membuktikan kelas saham emiten secara umum tetapi tidak menghubungkan kelas tersebut dengan efek/kode yang direview, status tetap `REVIEW_REQUIRED`.
- Listing status harus memiliki bukti terpisah dan tanggal efektif/retrieval yang jelas. Trading status (misalnya suspensi) tidak menggantikan listing status.
- Setiap keputusan VERIFIED harus menyimpan publisher, URL, judul dokumen, tanggal pengambilan, tanggal efektif, referensi halaman/bagian, reviewer, dan identitas efek yang dicocokkan.

### Konsekuensi untuk snapshot 19 Desember 2026

Snapshot 945 kode tetap merupakan kandidat inventaris. Bukti roster IDX hanya mendukung `ACTIVE_LISTED` pada tanggal snapshot sebagaimana dicatat dalam register; bukti tersebut tidak mengisi `instrument_type`. Tidak ada perubahan status kandidat yang dilakukan oleh addendum ini dan tidak ada ticker yang ditambahkan ke allowlist.

### Dasar konseptual

Buku Saku Pasar Modal OJK 2023 menjelaskan perbedaan saham biasa dan saham preferen; OJK Pedia juga memisahkan definisi saham biasa dan saham istimewa. Materi tersebut menjelaskan konsep klasifikasi, bukan bukti klasifikasi masing-masing ticker. Untuk admission per ticker, tetap diperlukan dokumen yang mengidentifikasi efek terkait.
