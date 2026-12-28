# Runbook: capture fixture direktori saham resmi BEI

Status: prosedur pengambilan manual; belum ada HTTP fetcher otomatis.

## Tujuan

Menghasilkan fixture JSON mentah dari sumber resmi BEI yang dapat direproduksi untuk menguji:
- kontrak respons aktual,
- alias/nama field,
- pagination,
- kelengkapan seluruh halaman,
- stabilitas checksum,
- dan normalisasi tanpa mengklasifikasikan instrumen secara spekulatif.

Halaman direktori resmi:
https://www.idx.co.id/id/data-pasar/data-saham/daftar-saham

Kandidat endpoint JSON yang pernah dilaporkan sumber teknis sekunder:
`/primary/ListedCompany/GetCompanyProfiles`

Endpoint tersebut BELUM diverifikasi langsung oleh repository ini. Jangan menganggap path, parameter, atau skema responsnya final sebelum terlihat pada permintaan jaringan yang benar-benar berhasil dari situs resmi.

## Langkah pengambilan di browser

1. Buka halaman direktori resmi BEI di browser.
2. Buka Developer Tools (F12), pilih tab Network.
3. Aktifkan filter Fetch/XHR, lalu muat ulang halaman.
4. Cari permintaan yang responsnya memuat baris daftar perusahaan. Jangan menebak URL berdasarkan dokumentasi sekunder.
5. Pastikan domain permintaan adalah `www.idx.co.id` atau domain resmi IDX yang digunakan halaman tersebut.
6. Buka Request URL, Request Method, Query String Parameters, Status Code, Response Headers, dan Response.
7. Simpan respons JSON asli tanpa mengubah nama field, nilai, urutan baris, atau metadata pagination.
8. Jika respons memiliki pagination, ambil semua halaman dengan parameter yang benar-benar terlihat di Network. Catat start/offset, length, recordsTotal, dan recordsFiltered dari setiap halaman.
9. Jangan mengambil seluruh 944 baris hanya dengan mengasumsikan satu parameter `length=9999`; gunakan pagination yang terbukti dari request aktual.
10. Jangan menyertakan cookie, authorization header, session token, atau informasi pribadi dalam fixture/commit.

## Metadata yang wajib dicatat

- URL sumber resmi yang benar-benar dipanggil.
- HTTP method.
- Query parameters (tanpa token rahasia).
- HTTP status.
- Content-Type.
- Waktu pengambilan UTC.
- Jumlah halaman.
- Pagination metadata tiap halaman.
- SHA-256 setiap payload mentah dan keseluruhan kumpulan halaman.

## Kriteria penerimaan fixture

Fixture hanya boleh diterima bila:
- berasal dari domain resmi,
- status HTTP sukses,
- body dapat diparse sebagai JSON,
- seluruh halaman berurutan tanpa offset hilang,
- recordsTotal/recordsFiltered konsisten,
- tidak ada kode emiten duplikat,
- jumlah hasil yang terkumpul sesuai recordsFiltered,
- struktur row dicatat tanpa menghapus field yang belum dipahami.

Angka 944 yang tampil pada indeks halaman saat audit adalah informasi observasi, bukan konstanta parser. Jumlah aktual harus diambil dari respons pada saat fixture direkam.

## Aturan klasifikasi

Field `EfekEmiten_Saham=true` saja tidak otomatis membuktikan saham biasa. Sampai sumber resmi menyediakan definisi kelas instrumen yang memadai, simpan:
- `instrument_type=null`
- `instrument_type_status=REVIEW_REQUIRED`
- `listing_status=UNVERIFIED`

Status papan Pemantauan Khusus juga tidak boleh disamakan dengan delisting.

## Sesudah fixture tersedia

1. Simpan payload mentah sebagai fixture terpisah dari data produksi.
2. Tambahkan tes kontrak terhadap field yang benar-benar ada.
3. Jalankan parser/pagination tests di CI.
4. Bangun capture manifest dan snapshot.
5. Tinjau laporan perbedaan dan status instrumen.
6. Baru ajukan desain adapter HTTP read-only untuk review terpisah.

## Guardrails

- Tidak ada penulisan ke Neon.
- Tidak menjalankan ETL produksi.
- Tidak mengubah `DEFAULT_UNIVERSE`.
- Tidak mengubah branch `main` atau merge.
- Tidak mengaktifkan fetcher otomatis sebelum fixture resmi dan kontrak respons diverifikasi.
