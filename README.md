# SuntingLokal v2.0

Alat swasunting bahasa Indonesia berbasis aturan (*rule-based*) untuk penulis non-fiksi, esais, dan editor. Aplikasi berjalan **100% lokal dan offline** di `127.0.0.1` tanpa koneksi internet, tanpa API berbayar, dan tanpa database eksternal.

## Fitur Utama

- **Antarmuka Web Editorial 2 Panel:** Editor naskah di sisi kiri dengan sorotan garis bawah berkode warna dan panel inspektor kartu saran di sisi kanan.
- **4 Kategori Pemeriksaan Bahasa:**
  - **KBBI (Merah):** Deteksi 1.561+ pasangan kata tidak baku ke baku beserta peluluhan imbuhan K-T-S-P dan serapan umum.
  - **EYD (Oranye):** Bentuk terikat (`pasca-`, `non-`, `antar-`, dan lainnya), pemisahan `di`/`ke` preposisi vs imbuhan pasif, serta frasa mubazir.
  - **Ejaan Mekanis (Biru):** Spasi ganda, spasi sebelum tanda baca, kapitalisasi awal kalimat, serta pasangan tanda kurung/kutip yang tidak tertutup.
  - **Gaya Bahasa (Kuning):** Peringatan kalimat terlalu panjang, paragraf terlalu padat, dan pengulangan kata berdekatan dengan ambang batas yang dapat diatur.
- **Kontrol Suntingan Presisi:** Pratinjau *Sebelum vs Sesudah* pada setiap kartu, tombol **Terapkan** satuan, **Terapkan Aman** massal (hanya menerapkan perbaikan berkeyakinan tinggi), serta **Undo/Redo** hingga 100 langkah.
- **Kamus Pribadi & Whitelist Lokal:** Tambah istilah khusus ke *whitelist* atau buat pasangan ganti kata sendiri langsung dari antarmuka web. Perubahan disimpan di folder `data/` dan langsung aktif tanpa restart.
- **Baca & Ekspor Aman:** Mendukung unggah atau seret file `.docx`, `.txt`, dan `.md` (maksimal 5 MB). Unduhan selalu membuat file baru (`-suntingan.docx`, `-suntingan.txt`, `-suntingan.md`, atau `-laporan-audit.md`) sehingga file asli tidak pernah tertimpa.

## Struktur Proyek

```text
sunting-lokal/
├── core/               # Mesin analisis, pembaca file, aturan EYD/KBBI/mekanis, dan ekspor
├── data/               # Kamus JSON lokal (KBBI, bentuk terikat, di/ke, frasa mubazir, user)
├── scripts/            # Skrip kurasi dan pembersihan kamus KBBI
├── tests/              # Rangkaian unit test (engine, API, ekspor, integritas kamus)
├── web/                # Antarmuka web 2 panel (HTML, CSS offline, Vanilla JS ES Modules)
├── server.py           # Server lokal FastAPI
├── requirements.txt    # Daftar dependensi terkunci v2.0
├── .gitattributes      # Standarisasi akhiran baris Windows/macOS
└── README.md           # Dokumentasi instalasi dan penggunaan
```

## Prasyarat

- Python **3.11** atau lebih baru.
- Browser modern (Chrome, Edge, Firefox, atau Safari).

## Instalasi & Menjalankan

### Windows (PowerShell)

```powershell
cd D:\sunting-lokal
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn server:app --host 127.0.0.1 --port 8000
```

### macOS (Terminal / zsh)

```bash
cd ~/sunting-lokal
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn server:app --host 127.0.0.1 --port 8000
```

Setelah server aktif, buka **`http://127.0.0.1:8000`** di browser. Tekan `Ctrl + C` di terminal untuk menghentikan server.

## Pengujian

Jalankan seluruh rangkaian unit test (meliputi engine aturan, REST API, ekspor `.docx`, integritas kamus, dan performa 3.000+ kata di bawah 2 detik):

```bash
python -m unittest discover -s tests -v
```

## Keterbatasan & Catatan

- Pemeriksaan bersifat deterministik berbasis aturan dan kamus lokal (bukan LLM), sehingga konteks semantik kalimat tetap memerlukan keputusan penulis.
- Beberapa kata serapan dari bahasa Inggris (misalnya `system`, `public`, `trend`) akan ditandai sebagai tidak baku; gunakan tombol **+ Whitelist** jika memang disengaja dalam naskah.
- Tombol **Abaikan** berlaku sementara selama sesi tab browser aktif; untuk pengecualian permanen gunakan **Whitelist**.
- Ekspor `.docx` mempertahankan struktur paragraf dan heading dasar secara bersih dalam file baru, tetapi tidak menyalin gaya tata letak kompleks (tabel rumit, catatan kaki, atau gambar) dari file sumber.