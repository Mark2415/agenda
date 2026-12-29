# Agenda

Prototype aplikasi pembagian tugas: Streamlit, Python, SQLite lokal atau Turso. Butuh Python 3.11 atau lebih baru (disarankan 3.12).

## Menjalankan (Windows)

- Data contoh: `jalankan.bat demo` di terminal. Password contoh tampil sekali di terminal, catat.
- Mulai kosong: klik dua kali `jalankan.bat`, lalu buat Admin pertama.

Manual: `pip install -r requirements.txt`, lalu `streamlit run app.py --server.address localhost`.

## Data

Database: `%LOCALAPPDATA%\agenda\agenda.db`, sengaja di luar OneDrive. Lokasi lain: isi `AGENDA_DB_PATH` di `.env` (contoh: `.env.example`).
Mulai dari nol: tutup aplikasi, lalu ganti nama file itu.

## Tes

`python -m unittest`

Tes Turso butuh server libSQL lokal (`sqld`): isi `TURSO_TEST_URL=http://127.0.0.1:8080`. Tanpa itu, tes tersebut dilewati.

## Isi

```
app.py          halaman login dan menu
core/           aturan aplikasi, hak akses, warna
views/          halaman Streamlit
database/       schema.sql, migrations/, seed_demo.py (data contoh)
tests/          tes otomatis
design/         rencana dan diagram
jalankan.bat    menjalankan di Windows
```

`database/migrations/` mengubah database lama otomatis saat aplikasi dibuka, setelah membuat cadangan (misalnya `agenda.db.v2.bak`). Di Turso tidak ada cadangan file: pakai fitur restore Turso (paket gratis: 1 hari terakhir).

## Deploy (Streamlit Community Cloud)

- Pakai repo private. `.env` dan `secrets.toml` tidak ikut Git.
- Advanced settings: Python 3.12, dan isi Secrets:

  ```
  TURSO_DATABASE_URL = "libsql://NAMA.turso.io"
  TURSO_AUTH_TOKEN = "token database, akses Read & Write"
  ```

- Data ada di Turso, jadi tetap aman saat reboot atau deploy ulang. Tanpa dua baris ini aplikasi memakai file SQLite yang hilang saat reboot.
- Buat database Turso di region Amerika (Oregon), karena server Streamlit Community Cloud ada di sana. Region lain membuat halaman lambat.
- Menyalin data lokal ke Turso yang masih kosong: `python -m database.copy_to_turso libsql://NAMA.turso.io`. Token ditanyakan saat dijalankan.
- Kuota gratis Turso dihitung per bulan. Cek pemakaian di dashboard Turso.
- Bila memulai dari database kosong, isi juga `AGENDA_SETUP_CODE = "kode panjang dan acak"`. Tanpa kode ini Admin pertama tidak bisa dibuat.
- Login salah 3 kali mengunci akun 5 menit. Tetap batasi siapa yang bisa membuka aplikasi lewat menu Share.

📪 Dibuat oleh Mark ([Mark2415](https://github.com/Mark2415)).
