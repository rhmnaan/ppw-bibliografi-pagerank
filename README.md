# PPW — Kumpulan Tugas Pencarian & Penambangan Web

Repositori ini berisi **dua aplikasi web** untuk tugas mata kuliah **Pencarian dan Penambangan Web (PPW)**, lengkap dengan konfigurasi deploy menggunakan **Docker Compose** dan **Vercel**. Setiap aplikasi berdiri sendiri (punya `Dockerfile`, `vercel.json`, backend FastAPI, dan antarmuka web), lalu dijalankan bersama lewat satu file `docker-compose.yml`.

## Daftar Aplikasi

| Aplikasi | Folder | URL (via Nginx) | Deskripsi |
| --- | --- | --- | --- |
| **Analisis Bibliometrik Berbasis Graf** | `ppw-bibliometrik/` | `/bibliometrik/` | Crawling paper dari OpenAlex + Scopus (kedalaman 1), membangun graf sitasi, ko-sitasi, kopling bibliografis, lalu menghitung PageRank. |
| **Crawler + PageRank** | `ppw-pagerank/` | `/pagerank/` | Crawler website secara snowball per level sampai kedalaman tertentu, membentuk graf link, lalu menghitung PageRank top 10 halaman. |

Seluruh akses lewat **satu port publik `9006`** yang dilayani **Nginx**. Kedua aplikasi tetap terpisah di jaringan internal Docker (masing-masing port internal `8000`). Setelah `docker compose up`:

- Portal (pemilih aplikasi) → http://localhost:9006/
- Bibliometrik → http://localhost:9006/bibliometrik/
- PageRank → http://localhost:9006/pagerank/

## Struktur Folder

```
Deploy/
├── docker-compose.yml        # Menjalankan kedua aplikasi + Nginx
├── README.md                 # Dokumen ini
├── nginx/
│   └── nginx.conf            # Reverse proxy: /bibliometrik/ & /pagerank/ → 9006
├── portal/
│   └── index.html            # Halaman pemilih di root (/)
│
├── ppw-bibliometrik/
│   ├── api/
│   │   ├── index.py          # Backend FastAPI (endpoint crawl, kueri, health)
│   │   ├── _bibliometrik.py  # Inti crawling + analisis graf
│   │   └── _kueri.py         # Preset kata kunci pencarian (backend)
│   ├── public/
│   │   ├── index.html        # Website (graf interaktif force-graph + d3)
│   │   └── data.json         # Hasil crawling tersimpan (ditampilkan saat dibuka)
│   ├── hasil/*.csv           # Tabel paper, referensi, ko-sitasi, kopling
│   ├── crawl_lokal.py        # Crawling dari laptop → public/data.json + CSV
│   ├── Dockerfile
│   ├── vercel.json
│   └── requirements.txt
│
└── ppw-pagerank/
    ├── api/index.py          # Backend FastAPI (crawler + PageRank)
    ├── public/index.html     # Tampilan web
    ├── tes.py
    ├── Dockerfile
    ├── vercel.json
    └── requirements.txt
```

## Menjalankan dengan Docker Compose

Prasyarat: **Docker** dan **Docker Compose** sudah terpasang.

```bash
docker compose up --build
```

Lalu buka http://localhost:9006/ (portal) atau langsung ke subpath aplikasi. Hentikan dengan `Ctrl+C`, atau jalankan di latar belakang:

```bash
docker compose up --build -d
docker compose down
```

Hanya layanan **Nginx** yang membuka port publik (`9006`); `ppw-bibliometrik` dan `ppw-pagerank` tidak diekspos langsung.

## Menjalankan Tanpa Docker (lokal)

Setiap aplikasi bisa dijalankan sendiri-sendiri dengan Python (disarankan PowerShell di Windows).

### ppw-bibliometrik

```powershell
cd ppw-bibliometrik
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python crawl_lokal.py
python -m uvicorn api.index:app --reload
```

Buka http://localhost:8000.

### ppw-pagerank

```powershell
cd ppw-pagerank
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn api.index:app --reload
```

Buka http://localhost:8000.

> Jika PowerShell menolak aktivasi virtual environment:
> ```powershell
> Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
> ```

## Ringkasan Alur Tiap Aplikasi

### 1. Analisis Bibliometrik

