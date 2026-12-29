# Algoritma Dasar: Aplikasi Agenda

Sumber: `Plan_awal.md` dan keputusan Mark 2026-12-23. Stack: Streamlit (view), Python (logika), SQLite lokal lalu Turso (data).
Fitur no rekening tidak dibuat, karena syarat Streamlit gratis melarang data finansial.
Tanda **[Asumsi]** = tidak tertulis di plan, perlu dikonfirmasi.

## 1. Data yang dibutuhkan

Struktur lengkap ada di `schema.sql` dan `erd.png`: `roles`, `role_permissions`, `users`, `projects`, `project_members`, `tasks`, `task_pins`, `account_requests`, `task_requests`.

Pin disimpan per user, jadi pin satu orang tidak mengubah tampilan orang lain.

## 2. Login

1. Terima username dan password.
2. Cari user. Tidak ada, nonaktif, atau password salah: tolak dengan pesan yang sama, supaya username tidak bisa ditebak.
3. Cocokkan password dengan `password_hash`. Password asli tidak pernah disimpan.
4. Buat session, isi `last_seen`, buka halaman utama.

Tidak ada halaman daftar. Akun hanya dibuat Admin, atau diajukan PIC lalu disetujui Admin.

## 3. Hak akses (inti semua fitur)

Setiap aksi melewati dua pemeriksaan di back end. Menyembunyikan tombol di tampilan saja tidak cukup.

1. **Permission**: apakah role punya izin? Role mewarisi izin semua role dengan `level` lebih besar.
2. **Scope**: apakah datanya boleh disentuh?
   - Admin: semua proyek.
   - PIC: proyek yang `pic_id`-nya dia.
   - Staff: proyek yang dia ikuti; untuk tugas, hanya miliknya.

Role baru buatan Admin memakai scope Staff, kecuali diatur lain. **[Asumsi]**

```python
ROLES = {
    "admin": {"level": 1, "permissions": {"user.manage", "role.manage", "request.approve", "presence.view", "project.manage"}},
    "pic": {"level": 2, "permissions": {"request.create", "task.manage", "task.approve", "report.view"}},
    "staff": {"level": 3, "permissions": {"task.view", "task.progress", "task.pin", "task.request"}},
}


# Izin ini hanya berlaku di proyek yang dikelola, bukan di proyek yang sekadar diikuti.
MANAGER_ONLY = {"request.create", "task.manage", "task.approve", "report.view"}


def effective_permissions(role, roles=ROLES):
    level = roles[role]["level"]
    result = set(roles[role]["permissions"])
    for other in roles.values():
        if other["level"] > level:
            result |= other["permissions"]
    return result


def in_scope(user, project, task=None, manager_only=False):
    if user["role"] == "admin":
        return True
    if user["role"] == "pic" and project["pic_id"] == user["id"]:
        return True
    if manager_only or user["id"] not in project["member_ids"]:
        return False
    return task is None or task["assignee_id"] == user["id"]


def can(user, permission, project=None, task=None, roles=ROLES):
    if not user["active"] or permission not in effective_permissions(user["role"], roles):
        return False
    return project is None or in_scope(user, project, task, permission in MANAGER_ONLY)
```

## 4. Akun

**Admin membuat akun:** cek izin `user.manage`, cek username unik, hash password, simpan.

**PIC mengajukan akun:**

1. PIC mengisi form untuk proyek dalam scopenya. Simpan dengan status `pending`.
2. Admin menyetujui atau menolak.
3. Disetujui: buat user (role Staff), tambahkan ke `project_members`, ubah status ke `approved`. Ketiganya dalam satu transaction, supaya tidak ada data setengah jadi.
4. Ditolak: status `rejected` dan alasan disimpan.
5. Permohonan yang sudah diputuskan tidak bisa diproses lagi.

**Ubah role:** hanya Admin. Tolak bila perubahan membuat jumlah Admin aktif menjadi nol.

## 5. Tugas

**Tambah dan assign:**

1. Cek `task.manage` dan scope proyek.
2. Penerima harus anggota aktif proyek itu.
3. Tenggat tidak boleh sebelum tanggal pemberian.
4. Simpan dengan status `todo`.

**Status:** `todo` ke `in_progress` ke `done`. `done` boleh dibuka lagi ke `in_progress`. Staff mengubah status tugasnya sendiri.

**Pengajuan tugas dari staff:**

1. Staff mengisi pengajuan untuk proyek yang dia ikuti. Simpan di `task_requests` dengan status `pending`.
2. Admin atau PIC proyek itu menyetujui atau menolak.
3. Disetujui: buat baris di `tasks` dan ubah status ke `approved`, dalam satu transaction.
4. Ditolak: status `rejected` dan alasan disimpan.

**Daftar tugas:** ambil sesuai scope, saring dengan kata pencarian, urutkan, lalu naikkan yang di-pin.

```python
NEXT_STATUS = {"todo": {"in_progress"}, "in_progress": {"done"}, "done": {"in_progress"}}


def change_status(task, new_status):
    if new_status not in NEXT_STATUS[task["status"]]:
        raise ValueError(f"invalid status change: {task['status']} -> {new_status}")
    return {**task, "status": new_status}


def list_tasks(tasks, pinned_ids, keyword="", sort_by="due"):
    keys = {
        "created": lambda t: t["created"],
        # Prioritas 1 paling tinggi. Tugas tanpa tenggat ditaruh paling akhir.
        "due": lambda t: (t["due"] is None, t["due"] or ""),
        "priority": lambda t: t["priority"],
    }
    found = [t for t in tasks if keyword.lower() in t["title"].lower()]
    return sorted(found, key=lambda t: (t["id"] not in pinned_ids, keys[sort_by](t)))
```

Mode kalender memakai data yang sama, dikelompokkan per tanggal tenggat.

## 6. Status online

1. Aplikasi mengisi `last_seen` tiap 60 detik selama halaman terbuka.
2. Online bila `last_seen` kurang dari 2 menit lalu. **[Asumsi]**

```python
def is_online(last_seen, now, limit_seconds=120):
    return last_seen is not None and (now - last_seen).total_seconds() < limit_seconds
```

## 7. Laporan progress

Persen = tugas `done` dibagi total tugas. Total nol: tampilkan "belum ada tugas", bukan 0%.
Tugas terlambat = belum `done` dan tenggat sudah lewat.

- Admin: semua staff dan keseluruhan.
- PIC: per staff dan per tim, hanya proyeknya.

```python
def progress(tasks, today):
    total = len(tasks)
    done = sum(t["status"] == "done" for t in tasks)
    late = sum(t["status"] != "done" and t["due"] is not None and t["due"] < today for t in tasks)
    return {"total": total, "done": done, "late": late, "percent": round(done * 100 / total) if total else None}
```

## 8. Fitur semua role

- **Pohon role:** Admin, lalu PIC, lalu Staff per proyek. Staff di dua proyek muncul dua kali. Pencarian nama membuka cabang yang cocok.
- **Kalender libur:** tahap awal memakai link embed Google Calendar dari plan. Libur belum bisa menyatu dengan kalender tugas di tahap ini.
- **Theme dan mode tampilan:** simpan di `users`, muat setelah login.

## 9. Urutan pengerjaan

1. Tabel SQLite dan login
2. Hak akses
3. Proyek, akun, permohonan akun
4. Tugas, pengajuan tugas, pin, cari, urut
5. Laporan dan status online
6. Kalender, theme, pohon role
