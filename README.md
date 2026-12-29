# Agenda

Prototype aplikasi pembagian tugas: Streamlit, Python, SQLite lokal. Butuh Python 3.11 atau lebih baru (disarankan 3.12).

## Menjalankan (Windows)

- Data contoh: `jalankan.bat demo` di terminal. Password contoh tampil sekali di terminal, catat.
- Mulai kosong: klik dua kali `jalankan.bat`, lalu buat Admin pertama.

Manual: `pip install -r requirements.txt`, lalu `streamlit run app.py --server.address localhost`.

## Data

Database: `%LOCALAPPDATA%\agenda\agenda.db`, sengaja di luar OneDrive. Lokasi lain: isi `AGENDA_DB_PATH` di `.env` (contoh: `.env.example`).
Mulai dari nol: tutup aplikasi, lalu ganti nama file itu.

## Tes

`python -m unittest`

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

`database/migrations/` mengubah database lama otomatis saat aplikasi dibuka, setelah membuat cadangan (misalnya `agenda.db.v2.bak`).

## Deploy (Streamlit Community Cloud)

- Pakai repo private. `.env` dan `secrets.toml` tidak ikut Git.
- `database/agenda.db` ikut repo untuk sementara, lewat Git LFS. Isinya nama user dan hash password.
- Advanced settings: Python 3.12, dan isi Secrets: `AGENDA_DB_PATH = "database/agenda.db"`. Login memakai akun dari database itu.
- **Perubahan online belum permanen.** Setelah reboot atau deploy ulang, isi kembali ke `database/agenda.db` di repo. Untuk data asli, ganti dulu ke Turso.
- Bila memulai dari database kosong, isi juga `AGENDA_SETUP_CODE = "kode panjang dan acak"`. Tanpa kode ini Admin pertama tidak bisa dibuat.
- Login salah 3 kali mengunci akun 5 menit. Tetap batasi siapa yang bisa membuka aplikasi lewat menu Share.

📪 Dibuat oleh Mark ([Mark2415](https://github.com/Mark2415)).