1. **Kueri** — kata kunci topik skripsi (AND/OR) yang tersimpan sebagai preset di `api/_kueri.py`.
2. **Crawling kedalaman 0** — cari paper di OpenAlex **dan** Scopus, gabung, lalu buang duplikat berdasarkan DOI.
3. **Crawling kedalaman 1** — ambil daftar referensi tiap paper beserta metadatanya dari OpenAlex.
4. **Analisis** — sitasi langsung, ko-sitasi, kopling bibliografis, dan PageRank pada graf sitasi.
5. **Website** — ringkasan angka, daftar paper + referensi, pasangan ko-sitasi, kopling, graf interaktif, dan PageRank.

Endpoint backend:

| Method | Endpoint | Fungsi |
| --- | --- | --- |
| `POST` | `/api/crawl` | Crawling + analisis sesuai preset |
| `GET` | `/api/kueri` | Daftar preset kata kunci |
| `GET` | `/api/health` | Cek status server & ketersediaan API key |

### 2. Crawler + PageRank

1. Masukkan URL dan kedalaman.
2. Telusuri link secara snowball per level sampai kedalaman yang diminta.
3. Bentuk graf dari seluruh halaman dan link yang ditemukan.
4. Hitung PageRank, lalu tampilkan **top 10** halaman terpenting beserta kedalaman, inlink, dan outlink.

Endpoint backend:

| Method | Endpoint | Fungsi |
| --- | --- | --- |
| `POST` | `/api/analyze` | Crawling + hitung PageRank |
| `GET` | `/api/health` | Cek status server & engine HTTP |

## Variabel Lingkungan

Aplikasi bibliometrik mendukung variabel berikut (opsional):

| Variabel | Fungsi |
| --- | --- |
| `OPENALEX_API_KEY` | Menaikkan kuota request OpenAlex (disarankan saat crawl dari website yang sudah di-deploy). |
| `SCOPUS_API_KEY` | Mengaktifkan sumber Scopus (key Elsevier). Jika tidak ada/ditolak, Scopus otomatis dilewati. |

Contoh (PowerShell):

```powershell
$env:OPENALEX_API_KEY="key_anda"
$env:SCOPUS_API_KEY="key_elsevier_anda"
```

## Deploy

### Docker (server / VPS / Server LAB)

```bash
docker compose up --build -d
```

Satu port publik `9006` dilayani Nginx dengan pembagian path:

| URL | Diteruskan ke |
| --- | --- |
| `http://IP-SERVER:9006/` | Portal (pemilih aplikasi) |
| `http://IP-SERVER:9006/bibliometrik/` | `ppw-bibliometrik:8000` |
| `http://IP-SERVER:9006/pagerank/` | `ppw-pagerank:8000` |

Konfigurasi proxy ada di `nginx/nginx.conf`. Prefix `/bibliometrik/` dan `/pagerank/` di-strip saat diteruskan ke container, sedangkan root path diberikan ke **Uvicorn** lewat environment `UVICORN_ROOT_PATH` (bukan lagi parameter `FastAPI(root_path=...)` yang sudah deprecated) agar `/docs` dan OpenAPI tetap benar di bawah subpath.

### Vercel

Kedua folder memiliki `vercel.json` dan bisa di-deploy terpisah:

1. Push repo ke GitHub.
2. Di [vercel.com](https://vercel.com) pilih **Add New → Project → Import** repo.
3. Atur **Root Directory** ke `ppw-bibliometrik` atau `ppw-pagerank`.
4. Isi Environment Variables (`OPENALEX_API_KEY`, `SCOPUS_API_KEY`) bila perlu, lalu **Deploy**.

Atau lewat CLI dari dalam folder aplikasi: `vercel` (preview) / `vercel --prod`.

## Teknologi

- **Python 3.11** + **FastAPI** + **Uvicorn** (backend)
- **NumPy** (perhitungan PageRank), **BeautifulSoup4** + **requests** (crawler)
- **HTML/CSS/JavaScript** + **d3 / force-graph** (antarmuka web)
- **Docker Compose** (orchestrasi) & **Vercel** (deploy serverless)

---

Dibuat untuk tugas mata kuliah **Pencarian dan Penambangan Web (PPW)** — Semester 7.
