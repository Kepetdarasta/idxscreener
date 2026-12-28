export default function CrossMAUnavailable() {
  return (
    <main className="wide">
      <h1>Cross MA</h1>
      <section className="dashboard-disclaimer">
        <b>Modul sementara ditangguhkan untuk MVP.</b>
        <p>
          Data posisi Cross MA yang lama menggunakan jalur histori Yahoo Finance dan tabel
          swing tracker yang belum direkonsiliasi dengan sumber OHLCV utama. Karena itu,
          harga masuk, harga terakhir, dan status posisi belum dapat dijamin konsisten.
        </p>
        <p>
          Modul ini akan dibuka kembali setelah sumber data, histori, dan aturan simulasi
          diverifikasi melalui pengujian terpisah. Tidak perlu menjalankan migrasi atau ETL
          untuk menggunakan fitur MVP yang lain.
        </p>
      </section>
    </main>
  );
}
